import logging
from django.http import JsonResponse
import pytz
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from datetime import datetime, timedelta
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
import dateutil.parser as dparser
from django.db.models.signals import post_save

# from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.contrib.gis.db.models.functions import GeometryDistance
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.utils import timezone

from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView
from utils.loggers import VisitLogger
from utils.pagination_helper import PageUtil

from utils.views.branchio import generate_branch_io_share_url
from utils.views.zoom_helper import create_meeting, delete_meeting, update_meeting
from utils.webhooks import post_to_albato_web_hook
from users.models import ContactInformation, Tag
from notifications.models import InAppNotificationType
from payments.models import RewardTrigger, Reward
from uploads.views.uploads import GalleryForContentListView
from networks.models import ChannelMember, Channel, Network, Member, filterable_roles
from network_settings.models import Location as NetworkLocation

# from folders.models import Folder
from users.models import Profile
from users.tasks import update_last_seen
from hashtags.models import HashTag
from generic.models import RSVP
from users.serializers import UserSerializer

# from devices.models import Device

from ..models import Post, PostAttachment, Choice, update_socket
from ..forms import PostForm
from ..serializers import PostSerializer

# from utils.helpers import get_privacy_filtered_results
from issues.serializers import ToDoSerializer
from issues.models import ToDo

# from oauth2_provider.models import RefreshToken


# from django.db.models import Prefetch


loger = logging.getLogger("commands")


class ContentError(Exception):
    pass


class PostViewBase(BaseView):

    serializer_class = PostSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")


