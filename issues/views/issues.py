import logging

# import ast
# import operator
import math
import coreapi
import coreschema
import pytz
from rest_framework.schemas import ManualSchema

from datetime import datetime, timedelta, date
from django.utils import timezone
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from dateutil.rrule import DAILY, rrule, MO, TU, WE, TH, FR
import dateutil.parser as dparser

from django.utils.translation import ugettext as _
from django.db.models import Q

from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point

from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from ..models import Issue, Attachment, Product, Customer, ToDo
from ..forms import IssueForm
from ..serializers import IssueSerializer, ToDoSerializer

# from users.models import ContactInformation, Tag
from notifications.models import InAppNotificationType
from networks.models import Network, Member, Channel, ChannelMember
from network_settings.models import Location as NetworkLocation
from folders.models import Folder
from generic.models import Reminder

# from users.models import Profile
# from users.tasks import update_last_seen
from hashtags.models import HashTag

# from questions.models import Choice
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import validate_assign_reward, remove_reward
from users.models import Profile

loger = logging.getLogger("commands")


class ContentError(Exception):
    pass


class IssueViewBase(BaseView):

    serializer_class = IssueSerializer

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
            "name": "closed_date",
            "required": False,
            "description": "Closed Date",
            "schema": coreschema.String(),
        },
        {
            "name": "products",
            "required": True,
            "description": "Products",
            "schema": coreschema.String(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "status",
            "required": True,
            "description": "Status",
            "schema": coreschema.String(),
        },
    ]
    for f in IssueForm().fields:
        fields.append(
            {
                "name": f,
                "required": IssueForm().fields[f].required,
                "description": IssueForm().fields[f].help_text,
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

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest("Invalid near parameter")


class IssueListView(IssueViewBase):
    """
    Lists all the issues.

    type -- Filter issues by type slug.
    query -- Filter issues matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/issues/

    form: issues.forms.IssueForm

    """

    def get(self, request):

        queryset = Issue.objects.all()
        if self.network:
            queryset = queryset.filter(network=self.network)

        queryset = self.filter_results(queryset)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):
        """Apply filter to the queryset"""

        sort_order = []
        params = self.request.GET
        filter_name = params.get("type", None)
        if filter_name:
            queryset = queryset.filter(type=Issue.Types.from_slug(filter_name))

        # Fulltext filter
        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        sort_order.append("-created")
        queryset = queryset.order_by(*sort_order)

        channel = params.get("channel", None)
        if channel:
            queryset = queryset.filter(channel_id=channel)
        queryset = queryset.distinct()
        return queryset

    def post(self, request):

        if self.user.is_authenticated:
            data = self.data.copy()
            images = []
            if not request.META.get("HTTP_USER_AGENT", "") == "Zapier":
                images = data.getlist("images", [])
                if len(images) == 1 and "|" in images[0]:
                    images = images[0].split("|")
                    data.pop("images")
                    data.setlist("images", images)
            title = data.get("title")
            custom_privacy = data.get("custom_privacy", None)
            if (
                data.get("network")
                and not Network.objects.filter(uid=data.get("network")).first()
            ):
                raise ErrorBadRequest("Invalid Network")

            if data.get("network"):
                network = Network.objects.filter(uid=data.get("network")).first()
                self.network = network
            customer = data.get("customer", None)
            if customer:
                if not Customer.objects.filter(uid=customer).exists():
                    raise ErrorBadRequest("Invalid customer uid sent")
                else:
                    customer = Customer.objects.filter(uid=customer).first()
            try:
                products = self.data.getlist("products")
            except:
                products = self.data["products"]
            if isinstance(products, str):
                products = products.split(",")
            if len(products) == 1:
                products = products[0].split(",")

            # remove duplication without altering order
            products = [
                x.strip() for i, x in enumerate(products) if x not in products[i + 1 :]
            ]
            # If there's nothing to do, ignore
            valid_products = []
            for item in products:
                item = item.strip()
                if not Product.active_objects.filter(
                    network=network, slug=item
                ).exists():
                    raise ErrorBadRequest("Invalid product %s in products" % item)
                else:
                    valid_products.append(
                        Product.active_objects.filter(
                            network=network, slug=item
                        ).first()
                    )

            if not valid_products:
                raise ErrorBadRequest("Invalid products")
            form = IssueForm(data)
            attachment_type = data.get("attachment_type", None)

            if (
                "location" in data
                and not NetworkLocation.objects.filter(
                    uid=data.get("location")
                ).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid location") % data.get("location")
                )
            if (
                "member" in data
                and not Member.objects.filter(uid=data.get("member")).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid member uid") % data.get("member")
                )
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.URL.value and not data.get("url"):
                    raise ErrorBadRequest("url should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.LOCATION.value and not data.get(
                    "location"
                ):
                    raise ErrorBadRequest("location should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                    raise ErrorBadRequest("member should be specified")
            if form.is_valid():
                issue = form.save()
                issue.user = self.user
                issue.open_date = timezone.now()
                issue.number_of_opens = 1
                issue.network = network

                if not data.get("status", None):
                    issue.status = Issue.Status.OPEN.value
                if customer:
                    issue.customer = customer
                issue.save()
                image_saved = False
                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(issue)

                if attachment_type:
                    if (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(issue)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(issue)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(issue)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(issue)
                    else:
                        form.save_attachment(issue, attachment_type)

                if custom_privacy:
                    issue.custom_privacy = custom_privacy

                if self.data.get("content_privacy", None):
                    issue.content_privacy = self.data.get("content_privacy")
                if "hashtags" in data:
                    for hashtag in data["hashtags"].split(","):
                        if hashtag.strip():
                            hashtag = HashTag.objects.get_or_create(
                                name=hashtag.strip(), network=issue.network
                            )[0]
                            if hashtag not in issue.tags.all():
                                issue.tags.add(hashtag)

                if "mentioned_users" in data:
                    for mentioned_user in data.get("mentioned_users").split(","):
                        mentioned_user = mentioned_user.strip()
                        if (
                            mentioned_user
                            and User.objects.filter(
                                profile__uid=mentioned_user
                            ).exists()
                        ):
                            user = User.objects.get(profile__uid=mentioned_user)
                            if user not in issue.mentioned_users.all():
                                issue.mentioned_users.add(user)
                issue.save()
                multiple_issues = [issue]

                first_product = valid_products.pop()
                issue.product = first_product
                issue.title = "[%s] - %s" % (issue.product.slug, title)
                issue.share_url = generate_branch_io_share_url(issue)
                issue.save()
                assign_folder = (
                    True
                    if not data.get("channel", None) or not data.get("channel", None)
                    else False
                )
                folder = Folder.fetch_and_assign_issue(
                    issue, assign_folder=assign_folder
                )
                folder.delete_from_cache()
                for product in valid_products:
                    new_issue = issue
                    new_issue.pk = None
                    # new_issue.save()
                    new_issue.product = product
                    new_issue.title = "[%s] - %s" % (new_issue.product.slug, title)
                    new_issue.save()
                    new_issue.share_url = generate_branch_io_share_url(issue)
                    new_issue.save()
                    attachment_type = data.get("attachment_type", None)
                    if data.get("images", None):
                        image_saved = True
                        form.save_m2m(new_issue)

                    if attachment_type:
                        if (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.PHOTO.value
                        ):
                            if not image_saved:
                                form.save_m2m(new_issue)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.URL.value
                        ):
                            form.save_url(new_issue)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.LOCATION.value
                        ):
                            form.save_location(new_issue)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.MEMBER.value
                        ):
                            form.save_member(new_issue)
                        else:
                            form.save_attachment(issue, attachment_type)
                    new_folder = Folder.fetch_and_assign_issue(
                        new_issue, assign_folder=assign_folder
                    )
                    new_folder.delete_from_cache()
                    multiple_issues.append(new_issue)

                issue.save()
                member_id = self.member.uid if self.member else None
                validate_assign_reward(
                    instance_id=str(issue.uid),
                    instance_type="Issue",
                    slug="add-issue",
                    member_id=str(member_id),
                    user_id=self.user.id,
                    network_id=str(issue.network_id),
                )
                inappnotification_type = InAppNotificationType.objects.get(slug="issue")
                for p in multiple_issues:
                    if folder.visible:
                        p.create_inappnotifications(self.user, inappnotification_type)
                serializer = IssueSerializer(instance=issue).data
                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(
                    user_id__in=issue.visible_users, network=issue.network
                ).exists():
                    ZapierSubscription.fetch_push_to_zapier(issue, serializer)
                return Response(serializer, status=status.HTTP_200_OK)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class IssueDetailView(IssueViewBase):
    """
    Provides the detail of issue.

    url: alpha/issues/<issue_uid>/

    form: issues.forms.IssueChangeForm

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
            "name": "closed_date",
            "required": False,
            "description": "Closed Date",
            "schema": coreschema.String(),
        },
        {
            "name": "product",
            "required": True,
            "description": "Product",
            "schema": coreschema.String(),
        },
        {
            "name": "status",
            "required": True,
            "description": "Status",
            "schema": coreschema.String(),
        },
        {
            "name": "customer",
            "required": True,
            "description": "Customer",
            "schema": coreschema.String(),
        },
    ]
    for f in IssueForm().fields:
        fields.append(
            {
                "name": f,
                "required": IssueForm().fields[f].required,
                "description": IssueForm().fields[f].help_text,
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

    serializer_class = IssueSerializer

    def get(self, request, issue_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Issue.objects.filter(
                uid=issue_uid, visible_users__contains=[self.user.id]
            ).annotate_for_user(self.user)
            issue = queryset.first()
            # if issue.user != self.user and issue.network and Member.objects.filter(
            #         network=issue.network, user=self.user).exists():
            #     member = Member.objects.filter(network=issue.network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            # issue = queryset.first()
            if not issue:
                raise ErrorPermissions()
            serializer = IssueSerializer(instance=issue)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, issue_uid):
        issue = get_object_or_404(Issue, pk=issue_uid)
        old_status = issue.status
        data = self.data
        # self.check_resource_ownership(issue)
        if "products" in data:
            data.pop("products")

        project = data.get("project")

        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        images = data.getlist("images", [])
        channel = data.get("channel", None)
        data["channel"] = channel
        if len(images) == 1 and "|" in images[0]:
            images = images[0].split("|")
            data.pop("images")
            data.setlist("images", images)
        customer = data.get("customer", None)
        if customer:
            if not Customer.objects.filter(uid=customer).exists():
                raise ErrorBadRequest("Invalid customer uid sent")
            else:
                customer = Customer.objects.filter(uid=customer).first()
        attachment_type = self.data.get("attachment_type", None)
        if (
            "location" in data
            and not NetworkLocation.objects.filter(uid=data.get("location")).exists()
        ):
            raise ErrorBadRequest(
                _("'%s' is not a valid location") % data.get("location")
            )
        if (
            "member" in data
            and not Member.objects.filter(uid=data.get("member")).exists()
        ):
            raise ErrorBadRequest(
                _("'%s' is not a valid member uid") % data.get("member")
            )
        if attachment_type:
            if Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.URL.value and not data.get("url"):
                raise ErrorBadRequest("url should be specified")
            elif Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.LOCATION.value and not data.get("location"):
                raise ErrorBadRequest("location should be specified")
            elif Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                raise ErrorBadRequest("member should be specified")

        form = IssueForm(data, instance=issue)
        if form.is_valid():
            issue = form.save()
            # tag = data.get('tag', None)
            issue.content_privacy = content_privacy
            issue.custom_privacy = custom_privacy
            if not channel:
                issue.channel = None
            if customer:
                issue.customer = customer
            issue.save()

            issue.tags.remove()
            if "hashtags" in data:
                for hashtag in data["hashtags"].split(","):
                    if hashtag.strip():
                        hashtag = HashTag.objects.get_or_create(
                            name=hashtag.strip(), network=issue.network
                        )[0]
                        if hashtag not in issue.tags.all():
                            issue.tags.add(hashtag)
            if "mentioned_users" in data:
                for mentioned_user in data.get("mentioned_users").split(","):
                    mentioned_user = mentioned_user.strip()
                    if (
                        mentioned_user
                        and User.objects.filter(profile__uid=mentioned_user).exists()
                    ):
                        user = User.objects.get(profile__uid=mentioned_user)
                        if user not in issue.mentioned_users.all():
                            issue.mentioned_users.add(user)
            if not project:
                issue.project = None

            issue.save()
            if old_status != issue.status:
                if issue.status == Issue.Status.POOL.value:
                    issue.pool_date = timezone.now()
                if issue.status == Issue.Status.RELEASED.value:
                    issue.released_date = timezone.now()
                if issue.status == Issue.Status.IN_PROGRESS.value:
                    issue.assignee = self.user
                    issue.in_progress_date = timezone.now()
                if issue.status == Issue.Status.OPEN.value:
                    issue.open_date = timezone.now()
                    remove_reward.delay(issue.uid, "issue")
                    issue.number_of_opens += 1

                if issue.status == Issue.Status.CLOSED.value:
                    issue.closed_date = timezone.now()
                    diff = issue.closed_date - issue.open_date
                    issue.elapsed_time += diff.days

                if issue.status == Issue.Status.FIXED.value:
                    issue.fix_date = timezone.now()
                    diff = relativedelta(issue.fix_date, issue.in_progress_date)
                    hours, minutes = diff.hours, diff.minutes
                    working_days = len(
                        list(
                            rrule(
                                DAILY,
                                dtstart=issue.in_progress_date,
                                until=issue.fix_date,
                                byweekday=(MO, TU, WE, TH, FR),
                            )
                        )
                    )
                    if working_days:
                        working_days -= 1
                    total_hours = working_days * 8
                    if hours > 8:
                        total_hours += 8
                    else:
                        total_hours += hours
                    minutes = "0%s" % minutes if minutes <= 9 else minutes
                    development_time = Decimal(issue.development_time) + Decimal(
                        "%s.%s" % (total_hours, minutes)
                    )
                    frac, whole = math.modf(development_time)
                    if frac > 0.60:
                        issue.development_time = round(whole + 1 + frac - 0.60, 2)
                    else:
                        issue.development_time = development_time
            issue.save()
            image_saved = False
            if self.data.get("images", None):
                image_saved = True
                form.save_m2m(issue)

            attachment_type = self.data.get("attachment_type", None)
            if attachment_type:
                if (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.PHOTO.value
                ):
                    if not image_saved:
                        form.save_m2m(issue)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.URL.value
                ):
                    form.save_url(issue)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.LOCATION.value
                ):
                    form.save_location(issue)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.MEMBER.value
                ):
                    form.save_member(issue)
                else:
                    form.save_attachment(issue, attachment_type)
            if not image_saved and not attachment_type:
                Attachment.objects.filter(issue=issue).delete()

            assign_folder = (
                True
                if not self.data.get("channel", None)
                or not self.data.get("channel", None)
                else False
            )
            folder = Folder.fetch_and_assign_issue(issue, assign_folder=assign_folder)
            folder.open_count = folder.issues.filter(
                status=Issue.Status.OPEN.value
            ).count()
            folder.save()
            folder.delete_from_cache()
            inappnotification_type = InAppNotificationType.objects.get(slug="issue")

            issue.create_inappnotifications(self.user, inappnotification_type)

            issue.delete_from_cache()
            serializer = IssueSerializer(instance=issue)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, issue):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if issue.network:
            member = Member.objects.filter(
                user=self.user, network=issue.network
            ).first()

        if issue.channel and self.user == issue.channel.moderator:
            return True

        if (
            self.user == issue.user
            or (issue.network and self.user == issue.network.admin)
            or (member and member.type == Member.Types.Admin.value)
        ):
            return
        raise ErrorPermissions()

    def delete(self, request, issue_uid):
        issue = get_object_or_404(Issue, pk=issue_uid)

        self.check_access(issue)

        issue.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class IssueForUserListView(BaseView):
    """
    Lists all the todolists associated with the user.

    url: alpha/users/<username>/issues/

    form: folders.forms.FolderForm

    """

    schema = None

    serializer_class = IssueSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        queryset = Issue.objects.filter(type=Issue.Types.ISSUE.value).filter(
            Q(user=user) | Q(assignee=user)
        )
        params = self.request.GET

        channel_uid = params.get("channel", None)
        network = params.get("network", None)
        if network:
            network = get_object_or_404(Network, uid=network)
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest("network should be included")
        if network:
            queryset = queryset.filter(network=network)
            if channel_uid:
                channel = get_object_or_404(Channel, uid=channel_uid)
                if not channel.access == Channel.AccessTypes.Open.value:
                    if not ChannelMember.objects.filter(
                        channel=channel,
                        member__user=self.user,
                        state=ChannelMember.States.Active.value,
                    ).exists():
                        raise ErrorPermissions()
                queryset = queryset.filter(channel=channel)
        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.order_by("folder__name")

        return self.paginate(queryset)

    def filter_results(self, queryset):

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        params = self.request.GET
        filter_name = params.get("type", None)
        if filter_name:
            queryset = queryset.filter(type=Issue.Types.from_slug(filter_name))
        # Fulltext filter
        query = params.get("query", "")
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(tags__name__icontains=query)
            )

        if "today" in params:
            queryset = queryset.filter(
                status=Issue.Status.CLOSED.value,
                closed_date__date=user_today,
            )
        if "past" in params:
            queryset = queryset.filter(
                closed_date__date__lt=user_today,
                status=Issue.Status.OPEN.value,
            )
        if "open" in params:
            queryset = queryset.filter(status=Issue.Status.OPEN.value)
        if "closed" in params:
            closed = params.get("closed")
            if closed == "Today":
                queryset = queryset.filter(closed_date__date=user_today)
            elif closed == "Yesterday":
                filter_date = user_today - timedelta(days=1)
                queryset = queryset.filter(closed_date__date=filter_date)
            elif closed == "Last Week":
                today = user_today
                weekday = today.weekday()
                start_delta = timedelta(days=weekday, weeks=1)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                queryset = queryset.filter(
                    closed_date__date__range=[start_of_week, end_of_week]
                )
            elif closed == "Last Month":
                today = user_today
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                queryset = queryset.filter(
                    closed_date__date__range=[start_of_month, end_of_month]
                )
            elif closed == "All Time":
                queryset = queryset.filter(status=Issue.Status.CLOSED.value)

        if "priority" in params:
            priority = params.get("priority")
            queryset = queryset.filter(priority=Issue.PriorityType.from_slug(priority))
        if "status" in params:
            status = params.get("status")
            queryset = queryset.filter(status=Issue.Status.from_slug(status))
        if "date" in params:
            created_date = dparser.parse(params.get("date"), fuzzy=True)
            queryset = queryset.filter(
                Q(
                    created__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.DAILY.value,
                )
                | Q(
                    one_off__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                )
            ).order_by("created")

        if "reminder" in params:
            uids = Reminder.objects.filter(
                user=self.user,
                content_uid__in=queryset.values_list("uid", flat=True),
                content_type=ContentType.objects.get_for_model(Issue),
            ).values_list("content_uid", flat=True)
            queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)
        if "closedDate" in params:
            closed_date = dparser.parse(params.get("closedDate"), fuzzy=True)
            queryset = queryset.filter(closed_date__date=closed_date.date())
        if "completed" in params:
            queryset = queryset.filter(closed_date__isnull=False)
        if "project" in params:
            queryset = queryset.filter(project__slug=params.get("project"))
        if "product" in params:
            queryset = queryset.filter(product__slug=params.get("product"))

        queryset = queryset.distinct().order_by("-closed_date")
        return queryset


class IssueSubTasksView(BaseView):

    serializer_class = ToDoSerializer
    schema = None

    def get(self, request, issue_uid):
        issue = get_object_or_404(Issue, pk=issue_uid)

        network = issue.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = ToDo.sub_tasks.filter(
            visible_users__contains=[self.user.id],
            content_type=ContentType.objects.get_for_model(issue),
            content_uid=issue_uid,
        )
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)


class ZapIssuesListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = IssueSerializer
    schema = None

    def get(self, request, network_uid):
        data = {
            "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
            "description": "Customer description goes here",
            "title": "test customer",
            "created": "2021-06-01 06:53:16+0000",
            "status": "fixed",
            "assigned_user": {
                "username": "username",
                "first_name": "John",
                "last_name": "Davis",
                "userId": 123,
                "name": "John Davis",
            },
            "author": {
                "username": "username",
                "first_name": "John",
                "last_name": "Davis",
                "userId": 123,
                "name": "John Davis",
            },
            "channel": {
                "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                "name": "UI/UX Team",
            },
            "priority": "p1",
            "closed_date": "2021-06-01 06:53:16+0000",
            "open_date": "2021-06-01 06:53:16+0000",
            "number_of_opens": 0,
            "estimate": 0.0,
            "elapsed_time": 0.0,
            "version_number": 0.0,
        }
        return Response([data], status=status.HTTP_201_CREATED)