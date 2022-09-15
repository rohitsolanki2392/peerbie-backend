import logging
import pytz
# import operator
# from itertools import chain
from datetime import datetime
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
import dateutil.parser as dparser

# from django.core.exceptions import ValidationError
from django.contrib.auth.models import User
from django.contrib.gis.db.models.functions import GeometryDistance
from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from utils.views.branchio import generate_branch_io_share_url
from utils.views.zoom_helper import create_meeting, delete_meeting, update_meeting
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

from ..models import Post, PostAttachment, Choice
from ..forms import PostForm
from ..serializers import PostSerializer
# from utils.helpers import get_privacy_filtered_results
from issues.serializers import ToDoSerializer
from issues.models import ToDo
# from oauth2_provider.models import RefreshToken


# from django.db.models import Prefetch


loger = logging.getLogger('commands')


class ContentError(Exception):
    pass


class PostViewBase(BaseView):

    serializer_class = PostSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(',')
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest('Invalid near parameter')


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
        filter_name = params.get('type', None)
        category_slug = params.get('category', None)
        if filter_name:
            queryset = queryset.filter(type=Post.Types.from_slug(filter_name))

        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        # Fulltext filter
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        # if sort_pinned:
        #     sort_order = ['-pinned']
        sort_order.append('-created')
        queryset = queryset.order_by(*sort_order)

        if self.user and self.user.profile.point:
            point = self.user.profile.point
            # queryset.distance(point).order_by('distance')
            queryset = queryset.annotate(
                distance=GeometryDistance("point", point)).order_by("distance")

        channel = params.get('channel', None)
        if channel:
            queryset = queryset.filter(channel_id=channel)
        tag = params.get('tag', None)
        if tag:
            if not Tag.objects.filter(user=self.user, label=tag).exists():
                return queryset.filter(uid__in=[])
            else:
                tag = Tag.objects.filter(user=self.user, label=tag).only('uid').first()
                queryset = queryset.filter(contact_tags=tag)

        if params.get('saved'):
            # print hack here
            pass
            # post_uids = SavedPost.objects.filter(user=self.user).values_list('post__uid', flat=True)
            # queryset = queryset.filter(uid__in=post_uids)

        if params.get('condition'):
            condition = Post.ConditionType.from_slug(params.get('condition'))
            queryset = queryset.filter(condition=condition)
        if params.get('near'):
            near = params.get('near')
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_('Invalid near parameter'))

            # self.user and self.user.profile.point:
            # point = self.user.profile.point
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        queryset = queryset.distinct()
        return queryset

    def post(self, request):

        if self.user.is_authenticated:
            data = self.data.copy()
            if not request.META.get('HTTP_USER_AGENT', '') == 'Zapier':
                images = data.getlist('images', [])
                if len(images) == 1 and '|' in images[0]:
                    images = images[0].split('|')
                    data.pop("images")
                    data.setlist('images', images)
            else:
                if "starts" in data:
                    data["starts"] = str(datetime.fromisoformat(data["starts"]).astimezone(pytz.utc)).split("+")[0]
                if "ends" in data:
                    data["ends"] = str(datetime.fromisoformat(data["ends"]).astimezone(pytz.utc)).split("+")[0]
            custom_privacy = data.get('custom_privacy', None)
            # if custom_privacy:
            #     if not custom_privacy.startswith('['):
            #         tag = Tag.objects.filter(user=self.user, label=custom_privacy).first()
            #         if tag:
            #             user_ids = ContactInformation.objects.filter(
            #                 tags=tag, imported_users=self.user).values_list('user_contact__user_id', flat=True)
            #             custom_privacy = str([id for id in user_ids if id])
            if data.get('tag') and Tag.objects.filter(user=self.user, label=data.get('tag')).exists():
                tag = Tag.objects.filter(user=self.user, label=data.get('tag')).only('uid').first()
                user_ids = ContactInformation.objects.filter(
                    tags=tag, imported_users=self.user).values_list('user_contact__user_id', flat=True)
                custom_privacy = str([id for id in user_ids if id])

            shareable = data.get('shareable', True)
            if shareable in ['True', 'true', True, 1, '1']:
                shareable = True
            elif shareable in ['False', 'false', False, 0, '0']:
                shareable = False
            data['shareable'] = shareable
            commentable = data.get('commentable', True)
            if commentable in ['True', 'true', True, 1, '1']:
                commentable = True
            elif commentable in ['False', 'false', False, 0, '0']:
                commentable = False
            data['commentable'] = commentable

            public = data.get('public', True)
            if public in ['True', 'true', True, 1, '1']:
                public = True
            elif public in ['False', 'false', False, 0, '0']:
                public = False
            data['public'] = public

            fixed_price = data.get('fixed_price', True)
            if fixed_price in ['True', 'true', True, 1, '1']:
                fixed_price = True
            elif fixed_price in ['False', 'false', False, 0, '0']:
                fixed_price = False
            data['fixedPrice'] = fixed_price

            show_results = data.get('showR_results', True)
            if show_results in ['True', 'true', True, 1, '1']:
                show_results = True
            elif show_results in ['False', 'false', False, 0, '0']:
                show_results = False
            data['showResults'] = show_results
            attachment_type = data.get('attachment_type', None)
            if attachment_type:
                if PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.URL.value and not data.get('url'):
                    raise ErrorBadRequest('url should be specified')
                elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                    raise ErrorBadRequest('location should be specified')
                elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                    raise ErrorBadRequest('member should be specified')

            form = PostForm(data)
            if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
            if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))

            duration = data.get('duration', 30)
            hashtags = data.get('hashtags', '').split(',')
            for hashtag in hashtags:
                if len(hashtag) >= 60:
                    raise ErrorBadRequest('hashtag %s cant be this long,' % hashtag)

            if form.is_valid():
                post = form.save()
                post.author = self.user
                post.point = self.user.profile.point
                # try:
                #     content_class, content_pk = self.guess_content()
                # except ContentError as e:
                #     raise ErrorBadRequest(e.message)
                # if content_class and content_pk:
                #     content = get_object_or_404(content_class, pk=content_pk)
                #     post.content = content
                #     if isinstance(content, Network):
                #         if Member.objects.filter(user=self.user, network=content).exists():
                #             member = Member.objects.filter(user=self.user, network=content)[0]
                #             if member.member_role:
                #                 post.role_details = member.role_details
                #         post.network = content

                post.duration = duration
                post.save()
                image_saved = False
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(post)

                if attachment_type:
                    if PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                            PostAttachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                            PostAttachment.AttachmentTypes.URL.value:
                        form.save_url(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                            PostAttachment.AttachmentTypes.LOCATION.value:
                        form.save_location(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                            PostAttachment.AttachmentTypes.MEMBER.value:
                        form.save_member(post)
                    else:
                        form.save_attachment(post, attachment_type)

                if self.data.get('contentType', None):
                    if self.data.get('contentType') == 'contacts':
                        post.content_type = ContentType.objects.get_for_model(ContactInformation)

                        tag = self.data.get('tag', None)
                        if tag and Tag.objects.filter(user=self.user, label=tag).exists():
                            tag = Tag.objects.filter(user=self.user, label=tag).first()
                            user_ids = ContactInformation.objects.filter(
                                tags=tag, imported_users=self.user).values_list('user_contact__user_id', flat=True)
                            post.custom_privacy = str([id for id in user_ids if id])
                            post.contact_tags.add(tag)

                if not post.custom_privacy:
                    post.custom_privacy = custom_privacy
                # Save 'content_privacy'
                if self.data.get('content_privacy', None):
                    post.content_privacy = self.data.get('content_privacy')
                for hashtag in hashtags:
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=post.network)[0]
                    if hashtag not in post.tags.all():
                        post.tags.add(hashtag)

                if 'mentioned_users' in data:
                    for mentioned_user in data.get('mentioned_users').split(','):
                        mentioned_user = mentioned_user.strip()
                        if User.objects.filter(username=mentioned_user).exists():
                            user = User.objects.get(username=mentioned_user)
                            if user not in post.mentioned_users.all():
                                post.mentioned_users.add(user)
                post.save()

                choices = self.data.get('choices', None)
                if choices:
                    for items in choices.split('|'):
                        choice_dict = {}
                        for choice in items.split('<#>'):
                            if choice.split(':')[0].strip().startswith('choice'):
                                choice_dict['choice'] = choice.split(':')[1].strip()
                            if choice.split(':')[0].strip().startswith('order'):
                                choice_dict['order'] = int(choice.split(':')[1].strip())
                            if 'order' in choice_dict.keys() and 'choice' in choice_dict.keys():
                                ch = Choice(**choice_dict)
                                ch.post = post
                                ch.save()
                if post.type == Post.Types.EVENT.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-event')
                elif post.type == Post.Types.OFFER.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='classified-added')
                elif post.type == Post.Types.QUESTION.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-question')
                # elif post.type == Post.Types.MEETING.value:
                #     inappnotification_type = InAppNotificationType.objects.get(slug='new-meeting')
                else:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-post')

                post.create_inappnotifications(self.user, inappnotification_type)

                pinned_post = data.get('pinned_post', False)
                old_post = None
                if post.network and pinned_post in ['True', 'true', True, 1, '1']:
                    if post.network.pinned_post:
                        old_post = post.network.pinned_post
                    post.network.pinned_post = post
                    post.network.save()
                    if old_post:
                        old_post.delete_from_cache()

                if post.network and post.network.points_earning:
                    reward_trigger = post.network.reward_trigger.filter(trigger='post-create').first()
                    member = Member.objects.filter(user=self.user, network=post.network).first()
                else:
                    reward_trigger = RewardTrigger.objects.filter(
                        trigger='post-create', context=RewardTrigger.Contexts.SYSTEM.value).first()
                    member = None
                if reward_trigger:
                    Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
                                          context=reward_trigger.context, condition_table=post, member=member)
                post.share_url = generate_branch_io_share_url(post)

                if post.type == Post.Types.MEETING.value:
                    meeting_data = {
                        "title": post.title,
                        "starts": post.starts,
                        "duration": int(post.duration) if post.duration else 30,
                        "password": post.meeting_password,
                        "description": post.body
                    }
                    data = create_meeting(self.user, meeting_data)
                    if data:
                        post.join_url = data['join_url']
                        post.start_url = data['start_url']
                        if 'password' in data:
                            post.meeting_password = data['password']
                        post.meeting_id = data['id']
                        if data.get('reccurence', None):
                            post.reccurence = data['reccurence']

                post.save()
                post.delete_from_cache()
                post.summarized = post.get_serialized_data
                post.update_related_counts
                post.save()
                post = Post.objects.filter(uid=post.uid).annotate_for_user(self.user)[0]
                post.summarized = post.get_serialized_data
                if not post.summarized['attachment_details']:
                    post.summarized['attachment_details'] = post.attachment_details
                post.save()
                serializer = PostSerializer(instance=post)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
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

        if self.user != post.author:
            raise ErrorPermissions()

        return

    def get(self, request, post_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Post.objects.filter(uid=post_uid, visible_users__id=self.user.id).annotate_for_user(self.user)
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
            data = PostSerializer(instance=post, user=self.user).data
            data['state'] = Post.States.to_slug(post.state)
            return Response(data, status=status.HTTP_200_OK)

    def put(self, request, post_uid):

        post = get_object_or_404(Post, pk=post_uid)
        self.check_resource_ownership(post)
        data = self.data.copy()

        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        images = data.getlist('images', [])
        channel = data.get('channel', None)
        project_post = data.get('project_post', False)
        data['channel'] = channel
        shareable = data.get('shareable', True)
        if shareable in ['True', 'true', True, 1, '1']:
            shareable = True
        elif shareable in ['False', 'false', False, 0, '0']:
            shareable = False
        data['shareable'] = shareable
        commentable = data.get('commentable', True)
        if commentable in ['True', 'true', True, 1, '1']:
            commentable = True
        elif commentable in ['False', 'false', False, 0, '0']:
            commentable = False
        data['commentable'] = commentable

        public = data.get('public', True)
        if public in ['True', 'true', True, 1, '1']:
            public = True
        elif public in ['False', 'false', False, 0, '0']:
            public = False
        data['public'] = public

        fixed_price = data.get('fixed_price', True)
        if fixed_price in ['True', 'true', True, 1, '1']:
            fixed_price = True
        elif fixed_price in ['False', 'false', False, 0, '0']:
            fixed_price = False
        data['fixedPrice'] = fixed_price

        show_results = data.get('show_results', True)
        if show_results in ['True', 'true', True, 1, '1']:
            show_results = True
        elif show_results in ['False', 'false', False, 0, '0']:
            show_results = False
        data['showResults'] = show_results

        if project_post in ['True', 'true', True, 1, '1']:
            project_post = True
        elif project_post in ['False', 'false', False, 0, '0']:
            project_post = False
        data['project_post'] = project_post
        if len(images) == 1 and '|' in images[0]:
            images = images[0].split('|')
            data.pop("images")
            data.setlist('images', images)

        title = data.get('title', None)
        if title and post.category.name in title:
            data['title'] = title.replace('(%s) ' % post.category.name, '')

        hashtags = data.get('hashtags', '').split(',')
        for hashtag in hashtags:
            if len(hashtag) >= 60:
                raise ErrorBadRequest('hashtag %s cant be this long,' % hashtag)

        form = PostForm(data, instance=post)
        if form.is_valid():
            post = form.save()

            tag = data.get('tag', None)
            post.content_privacy = content_privacy
            post.custom_privacy = custom_privacy
            if not channel:
                post.channel = None
            post.save()
            post.tags.remove()
            for hashtag in hashtags:
                hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=post.network)[0]
                if hashtag not in post.tags.all():
                    post.tags.add(hashtag)
            if 'mentioned_users' in data:
                for mentioned_user in data.get('mentioned_users').split(','):
                    mentioned_user = mentioned_user.strip()
                    if User.objects.filter(username=mentioned_user).exists():
                        user = User.objects.get(username=mentioned_user)
                        if user not in post.mentioned_users.all():
                            post.mentioned_users.add(user)
            if tag and Tag.objects.filter(user=self.user, label=tag):
                tag = Tag.objects.filter(user=self.user, label=tag).first()
                user_ids = ContactInformation.objects.filter(
                    tags=tag, imported_users=self.user).values_list('user_contact__user_id', flat=True)
                post.custom_privacy = [id for id in user_ids if id]
                post.contact_tags = []
                post.contact_tags.add(tag)

            if post.type == Post.Types.MEETING.value:
                meeting_data = {
                    "title": post.title,
                    "starts": post.starts,
                    "password": post.meeting_password,
                    "description": post.body
                }
                if post.duration:
                    meeting_data["duration"] = int(post.duration)

                update_meeting(self.user, meeting_data, post.meeting_id)
            post.save()
            image_saved = False
            if self.data.get('images', None):
                image_saved = True
                form.save_m2m(post)

            attachment_type = self.data.get('attachment_type', None)
            if attachment_type:
                if PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.PHOTO.value:
                    if not image_saved:
                        form.save_m2m(post)
                elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.URL.value:
                    form.save_url(post)
                elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.LOCATION.value:
                    form.save_location(post)
                elif PostAttachment.AttachmentTypes.from_slug(attachment_type) == \
                        PostAttachment.AttachmentTypes.MEMBER.value:
                    form.save_member(post)
                else:
                    form.save_attachment(post, attachment_type)
            if not image_saved and not attachment_type:
                PostAttachment.objects.filter(post=post).delete()

            inappnotification_type = None
            if post.type == Post.Types.EVENT.value:
                inappnotification_type = InAppNotificationType.objects.get(slug='event-updated')
            elif post.type == Post.Types.OFFER.value and post.state == Post.States.SOLD.value:
                inappnotification_type = InAppNotificationType.objects.get(slug='classified-sold')

            if inappnotification_type:
                post.create_inappnotifications(self.user, inappnotification_type)

            pinned_post = data.get('pinned_post', None)
            old_post = None
            if post.network:
                network = post.network
                if network.pinned_post:
                    old_post = post.network.pinned_post
                if pinned_post in ['True', 'true', True, 1, '1']:
                    network.pinned_post = post
                    network.save()
                elif pinned_post in ['False', 'false', False, 0, '0'] and network.pinned_post == post:
                    network.pinned_post = None
                    network.save()
                if old_post:
                    old_post.delete_from_cache()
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

        if self.user == post.author or (post.network and self.user == post.network.admin) or\
                (member and member.type == Member.Types.Admin.value):
            return
        raise ErrorPermissions()

    def delete(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        self.check_access(post)

        # SavedPost.objects.filter(post=post).delete()
        if post.type == Post.Types.OFFER.value:
            inappnotification_type = InAppNotificationType.objects.get(slug='classfied-removed')
            post.create_inappnotifications(user=self.user, inappnotification_type=inappnotification_type)
        post.visible_users.set([])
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

    def get(self, request, username):
        user = get_object_or_404(User, username=username)
        posts = Post.objects.filter(state=Post.States.ACTIVE.value, collection_post=False)
        user_ids = user.contactinformation_set.filter(user_contact__isnull=False).values_list(
            'user_contact__user_id', flat=True)
        queryset = posts.filter(Q(author=user) | Q(author__id__in=user_ids)).filter(
            Q(custom_privacy__icontains=user.id) | Q(custom_privacy__isnull=True))

        # Fulltext filter
        params = self.request.GET
        member = None

        content_type = params.get('contentType', None)
        content_uid = params.get('contentUid', None)
        if content_type:
            if content_type == 'network':
                if content_uid is None:
                    raise ErrorBadRequest(_('contentUid is required'))
                else:
                    content = get_object_or_404(Network, uid=content_uid)
                    queryset = posts.filter(author=user, network=content, visible_users__id=self.user.id)
                    member = Member.objects.filter(user=self.user, network=content).first()
                    if not member:
                        raise ErrorPermissions()
                    # if user != self.user:
                    #     queryset = get_privacy_filtered_results(member, queryset, self.user)

                    # queryset = queryset.filter(Q(custom_privacy__icontains=user.id) | Q(custom_privacy__isnull=True))
            elif content_type == 'contacts':
                user_ids = ContactInformation.objects.filter(
                    imported_users=user, user_contact__isnull=False).values_list('user_contact__user_id', flat=True)
                user_ids = [id for id in user_ids]
                user_ids.extend(user.profile.contact.imported_users.all().values_list('id', flat=True))
                queryset = queryset.filter(
                    visible_users__id=self.user.id,
                    content_type=ContentType.objects.get_for_model(ContactInformation)) | posts.filter(
                    content_type=ContentType.objects.get_for_model(ContactInformation),
                    author__id__in=user_ids).filter(Q(custom_privacy__isnull=True) |
                                                    Q(custom_privacy__icontains=user.id))
                if content_uid == 'self':
                    queryset = queryset.for_custom_users(user_ids)

        if 'role' in params:
            search_pattern = '"role": "%s"' % (params['role'])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        category_slug = params.get('category')
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user)
        if params.get('near'):
            near = params.get('near')
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_('Invalid near parameter'))

            # self.user and self.user.profile.point:
            # point = self.user.profile.point
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        else:
            queryset = queryset.order_by('-modified')
        if user != self.user:
            queryset = queryset.filter(collection_post=False, visible_users__id=self.user.id)
            # if member:
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
        # update_user_details = params.get('update_user_details', False)
        # if not update_user_details:
        #     update_last_seen.delay(str(user.profile.id), content_type='profile')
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
            raise ErrorPermissions()

        # filter_keys = [
        #     'type', 'category', 'query', 'channel', 'condition',
        #     'tag', 'saved', 'owner', 'role', 'only_me', 'rsvp']
        params = self.request.GET
        owner = params.get("owner", None)
        role = params.get('role', None)
        near = params.get('near')
        # channel_uid = params.get("channel", None)
        archived = request.GET.get('archived', False)
        archived = True if archived in ['True', 'true', True, 1, '1'] else False
        network = get_object_or_404(
            Network.objects.only('uid', 'admin', 'pinned_post', 'show_contents_from_period'), uid=network_uid)
        member = Member.objects.filter(
            user=self.user, network=network).select_related(
            'network', 'user', 'member_role', 'member_role__role').only(
            'user__id', 'network__uid', 'role_details', 'membership_level',
            'posts_last_seen', 'state', 'member_role', 'member_role__role').first()
        if not member:
            raise ErrorPermissions()
        if not member.member_role:
            raise ErrorBadRequest('Please update role')
        # Device.objects.filter(user=request.user, network__isnull=True).update(network=network)

        queryset = Post.current_posts.filter(network=network, collection_post=False)
        queryset = queryset.filter(Q(state=Post.States.ACTIVE.value) | Q(state=Post.States.SOLD.value))
        # author_posts = queryset.filter(author=self.user)

        # queryset = get_privacy_filtered_results(
        #     member, queryset, self.user, channel_uid, archived=archived)
        # queryset = queryset | author_posts
        queryset = queryset.filter(visible_users__id=self.user.id)

        if member.member_role.role.slug == 'external':
            queryset = queryset.exclude(welcome_post=True)

        # posts_from = datetime.now() - timedelta(days=network.show_contents_from_period)
        # limit = params.get('limit')
        # offset = params.get('offset', 0)

        # if member.posts_last_seen:
        #     posts_from = posts_from if posts_from < member.posts_last_seen else member.posts_last_seen

        # if not any(name in params for name in filter_keys):
        #     filtered_query = True
        #     self.paginator.filtered_query = True
        #     queryset = base_queryset.filter(modified__gte=posts_from)
        # else:
        #     filtered_query = False
        #     self.paginator.filtered_query = False
        #     queryset = base_queryset

        # if limit and offset and int(limit) + int(offset) >= queryset.count() and filtered_query:
        #     self.paginator.filtered_query = False
        #     queryset = base_queryset.filter(modified__lte=posts_from)

        # # queryset = queryset.filter(Q(state=Post.States.ACTIVE.value) | Q(state=Post.States.SOLD.value))
        # # author_posts = queryset.filter(author=self.user)

        # # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)

        # # queryset = queryset | author_posts

        # if not queryset.exists() and filtered_query:
        #     # Additional precautions not to skip out posts.
        #     filtered_query = False
        #     self.paginator.filtered_query = False
        #     queryset = base_queryset

        queryset = queryset.select_related(
            'network', 'channel', 'folder')

        # queryset = queryset.select_related(
        #     'author', 'network', 'channel', 'folder', 'last_comment', 'author__profile__image')

        if owner:
            if owner == 'me':
                queryset = queryset.filter(author=self.user)
            elif owner == 'admin':
                queryset = queryset.filter(author__pk=network.admin_id)
            elif owner == 'member':
                queryset = queryset.filter(author__id__in=network.member_networks.values_list("user", flat=True))
            elif owner == 'merchant':
                queryset = queryset.filter(
                    author__id__in=network.merchant_networks.values_list("merchant__admin", flat=True))

        if 'only_me' in params:
            queryset = queryset.filter(author=self.user, custom_privacy=[self.user.id])

        if 'rsvp' in params:
            rsvp = params.get('rsvp')
            uids = RSVP.objects.filter(
                attending=RSVP.Attending.from_slug(rsvp), user=self.user).values_list('content_uid', flat=True)
            queryset = queryset.filter(uid__in=uids)

        if role is not None:
            search_pattern = '"role": "%s"' % role
            queryset = queryset.filter(role_details__icontains=search_pattern)
        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(content_privacy__icontains=search_pattern)
        # if offset == 0 and network.pinned_post_id and network.pinned_post not in queryset:
        #     queryset = Post.objects.filter(uid=network.pinned_post_id) | queryset
        queryset = self.filter_results(queryset).with_pinned_post(network_uid).filter(visible_users__id=self.user.id)

        if near:
            try:
                self.point = self.parse_point(near)
            except:
                raise ErrorBadRequest(_('Invalid near parameter'))

            # self.user and self.user.profile.point:
            # point = self.user.profile.point
            queryset = queryset.annotate_for_user(self.user)
            queryset = queryset.order_by(-GeometryDistance("point", self.point))
        else:
            queryset = queryset.annotate_for_user(self.user)
            queryset = queryset.order_by('-pinned', '-modified')
            # if not/ any(name in params for name in filter_keys) and network.pinned_post:
            # if network.pinned_post_id and queryset.filter(uid=network.pinned_post_id).exists():
            #     queryset = list(chain(Post.objects.filter(
            #         uid=network.pinned_post_id).select_related(
            #         'author', 'author__profile', 'network',
            #         'last_comment', 'last_comment__user', 'last_comment__user__profile',
            #         'channel', 'folder').annotate_for_user(self.user), queryset.exclude(
            #         uid=network.pinned_post_id)))
        update_user_details = params.get('update_user_details', False)
        if not update_user_details:
            update_last_seen.delay(str(member.uid), content_type='member')
        return self.paginate(queryset)

    def post(self, request, network_uid):

        if self.user.is_authenticated:
            data = self.data.copy()
            channel = data.get('channel', None)
            network = get_object_or_404(Network, uid=network_uid)
            if channel:
                if not Channel.objects.filter(uid=channel).exists():
                    raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
                else:
                    channel = Channel.objects.get(uid=channel)
                    if not channel.network == network:
                        raise ErrorCredentials()
                if not Member.objects.filter(Q(network=network, user=self.user, state=Member.States.Active.value) &
                                             Q(expires__isnull=True) | Q(expires__gt=datetime.utcnow())).exists():
                    raise ErrorPermissions()

                if not ChannelMember.objects.filter(
                    channel=channel, member__user=self.user,
                        state=ChannelMember.States.Active.value).exists():
                    raise ErrorPermissions()

            images = data.getlist('images', [])
            if len(images) == 1 and '|' in images[0]:
                images = images[0].split('|')
                data.pop("images")
                data.setlist('images', images)
            form = PostForm(data)
            if form.is_valid():
                post = form.save()
                post.author = self.user
                post.point = self.user.profile.point
                # try:
                #     content_class, content_pk = self.guess_content()
                # except ContentError as e:
                #     raise ErrorBadRequest(e.message)
                # if content_class and content_pk:
                #     content = get_object_or_404(content_class, pk=content_pk)
                #     post.content = content
                if channel:
                    post.channel = channel
                    # if not post.content:
                    #     post.content = network
                member = Member.objects.filter(user=self.user, network=network).first()
                if member and member.member_role:
                    post.role_details = member.role_details

                post.network = network
                post.save()
                image_saved = False
                attachment_type = data.get('attachment_type', None)
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(post)

                if attachment_type:
                    if PostAttachment.AttachmentTypes.from_slug(attachment_type) ==\
                            PostAttachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) ==\
                            PostAttachment.AttachmentTypes.URL.value:
                        form.save_url(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) ==\
                            PostAttachment.AttachmentTypes.LOCATION.value:
                        form.save_location(post)
                    elif PostAttachment.AttachmentTypes.from_slug(attachment_type) ==\
                            PostAttachment.AttachmentTypes.MEMBER.value:
                        form.save_member(post)
                    else:
                        form.save_attachment(post, attachment_type)

                choices = data.get('choices', None)
                if choices:
                    for items in choices.split('|'):
                        choice_dict = {}
                        for choice in items.split('<#>'):
                            if choice.split(':')[0].strip().startswith('choice'):
                                choice_dict['choice'] = choice.split(':')[1].strip()
                            if choice.split(':')[0].strip().startswith('order'):
                                choice_dict['order'] = int(choice.split(':')[1].strip())
                            if 'order' in choice_dict.keys() and 'choice' in choice_dict.keys():
                                ch = Choice(**choice_dict)
                                ch.post = post
                                ch.save()
                if post.type == Post.Types.EVENT.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-event')
                elif post.type == Post.Types.OFFER.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='classified-added')
                elif post.type == Post.Types.QUESTION.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-question')
                else:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-post')

                post.create_inappnotifications(self.user, inappnotification_type)
                if PostAttachment.objects.filter(post=post).exists():
                    inappnotification_type = InAppNotificationType.objects.get(slug='post-attachment')
                    post.create_inappnotifications(self.user, inappnotification_type)
                post.summarized = post.get_serialized_data
                post.update_related_counts
                post.save()
                network = network or post.network
                if network and network.points_earning:
                    reward_trigger = network.reward_trigger.filter(trigger='post-create').first()
                    if reward_trigger:
                        Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
                                              context=reward_trigger.context, condition_table=post, member=member)
                post = Post.objects.filter(uid=post.uid).annotate_for_user(self.user)[0]
                serializer = PostSerializer(instance=post)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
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
        post_type = params.get('type', '')
        network = get_object_or_404(Network, uid=network_uid)
        member = Member.objects.filter(
            user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()
        if post_type == 'event':
            types = [Post.Types.EVENT.value]
        elif post_type == 'meeting':
            types = [Post.Types.MEETING.value]
        else:
            types = [Post.Types.MEETING.value, Post.Types.EVENT.value]
        event_uids = RSVP.objects.filter(
            network=network, user=self.user,
            content_type=ContentType.objects.get_for_model(Post)).values_list('content_uid', flat=True)

        queryset = Post.objects.filter(
            network=network, author=self.user) | Post.objects.filter(uid__in=event_uids)
        queryset = queryset.filter(
            type__in=types,
            state=Post.States.ACTIVE.value).annotate_for_user(self.user)
        if 'date' in params:
            event_date = dparser.parse(params.get('date'), fuzzy=True)
            queryset = queryset.filter(starts__date=event_date.date())
        return self.paginate(queryset)


class PostSubTasksView(BaseView):

    serializer_class = ToDoSerializer

    def get(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        network = post.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = ToDo.sub_tasks.filter(
            visible_users__id=self.user.id,
            content_type=ContentType.objects.get_for_model(post),
            content_uid=post_uid)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)


class ViewForPostListView(BaseView):

    serializer_class = UserSerializer

    def get(self, request, post_uid):
        post = get_object_or_404(Post, pk=post_uid)

        network = post.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()

        queryset = post.visited_users.all()
        return self.paginate(queryset)


class ZapPostListView(BaseView):

    serializer_class = PostSerializer

    def get(self, request, network_uid):
        data = {'my_relations': {'rsvp': None,
                                 'like': None,
                                 'flagged': None,
                                 'attending': None,
                                 'welcome': None,
                                 'vote': None,
                                 'choice': None,
                                 'muted': None,
                                 'reminder': None
                                 },
                'new_post': False,
                'uid': '75f38c61-5d68-43e5-910b-63de9edeebfe',
                'author': {'username': '905051494683',
                           'first_name': 'Hulusi',
                           'last_name': 'Tunç',
                           'images': [],
                           'userId': 9601,
                           'name': 'Hulusi Tunç',
                           'email': 'hulusitunc1@gmail.com',
                           'formatted_role': 'Employee-Research and Development-this month-UI UX-Üsküdar-Semih Secer',
                           'primary_role': 'UI UX',
                           'member_id': '5a53a830-6da2-4993-bde3-2ec97e627b1f'
                           },
                'network': 'f1f72d60-33d7-448d-b3a0-8df514895727',
                'body': 'Metinler Temsili Olarak eklenmiştir.',
                'commentable': True,
                'condition': 'none',
                'created': '2022-09-11 12:59:25+0000',
                'custom_privacy': None,
                'duration': '30',
                'ends': None,
                'join_url': None,
                'meeting_id': None,
                'meeting_password': None,
                'meeting_status': 1,
                'mentioned_users': [{'username': '905462665746',
                                     'first_name': 'Semih',
                                     'last_name': 'Secer',
                                     'images': [
                                         {'url': 'https://media.peerbie.com/uploads/0/a/0a06d7cdbb58f6a58bd9955b8d0972bb8c7cafbd',
                                          'thumbnails': {
                                              '112': 'https://media.peerbie.com/uploads/0/a/0a06d7cdbb58f6a58bd9955b8d0972bb8c7cafbd.112x112_q85_crop.jpg',
                                              '120': 'https://media.peerbie.com/uploads/0/a/0a06d7cdbb58f6a58bd9955b8d0972bb8c7cafbd.120x120_q85_crop.jpg'},
                                          'uid': '0a06d7cdbb58f6a58bd9955b8d0972bb8c7cafbd',
                                          'sizes': {'width': 1538, 'height': 2048},
                                          'name': 'image.jpg',
                                          'owner': '905462665746',
                                          'type': 'image/jpeg',
                                          'created': '2020-12-29 10:26:12+0000'}],
                                     'userId': 249,
                                     'name': 'Semih Secer',
                                     'email': 'semih23@peerbie.com',
                                     'formatted_role': 'Employee-Board Of Directors-6 years and 3 months-CEO-Founder-Taksim',
                                     'primary_role': 'CEO-Founder',
                                     'member_id': '0d7d7fe5-ef7b-4fb9-842f-79cd90c2b002'}],
                'pinned_post': False,
                'rating': 0,
                'share_url': 'https://mywork.peerbie.com/2qsnlZfHetb',
                'shareable': True,
                'show_results': True,
                'start_url': None,
                'starts': None,
                'state': 'active',
                'title': 'PeerBie RollUp Tasarımı @KAAN IKIZLER @Semih Secer',
                'hashtags': [{'uid': 'bf6f64a8-360d-4f9b-a4b1-55d4eb02eb75',
                              'name': '',
                              'network': 'f1f72d60-33d7-448d-b3a0-8df514895727'}],
                'price': {'sellPrice': 0, 'fixed': True},
                'channel': {'uid': '73473149-f61d-4cc6-bfcb-cd5ab158dbbb',
                            'name': 'UI/UX Team',
                            'admins': ['905462665746', 'iscosoftware@hotmail.com', '905051494683'],
                            'access': 0},
                'privacy': 'UI/UX Team',
                'attachment_details': {
                    'gallery': [{
                        'image': {'uid': '2272e3cbcb8b670c25fabbe4f3d9418e22e3683f_DSkuCEF',
                                  'url': 'https://media.peerbie.com/uploads/2/2/2272e3cbcb8b670c25fabbe4f3d9418e22e3683f_DSkuCEF',
                                  'owner': '905051494683',
                                  'type': 'image/png',
                                  'thumbnails': {
                                      '112': 'https://media.peerbie.com/uploads/2/2/2272e3cbcb8b670c25fabbe4f3d9418e22e3683f_DSkuCEF.112x112_q85_crop.png',
                                      '120': 'https://media.peerbie.com/uploads/2/2/2272e3cbcb8b670c25fabbe4f3d9418e22e3683f_DSkuCEF.120x120_q85_crop.png'},
                                  'sizes': {'width': 3000, 'height': 2000},
                                  'name': 'Peerbie Mockup.png',
                                  'created': '2022-09-11 12:58:19.396513'}},
                    ]},
                'content_privacy': None,
                'type': 'status',
                'post_type': 'post',
                'todolist': {'open_todos': 0, 'total_count': 0, 'closed_todos': 0},
                'location_name': None,
                'last_comments': {'uid': '59b84da4-9aa8-4d06-976f-e4178c4959de',
                    'text': 'testaaaaaaa',
                    'parent': None,
                    'mentioned_users': None,
                    'content_type': 'post',
                    'content_uid': '75f38c61-5d68-43e5-910b-63de9edeebfe',
                    'created': '2022-09-12 10:52:53+0000',
                    'hashtags': [{'uid': 'bf6f64a8-360d-4f9b-a4b1-55d4eb02eb75', 'name': ''}],
                    'attachment_details': {},
                    'like_count': 0,
                    'user': {'username': '905467226337',
                        'first_name': 'Eyüp',
                        'last_name': 'Erdoğan',
                        'images': [{'sizes': {'width': 1000, 'height': 1000},
                        'thumbnails': {
                            '112': 'https://media.peerbie.com/uploads/7/4/74726401e3bed51cf8ab9e121022ab62fec9e2f8.112x112_q85_crop.jpg',
                            '120': 'https://media.peerbie.com/uploads/7/4/74726401e3bed51cf8ab9e121022ab62fec9e2f8.120x120_q85_crop.jpg'},
                        'uid': '74726401e3bed51cf8ab9e121022ab62fec9e2f8',
                        'url': 'https://media.peerbie.com/uploads/7/4/74726401e3bed51cf8ab9e121022ab62fec9e2f8'}],
                        'userId': 5570,
                        'name': 'Eyüp Erdoğan',
                        'email': 'epsilonelittr@gmail.com',
                        'formatted_role': 'Employee-Research and Development-this month-testa',
                        'primary_role': 'testa',
                        'member_id': '5b128503-9ed3-4ed7-83a9-4a7d7900f6da'},
                    'view_count': 4,
                    'my_relations': {'like': None, 'flag': None},
                    'reply_count': 0,
                    'unread_count': 0
                },
             'comment_count': 3,
             'active_members': 0,
             'total_members': 0,
             'total_vote_count': None,
             'choices': [],
             'rsvp_count': 0,
             'rsvp_maybe_count': 0,
             'rsvp_no_count': 0,
             'rsvp_yes_count': 0,
             'welcome_count': None,
             'votes_formatted': None,
             'likes_count': {'user': 'KAAN IKIZLER', 'count': 2},
             'view_count': 4}
        return  Response([data], status=status.HTTP_201_CREATED)