class PostListView(PostViewBase):
    """
    Lists all the posts.

    type -- Filter posts by type slug.
    category -- Filter posts matching the category provided
    query -- Filter posts matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/posts/

    form: posts.forms.PostForm

    """

    fields = [
        {
            "name": "custom_privacy",
            "required": False,
            "description": "Custom Privacy",
            "schema": coreschema.Array(),
        },
        {
            "name": "content_privacy",
            "required": False,
            "description": "Content Privacy",
            "schema": coreschema.Object(),
        },
        {
            "name": "member",
            "required": False,
            "description": "Member",
            "schema": coreschema.String(),
        },
        {
            "name": "location",
            "required": False,
            "description": "Lpcation",
            "schema": coreschema.String(),
        },
        {
            "name": "mentioned_users",
            "required": False,
            "description": "Mentioned Users",
            "schema": coreschema.String(),
        },
        {
            "name": "hashtags",
            "required": False,
            "description": "Hash tags",
            "schema": coreschema.String(),
        },
        {
            "name": "choices",
            "required": False,
            "description": "Choices",
            "schema": coreschema.String(),
        },
        {
            "name": "duration",
            "required": True,
            "description": "Duration",
            "schema": coreschema.String(),
        },
        {
            "name": "pinned_post",
            "required": False,
            "description": "Pinned Post",
            "schema": coreschema.Boolean(),
        },
    ]
    for f in PostForm().fields:
        fields.append(
            {
                "name": f,
                "required": PostForm().fields[f].required,
                "description": PostForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    http_method_names = ["post"]

    def get(self, request):

        queryset = Post.objects.filter(state=Post.States.ACTIVE.value, collection_post=False)
        queryset = self.filter_results(queryset)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):
        "Apply filter to the queryset"

        sort_order = []
        params = self.request.GET
        filter_name = params.get("type", None)
        category_slug = params.get("category", None)
        if filter_name:
            queryset = queryset.filter(type=Post.Types.from_slug(filter_name))

        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        # Fulltext filter
        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        # if sort_pinned:
        #     sort_order = ['-pinned']
        sort_order.append("-created")
        queryset = queryset.order_by(*sort_order)

        if self.user and self.user.profile.point:
            point = self.user.profile.point
            # queryset.distance(point).order_by('distance')
            queryset = queryset.annotate(distance=GeometryDistance("point", point)).order_by("distance")

        channel = params.get("channel", None)
        if channel:
            queryset = queryset.filter(channel_id=channel)
        tag = params.get("tag", None)
        if tag:
            if not Tag.objects.filter(user=self.user, label=tag).exists():
                return queryset.filter(uid__in=[])
            else:
                tag = Tag.objects.filter(user=self.user, label=tag).only("uid").first()
                queryset = queryset.filter(contact_tags=tag)

        if params.get("saved"):
            # print hack here
            pass
            # post_uids = SavedPost.objects.filter(user=self.user).values_list('post__uid', flat=True)
            # queryset = queryset.filter(uid__in=post_uids)

        if params.get("condition"):
            condition = Post.ConditionType.from_slug(params.get("condition"))
            queryset = queryset.filter(condition=condition)
        if params.get("near"):
            near = params.get("near")
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

            # self.user and self.user.profile.point:
            # point = self.user.profile.point
            queryset = queryset.order_by(-GeometryDistance("point", self.point))

        custom_start_date = params.get("custom_start_date")
        custom_end_date = params.get("custom_end_date")
        filter_by = params.get("event_filter_by")
        if filter_by:
            # Get the current date and time
            now = timezone.now()

            # Define the beginning of this week (Monday)
            start_of_week = now - timedelta(days=now.weekday())

            # Define the beginning of next week (next Monday)
            start_of_next_week = start_of_week + timedelta(weeks=1)

            # Define the beginning of this month
            start_of_month = now.replace(day=1)

            # Calculate the start of next month
            if now.month == 12:
                start_of_next_month = now.replace(year=now.year + 1, month=1, day=1)
            else:
                start_of_next_month = now.replace(month=now.month + 1, day=1)

            # Prepare date filtering based on the filter_by parameter
            if filter_by == 'today':
                queryset = queryset.filter(starts__date=now.date())

            elif filter_by == 'tomorrow':
                tomorrow = now + timedelta(days=1)
                queryset = queryset.filter(starts__date=tomorrow.date())

            elif filter_by == 'this_week':
                end_of_week = start_of_week + timedelta(weeks=1)
                queryset = queryset.filter(starts__gte=start_of_week, starts__lt=end_of_week)

            elif filter_by == 'next_week':
                end_of_next_week = start_of_next_week + timedelta(weeks=1)
                queryset = queryset.filter(starts__gte=start_of_next_week, starts__lt=end_of_next_week)

            elif filter_by == 'this_month':
                end_of_month = start_of_next_month
                queryset = queryset.filter(starts__gte=start_of_month, starts__lt=end_of_month)

            elif filter_by == 'next_month':
                if start_of_next_month.month == 12:
                    start_of_month_after_next = start_of_next_month.replace(year=start_of_next_month.year + 1,
                                                                            month=1, day=1)
                else:
                    start_of_month_after_next = start_of_next_month.replace(month=start_of_next_month.month + 1,
                                                                            day=1)

                queryset = queryset.filter(starts__gte=start_of_next_month, starts__lt=start_of_month_after_next)

            elif filter_by == 'custom' and custom_start_date and custom_end_date:
                # Ensure custom_start_date and custom_end_date are timezone-aware
                custom_start_date = dparser.parse(custom_start_date)
                custom_end_date = dparser.parse(custom_end_date)
                if timezone.is_naive(custom_start_date):
                    custom_start_date = timezone.make_aware(custom_start_date)

                if timezone.is_naive(custom_end_date):
                    custom_end_date = timezone.make_aware(custom_end_date)

                queryset = queryset.filter(starts__gte=custom_start_date, starts__lt=custom_end_date)

        queryset = queryset.distinct()
        return queryset

    def post(self, request):

        if self.user.is_authenticated:
            data = self.data.copy()
            if request.META.get("HTTP_USER_AGENT", "") != "Zapier" or data.get("images", None):
                try:
                    images = data.getlist("images", [])
                except:
                    images = data.get("images", [])
                if len(images) == 1 and "|" in images[0]:
                    images = images[0].split("|")
                    data.pop("images")
                    data.setlist("images", images)
            # else:
            #     if "starts" in data:
            #         data["starts"] = str(datetime.fromisoformat(data["starts"]).astimezone(pytz.utc)).split("+")[0]
            #     if "ends" in data:
            #         data["ends"] = str(datetime.fromisoformat(data["ends"]).astimezone(pytz.utc)).split("+")[0]

            if "starts" in data:
                data["starts"] = str(dparser.parse(data["starts"], fuzzy=True).astimezone(pytz.utc)).split("+")[0]
            if "ends" in data:
                data["ends"] = str(dparser.parse(data["ends"], fuzzy=True).astimezone(pytz.utc)).split("+")[0]
            custom_privacy = data.get("custom_privacy", None)
            # if custom_privacy:
            #     if not custom_privacy.startswith('['):
            #         tag = Tag.objects.filter(user=self.user, label=custom_privacy).first()
            #         if tag:
            #             user_ids = ContactInformation.objects.filter(
            #                 tags=tag, imported_users=self.user).values_list('user_contact__user_id', flat=True)
            #             custom_privacy = str([id for id in user_ids if id])
            if data.get("tag") and Tag.objects.filter(user=self.user, label=data.get("tag")).exists():
                tag = Tag.objects.filter(user=self.user, label=data.get("tag")).only("uid").first()
                user_ids = ContactInformation.objects.filter(tags=tag, imported_users=self.user).values_list(
                    "user_contact__user_id", flat=True
                )
                custom_privacy = str([id for id in user_ids if id])

            shareable = data.get("shareable", True)
            if shareable in ["True", "true", True, 1, "1"]:
                shareable = True
            elif shareable in ["False", "false", False, 0, "0"]:
                shareable = False
            data["shareable"] = shareable
            commentable = data.get("commentable", True)
            if commentable in ["True", "true", True, 1, "1"]:
                commentable = True
            elif commentable in ["False", "false", False, 0, "0"]:
                commentable = False
            data["commentable"] = commentable

            public = data.get("public", True)
            if public in ["True", "true", True, 1, "1"]:
                public = True
            elif public in ["False", "false", False, 0, "0"]:
                public = False
            data["public"] = public

            fixed_price = data.get("fixed_price", True)
            if fixed_price in ["True", "true", True, 1, "1"]:
                fixed_price = True
            elif fixed_price in ["False", "false", False, 0, "0"]:
                fixed_price = False
            data["fixedPrice"] = fixed_price

            show_results = data.get("show_results", True)
            if show_results in ["True", "true", True, 1, "1"]:
                show_results = True
            elif show_results in ["False", "false", False, 0, "0"]:
                show_results = False
            data["showResults"] = show_results
            attachment_type = data.get("attachment_type", None)
            if attachment_type:
                if PostAttachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == PostAttachment.AttachmentTypes.URL.value and not data.get("url"):
                    raise ErrorBadRequest("url should be specified")
                elif PostAttachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == PostAttachment.AttachmentTypes.LOCATION.value and not data.get("location"):
                    raise ErrorBadRequest("location should be specified")
                elif PostAttachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == PostAttachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                    raise ErrorBadRequest("member should be specified")

            form = PostForm(data)
            if "location" in data and not NetworkLocation.objects.filter(uid=data.get("location")).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get("location"))
            if "member" in data and not Member.objects.filter(uid=data.get("member")).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get("member"))

            duration = data.get("duration", 30)
            hashtags = data.get("hashtags", "").split(",")
            for hashtag in hashtags:
                if len(hashtag) >= 60:
                    raise ErrorBadRequest("hashtag %s cant be this long," % hashtag)

            if form.is_valid():
                post = form.save()
                post.author = self.user
                post.point = self.user.profile.point
                post.duration = duration
                post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                post.save()
                post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                image_saved = False
                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(post)

                if attachment_type:
                    if (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.VIDEO.value
                    ):
                        form.save_video(post)
                    else:
                        form.save_attachment(post, attachment_type)

                if self.data.get("contentType", None):
                    if self.data.get("contentType") == "contacts":
                        post.content_type = ContentType.objects.get_for_model(ContactInformation)

                        tag = self.data.get("tag", None)
                        if tag and Tag.objects.filter(user=self.user, label=tag).exists():
                            tag = Tag.objects.filter(user=self.user, label=tag).first()
                            user_ids = ContactInformation.objects.filter(
                                tags=tag, imported_users=self.user
                            ).values_list("user_contact__user_id", flat=True)
                            post.custom_privacy = str([id for id in user_ids if id])
                            post.contact_tags.add(tag)

                if not post.custom_privacy:
                    post.custom_privacy = custom_privacy
                # Save 'content_privacy'
                if self.data.get("content_privacy", None):
                    post.content_privacy = self.data.get("content_privacy")
                for hashtag in hashtags:
                    if hashtag.strip():
                        hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=post.network)[0]
                        if hashtag not in post.tags.all():
                            post.tags.add(hashtag)

                if "mentioned_users" in data:
                    for mentioned_user in data.get("mentioned_users").split(","):
                        mentioned_user = mentioned_user.strip()
                        if (
                            mentioned_user
                            and mentioned_user
                            and User.objects.filter(profile__uid=mentioned_user).exists()
                        ):
                            user = User.objects.get(profile__uid=mentioned_user)
                            if user not in post.mentioned_users.all():
                                post.mentioned_users.add(user)
                post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                post.save()
                post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")

                choices = self.data.get("choices", None)
                if choices:
                    for items in choices.split("|"):
                        choice_dict = {}
                        for choice in items.split("<#>"):
                            if choice.split(":")[0].strip().startswith("choice"):
                                choice_dict["choice"] = choice.split(":")[1].strip()
                            if choice.split(":")[0].strip().startswith("order"):
                                choice_dict["order"] = int(choice.split(":")[1].strip())
                            if "order" in choice_dict.keys() and "choice" in choice_dict.keys():
                                ch = Choice(**choice_dict)
                                ch.post = post
                                ch.save()
                if post.type == Post.Types.EVENT.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-event")
                elif post.type == Post.Types.OFFER.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="classified-added")
                elif post.type == Post.Types.QUESTION.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-question")
                else:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-post")
                if post.category.slug == "focus-time":
                    post.custom_privacy = [post.author.id]
                    post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                    post.save()
                    post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                elif post.category.slug == "no-meeting":
                    member = Member.objects.filter(user=self.user, network=post.network).first()
                    if member:
                        team_members = Member.objects.filter(network=member.network, manager=member).values_list(
                            "user_id", flat=True
                        )
                        post.custom_privacy = list(team_members)
                        post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                        post.save()
                        post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                else:
                    post.create_inappnotifications(self.user, inappnotification_type)

                pinned_post = data.get("pinned_post", False)
                old_post = None
                if post.network and pinned_post in ["True", "true", True, 1, "1"]:
                    if post.network.pinned_post:
                        old_post = post.network.pinned_post
                    post.network.pinned_post = post
                    post.network.save()
                    if old_post:
                        old_post.delete_from_cache()

                if post.network and post.network.points_earning:
                    reward_trigger = post.network.reward_trigger.filter(trigger="post-create").first()
                    member = Member.objects.filter(user=self.user, network=post.network).first()
                else:
                    reward_trigger = RewardTrigger.objects.filter(
                        trigger="post-create",
                        context=RewardTrigger.Contexts.SYSTEM.value,
                    ).first()
                    member = None
                if reward_trigger:
                    Reward.assign_to_user(
                        user=self.user,
                        reward_trigger=reward_trigger,
                        context=reward_trigger.context,
                        condition_table=post,
                        member=member,
                    )
                post.share_url = generate_branch_io_share_url(post)

                if post.type == Post.Types.MEETING.value:
                    meeting_data = {
                        "title": post.title,
                        "starts": post.starts,
                        "duration": int(post.duration) if post.duration else 30,
                        "password": post.meeting_password,
                        "description": post.body,
                    }
                    try:
                        data = create_meeting(self.user, meeting_data)
                    except:
                        data = {}
                    if data:
                        post.join_url = data["join_url"]
                        post.start_url = data["start_url"]
                        if "password" in data:
                            post.meeting_password = data["password"]
                        post.meeting_id = data["id"]
                        if data.get("reccurence", None):
                            post.reccurence = data["reccurence"]

                post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                post.save()
                post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")
                post.delete_from_cache()
                post.refresh_from_db()
                post.summarized = post.get_serialized_data
                post.update_related_counts
                post.summarized = post.get_serialized_data
                if not post.summarized["attachment_details"]:
                    post.summarized["attachment_details"] = post.attachment_details
                post.save()
                serializer = PostSerializer(instance=post, user=self.user).data
                post_to_albato_web_hook.delay("post", str(post.uid))
                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(user_id__in=post.visible_users, network=post.network).exists():
                    ZapierSubscription.fetch_push_to_zapier(post, serializer)
                return Response(serializer, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class PostDetailView(PostViewBase):
    """
    Provides the detail of post.

    url: alpha/posts/<post_uid>/

    form: posts.forms.PostChangeForm

    """

    def check_resource_ownership(self, post):
        """Makes sure the current user has access to the resource."""

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        member = self.member if self.member else Member.objects.filter(user=self.user, network=post.network).first()
        if not member:
            raise ErrorPermissions()
        # Correct the condition to raise error if member is not admin
        # and user is not the author of the post.
        if member.type != Member.Types.Admin.value and self.user != post.author:
            raise ErrorPermissions()
        return

    def get(self, request, post_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Post.objects.filter(uid=post_uid, visible_users__contains=[self.user.id]).annotate_for_user(
                self.user
            )
            post = queryset.first()
            if not post:
                raise ErrorPermissions()
            # if post.author != self.user and post.network and Member.objects.filter(
            #         network=post.network, user=self.user).exists():
            #     member = Member.objects.filter(network=post.network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            # post = queryset.first()
            # if not post:
            #     raise ErrorPermissions()
            data = PostSerializer(instance=post, user=self.user, log=True).data
            data["state"] = Post.States.to_slug(post.state)
            return Response(data, status=status.HTTP_200_OK)

    def put(self, request, post_uid):

        post = get_object_or_404(Post, pk=post_uid)
        self.check_resource_ownership(post)
        data = self.data.copy()

        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        images = data.getlist("images", [])
        channel = data.get("channel", None)
        project_post = data.get("project_post", False)
        data["channel"] = channel
        shareable = data.get("shareable", True)
        if shareable in ["True", "true", True, 1, "1"]:
            shareable = True
        elif shareable in ["False", "false", False, 0, "0"]:
            shareable = False
        data["shareable"] = shareable
        commentable = data.get("commentable", True)
        if commentable in ["True", "true", True, 1, "1"]:
            commentable = True
        elif commentable in ["False", "false", False, 0, "0"]:
            commentable = False
        data["commentable"] = commentable

        public = data.get("public", True)
        if public in ["True", "true", True, 1, "1"]:
            public = True
        elif public in ["False", "false", False, 0, "0"]:
            public = False
        data["public"] = public

        fixed_price = data.get("fixed_price", True)
        if fixed_price in ["True", "true", True, 1, "1"]:
            fixed_price = True
        elif fixed_price in ["False", "false", False, 0, "0"]:
            fixed_price = False
        data["fixedPrice"] = fixed_price

        show_results = data.get("show_results", True)
        if show_results in ["True", "true", True, 1, "1"]:
            show_results = True
        elif show_results in ["False", "false", False, 0, "0"]:
            show_results = False
        data["showResults"] = show_results

        if project_post in ["True", "true", True, 1, "1"]:
            project_post = True
        elif project_post in ["False", "false", False, 0, "0"]:
            project_post = False
        data["project_post"] = project_post
        if len(images) == 1 and "|" in images[0]:
            images = images[0].split("|")
            data.pop("images")
            data.setlist("images", images)

        title = data.get("title", None)
        if title and post.category.name in title:
            data["title"] = title.replace("(%s) " % post.category.name, "")

        hashtags = data.get("hashtags", "").split(",")
        for hashtag in hashtags:
            if len(hashtag) >= 60:
                raise ErrorBadRequest("hashtag %s cant be this long," % hashtag)

        form = PostForm(data, instance=post)
        if form.is_valid():
            post = form.save()

            tag = data.get("tag", None)
            post.content_privacy = content_privacy
            post.custom_privacy = custom_privacy
            if not channel:
                post.channel = None
            post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
            post.save()
            post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")

            post.tags.remove()
            for hashtag in hashtags:
                if hashtag.strip():
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=post.network)[0]
                    if hashtag not in post.tags.all():
                        post.tags.add(hashtag)
            if "mentioned_users" in data:
                for mentioned_user in data.get("mentioned_users").split(","):
                    mentioned_user = mentioned_user.strip()
                    if mentioned_user and User.objects.filter(profile__uid=mentioned_user).exists():
                        user = User.objects.get(profile__uid=mentioned_user)
                        if user not in post.mentioned_users.all():
                            post.mentioned_users.add(user)
            if tag and Tag.objects.filter(user=self.user, label=tag):
                tag = Tag.objects.filter(user=self.user, label=tag).first()
                user_ids = ContactInformation.objects.filter(tags=tag, imported_users=self.user).values_list(
                    "user_contact__user_id", flat=True
                )
                post.custom_privacy = [id for id in user_ids if id]
                post.contact_tags = []
                post.contact_tags.add(tag)

            if post.type == Post.Types.MEETING.value:
                meeting_data = {
                    "title": post.title,
                    "starts": post.starts,
                    "password": post.meeting_password,
                    "description": post.body,
                }
                if post.duration:
                    meeting_data["duration"] = int(post.duration)

                update_meeting(self.user, meeting_data, post.meeting_id)
            post_save.disconnect(update_socket, sender=Post, dispatch_uid="update_socket_io")
            post.save()
            post_save.connect(update_socket, sender=Post, dispatch_uid="update_socket_io")
            image_saved = False
            if self.data.get("images", None):
                image_saved = True
                form.save_m2m(post)

            attachment_type = self.data.get("attachment_type", None)
            if attachment_type:
                if (
                    PostAttachment.AttachmentTypes.from_slug(attachment_type)
                    == PostAttachment.AttachmentTypes.PHOTO.value
                ):
                    if not image_saved:
                        form.save_m2m(post)
                elif (
                    PostAttachment.AttachmentTypes.from_slug(attachment_type)
                    == PostAttachment.AttachmentTypes.URL.value
                ):
                    form.save_url(post)
                elif (
                    PostAttachment.AttachmentTypes.from_slug(attachment_type)
                    == PostAttachment.AttachmentTypes.LOCATION.value
                ):
                    form.save_location(post)
                elif (
                    PostAttachment.AttachmentTypes.from_slug(attachment_type)
                    == PostAttachment.AttachmentTypes.MEMBER.value
                ):
                    form.save_member(post)
                elif (
                    PostAttachment.AttachmentTypes.from_slug(attachment_type)
                    == PostAttachment.AttachmentTypes.VIDEO.value
                ):
                    form.save_video(post)
                else:
                    form.save_attachment(post, attachment_type)
            if not image_saved and not attachment_type:
                PostAttachment.objects.filter(post=post).delete()

            inappnotification_type = None
            if post.type == Post.Types.EVENT.value:
                inappnotification_type = InAppNotificationType.objects.get(slug="event-updated")
            elif post.type == Post.Types.OFFER.value and post.state == Post.States.SOLD.value:
                inappnotification_type = InAppNotificationType.objects.get(slug="classified-sold")

            if inappnotification_type:
                post.create_inappnotifications(self.user, inappnotification_type)

            pinned_post = data.get("pinned_post", None)
            old_post = None
            if post.network:
                network = post.network
                if network.pinned_post:
                    old_post = post.network.pinned_post
                if pinned_post in ["True", "true", True, 1, "1"]:
                    network.pinned_post = post
                    network.save()
                elif pinned_post in ["False", "false", False, 0, "0"] and network.pinned_post == post:
                    network.pinned_post = None
                    network.save()
                if old_post:
                    old_post.delete_from_cache()
            post.refresh_from_db()
            post.delete_from_cache()
            post = Post.objects.filter(uid=post.uid).annotate_for_user(self.user)[0]
            post.summarized = post.get_serialized_data
            post.update_related_counts
            post.save()
            serializer = PostSerializer(instance=post)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, post):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if post.network:
            member = Member.objects.filter(user=self.user, network=post.network).first()

        if post.channel and self.user == post.channel.moderator:
            return True

        if (
            self.user == post.author
            or (post.network and self.user == post.network.admin)
            or (member and member.type == Member.Types.Admin.value)
        ):
            return
        raise ErrorPermissions()

    def delete(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        self.check_access(post)

        # SavedPost.objects.filter(post=post).delete()
        if post.type == Post.Types.OFFER.value:
            inappnotification_type = InAppNotificationType.objects.get(slug="classfied-removed")
            post.create_inappnotifications(user=self.user, inappnotification_type=inappnotification_type)
        post.delete()
        try:
            if post.type == Post.Types.MEETING.value:
                delete_meeting(self.user, post.meeting_id)
        except:
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class PostForUserListView(PostListView):
    """
    Lists all the posts associated with the user.

    type -- Filter posts by type slug.
    category -- Filter posts matching the category provided
    query -- Filter posts matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/users/<username>/posts/

    form: posts.forms.PostForm

    """

    http_method_names = ["get"]

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        posts = Post.objects.filter(state=Post.States.ACTIVE.value, collection_post=False)
        user_ids = user.contactinformation_set.filter(user_contact__isnull=False).values_list(
            "user_contact__user_id", flat=True
        )
        queryset = posts.filter(Q(author=user) | Q(author__id__in=user_ids)).filter(
            Q(custom_privacy__icontains=user.id) | Q(custom_privacy__isnull=True)
        )

        # Fulltext filter
        params = self.request.GET
        member = None

        content_type = params.get("contentType", None)
        content_uid = params.get("contentUid", None)
        if content_type:
            if content_type == "network":
                if content_uid is None:
                    raise ErrorBadRequest(_("contentUid is required"))
                else:
                    content = get_object_or_404(Network, uid=content_uid)
                    queryset = posts.filter(author=user, network=content, visible_users__contains=[self.user.id])
                    member = Member.objects.filter(user=self.user, network=content).first()
                    if not member:
                        raise ErrorPermissions()
            elif content_type == "contacts":
                user_ids = ContactInformation.objects.filter(
                    imported_users=user, user_contact__isnull=False
                ).values_list("user_contact__user_id", flat=True)
                user_ids = [id for id in user_ids]
                user_ids.extend(user.profile.contact.imported_users.all().values_list("id", flat=True))
                queryset = queryset.filter(
                    visible_users__contains=[self.user.id],
                    content_type=ContentType.objects.get_for_model(ContactInformation),
                ) | posts.filter(
                    content_type=ContentType.objects.get_for_model(ContactInformation),
                    author__id__in=user_ids,
                ).filter(
                    Q(custom_privacy__isnull=True) | Q(custom_privacy__icontains=user.id)
                )
                if content_uid == "self":
                    queryset = queryset.for_custom_users(user_ids)

        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        category_slug = params.get("category")
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user)
        if params.get("near"):
            near = params.get("near")
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        else:
            queryset = queryset.order_by("-order_updated")
        if user != self.user:
            queryset = queryset.filter(collection_post=False, visible_users__contains=[self.user.id])
        return self.paginate(queryset)


class PostForNetworkView(PostListView):
    """
    Lists all the posts associated with the network.

    type -- Filter posts by type slug.
    category -- Filter posts matching the category provided
    query -- Filter posts matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/networks/<network_uid>/posts/

    form: posts.forms.PostForm

    """

    serializer_class = PostSerializer

    http_method_names = ["get", "post"]

    def check_network_credentials(self, network):

        if self.user.is_authenticated:
            try:
                profile = Profile.objects.get(user=self.user)
            except:
                raise ErrorCredentials()

            # Check levels and admin status
            if profile.is_network_admin:
                return True
        raise ErrorCredentials()

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        params = self.request.GET
        owner = params.get("owner", None)
        role = params.get("role", None)
        near = params.get("near")
        archived = request.GET.get("archived", False)
        archived = True if archived in ["True", "true", True, 1, "1"] else False

        network = self.network
        member = self.member

        if not member.member_role:
            raise ErrorCredentials()

        # Get data from cache if there is no filters in the requests
        default_params = [
            "udid",
            "app_id",
            "l",
            "apns",
            "format",
            "token",
            "gcmid",
            "limit",
            "offset",
        ]
        filters = any([key for key in request.GET.keys() if key not in default_params])
        offset = int(params.get("offset", 0))
        limit = int(params.get("limit", 10))
        if not filters and not offset > 20 and not limit > 10:
            key = f"N:{network.uid}-M:{member.uid}-POSTS"
            post_data = cache.get(key)
            if post_data:
                pager = PageUtil(request, post_data["count"])
                posts = post_data["data"][offset : limit + offset]
                update_user_details = params.get("update_user_details", False)
                post_last_seen_interverl = 61
                if member.posts_last_seen:
                    post_last_seen_interverl = (datetime.now()-member.posts_last_seen).total_seconds()
                if not update_user_details and post_last_seen_interverl > 60:
                    update_last_seen.delay(str(member.uid), content_type="member")
                    for post in posts:
                        VisitLogger().visited( 
                            {
                                "content_type": "Post",
                                "content_uid": post["uid"],
                                "username": self.user.id,
                            }
                        )
                res = {
                    "count": post_data["count"],
                    "next": pager.get_next_link(),
                    "previous": pager.get_previous_link(),
                    "objects": posts,
                }
                return JsonResponse(res)
        # Fetch from DB, if not present in cache
        queryset = Post.current_posts.filter(network=network, collection_post=False)
        queryset = queryset.filter(Q(state=Post.States.ACTIVE.value) | Q(state=Post.States.SOLD.value))
        queryset = queryset.filter(visible_users__contains=[self.user.id])

        if member.member_role.role.slug == "external":
            queryset = queryset.exclude(welcome_post=True)

        queryset = queryset.select_related("network", "channel", "folder", "section", "author")
        project_id = params.get("project_uid")
        if project_id and project_id not in ["null", "", None]:
            queryset = queryset.filter(project__uid=project_id)

        if owner:
            if owner == "me":
                queryset = queryset.filter(author=self.user)
            elif owner == "admin":
                queryset = queryset.filter(author__pk=network.admin_id)
            elif owner == "member":
                queryset = queryset.filter(author__id__in=network.member_networks.values_list("user", flat=True))
            elif owner == "merchant":
                queryset = queryset.filter(
                    author__id__in=network.merchant_networks.values_list("merchant__admin", flat=True)
                )

        if "only_me" in params:
            queryset = queryset.filter(author=self.user, custom_privacy=[self.user.id])

        if "rsvp" in params:
            rsvp = params.get("rsvp")
            uids = RSVP.objects.filter(attending=RSVP.Attending.from_slug(rsvp), user=self.user).values_list(
                "content_uid", flat=True
            )
            queryset = queryset.filter(uid__in=uids)

        if role is not None:
            search_pattern = '"role": "%s"' % role
            queryset = queryset.filter(role_details__icontains=search_pattern)
        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(content_privacy__icontains=search_pattern)
        queryset = (
            self.filter_results(queryset).with_pinned_post(network_uid).filter(visible_users__contains=[self.user.id])
        )

        if near:
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_("Invalid near parameter"))

            queryset = queryset.annotate_for_user(self.user)
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        else:
            queryset = queryset.annotate_for_user(self.user)
            queryset = queryset.order_by("-pinned", "-order_updated")
        update_user_details = params.get("update_user_details", False)
        if not update_user_details:
            update_last_seen.delay(str(member.uid), content_type="member")
        return self.paginate(queryset)

    def post(self, request, network_uid):

        if self.user.is_authenticated:
            data = self.data.copy()
            channel = data.get("channel", None)

            if not self.network:
                network = get_object_or_404(Network, uid=network_uid)
            else:
                network = self.network

            if channel:
                if not Channel.objects.filter(uid=channel).exists():
                    raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
                else:
                    channel = Channel.objects.get(uid=channel)
                    if not channel.network_id == network.uid:
                        raise ErrorCredentials()

                if not self.member:
                    raise ErrorPermissions()

                if not ChannelMember.objects.filter(
                    channel=channel,
                    member__user=self.user,
                    state=ChannelMember.States.Active.value,
                ).exists():
                    raise ErrorPermissions()

            images = data.getlist("images", [])
            if len(images) == 1 and "|" in images[0]:
                images = images[0].split("|")
                data.pop("images")
                data.setlist("images", images)

            form = PostForm(data)
            if form.is_valid():
                post = form.save()
                post.author = self.user
                post.point = self.user.profile.point
                if channel:
                    post.channel = channel
                member = self.member
                if member and member.member_role_id:
                    post.role_details = member.role_details

                post.network = network
                post.save()

                image_saved = False
                attachment_type = data.get("attachment_type", None)

                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(post)

                if attachment_type:
                    if (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(post)
                    elif (
                        PostAttachment.AttachmentTypes.from_slug(attachment_type)
                        == PostAttachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(post)
                    else:
                        form.save_attachment(post, attachment_type)

                choices = data.get("choices", None)
                if choices:
                    for items in choices.split("|"):
                        choice_dict = {}
                        for choice in items.split("<#>"):
                            if choice.split(":")[0].strip().startswith("choice"):
                                choice_dict["choice"] = choice.split(":")[1].strip()
                            if choice.split(":")[0].strip().startswith("order"):
                                choice_dict["order"] = int(choice.split(":")[1].strip())
                            if "order" in choice_dict.keys() and "choice" in choice_dict.keys():
                                ch = Choice(**choice_dict)
                                ch.post = post
                                ch.save()

                if post.type == Post.Types.EVENT.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-event")
                elif post.type == Post.Types.OFFER.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="classified-added")
                elif post.type == Post.Types.QUESTION.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-question")
                else:
                    inappnotification_type = InAppNotificationType.objects.get(slug="new-post")

                post.create_inappnotifications(self.user, inappnotification_type)

                if PostAttachment.objects.filter(post=post).exists():
                    inappnotification_type = InAppNotificationType.objects.get(slug="post-attachment")
                    post.create_inappnotifications(self.user, inappnotification_type)

                post.summarized = post.get_serialized_data
                post.update_related_counts
                post.save()

                if network and network.points_earning:
                    reward_trigger = network.reward_trigger.filter(trigger="post-create").first()
                    if reward_trigger:
                        Reward.assign_to_user(
                            user=self.user,
                            reward_trigger=reward_trigger,
                            context=reward_trigger.context,
                            condition_table=post,
                            member=member,
                        )

                post = Post.objects.filter(uid=post.uid).annotate_for_user(self.user)[0]
                serializer = PostSerializer(instance=post).data

                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(user_id__in=post.visible_users, network=network).exists():
                    ZapierSubscription.fetch_push_to_zapier(post, serializer)

                return Response(serializer, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class GalleryForPostListView(GalleryForContentListView):
    PARENT_CLASS = Post


class UserPostCalenderView(BaseView):
    serializer_class = PostSerializer

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        params = self.request.GET
        post_type = params.get("type", "")
        network = self.network
        member = self.member
        if not member:
            raise ErrorPermissions()
        if post_type == "event":
            types = [Post.Types.EVENT.value]
        elif post_type == "meeting":
            types = [Post.Types.MEETING.value]
        else:
            types = [Post.Types.MEETING.value, Post.Types.EVENT.value]
        event_uids = RSVP.objects.filter(
            network=network,
            user=self.user,
            content_type=ContentType.objects.get_for_model(Post),
        ).values_list("content_uid", flat=True)

        queryset = Post.objects.filter(network=network, author=self.user) | Post.objects.filter(uid__in=event_uids)
        queryset = (
            queryset.filter(type__in=types, state=Post.States.ACTIVE.value)
            .select_related("network", "channel", "folder", "section", "author")
            .annotate_for_user(self.user)
        )
        if "date" in params:
            event_date = dparser.parse(params.get("date"), fuzzy=True)
            queryset = queryset.filter(starts__date=event_date.date())
        return self.paginate(queryset)


class PostSubTasksView(BaseView):

    serializer_class = ToDoSerializer

    def get(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        network = post.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorPermissions()

        queryset = ToDo.sub_tasks.filter(
            visible_users__contains=[self.user.id],
            content_type=ContentType.objects.get_for_model(post),
            content_uid=post_uid,
        )
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)


class ViewForPostListView(BaseView):

    serializer_class = UserSerializer

    def get(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        network = post.network
        self.network = network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()

        queryset = post.visited_users.all()
        return self.paginate(queryset)


class ZapPostListView(BaseView):
    permission_classes = (AllowAny,)
    serializer_class = PostSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        post = Post.objects.filter(network_id=network_uid, type=Post.Types.POST.value).first()
        data = {
            "uid": "190c8f66-3316-45de-8e25-5f644da22894",
            "author": {
                "username": "username",
                "first_name": "Jhon",
                "last_name": "Davis",
                "images": [],
                "userId": 123,
                "name": "John Davis",
            },
            "network": "f1f72d60-33d7-448d-b3a0-8df514895727",
            "body": "Sample Post Body",
            "created": "2022-09-11 12:59:25+0000",
            "title": "Sample Title",
            "channel": {
                "uid": "id",
                "name": "UI/UX Team",
            },
        }
        if post:
            data = PostSerializer(post, network=network).data
        return Response(
            {"eventType": "New Post", "object": data, "network": network_uid}, status=status.HTTP_201_CREATED
        )


class ZapEventsListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = PostSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        event = Post.objects.filter(network_id=network_uid, type=Post.Types.EVENT.value).first()
        data = {
            "uid": "190c8f66-3316-45de-8e25-5f644da22894",
            "author": {
                "username": "username",
                "first_name": "Jhon",
                "last_name": "Davis",
                "images": [],
                "userId": 123,
                "name": "John Davis",
            },
            "network": "f1f72d60-33d7-448d-b3a0-8df514895727",
            "body": "Event Details",
            "created": "2022-09-11 12:59:25+0000",
            "ends": "2022-09-11 12:59:25+0000",
            "starts": "2022-09-11 12:59:25+0000",
            "title": "Event Title",
            "channel": {
                "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                "name": "UI/UX Team",
            },
            "location_name": "Event Location",
            "rsvp_count": 0,
            "rsvp_maybe_count": 0,
            "rsvp_no_count": 0,
            "rsvp_yes_count": 0,
        }
        if event:
            data = PostSerializer(event, network=network).data
        return Response(
            {"eventType": "New Event", "object": data, "network": network_uid}, status=status.HTTP_201_CREATED
        )