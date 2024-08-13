from __future__ import unicode_literals
import ast

# import pytz
import json
import logging
import uuid
import calendar
from datetime import datetime, timedelta, date
from dateutil.relativedelta import relativedelta
from django.dispatch import receiver
from django.db import models
from django.contrib.auth.models import User
from django.db.models.query import QuerySet
from django.db.models import Q, Sum
from django.core.cache import cache
from django.contrib.contenttypes.fields import GenericForeignKey
from django.db.models.signals import post_save, post_delete, pre_save, pre_delete
from django.contrib.contenttypes.models import ContentType
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.search import SearchVector, SearchQuery

# from django.template.defaultfilters import default
# from django_model_changes import ChangesMixin

from utils.cache.utils import cached
from utils.cache.mixins import CacheableMixin
from utils.datastructures import CustomEnum, SortedDict
from utils.datastructures import formatted_privacy_settings
from geo.models import Timezone
from networks.models import Channel, Network
from uploads.models import Upload
from notifications.models import InAppNotifications
from hashtags.models import HashTag

from users.models import get_user_full_name

logger = logging.getLogger(__name__)


class ConfigurationError(Exception):
    pass


class IssueQuerySet(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        issue_ct = ContentType.objects.get_for_model(Issue)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_like",
                        "select uid from generic_like where \
                            generic_like.content_uid=issues_issue.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1",
                    ),
                    (
                        "rel_flagged",
                        "select uid from generic_flag where \
                            generic_flag.content_uid=issues_issue.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1",
                    ),
                    (
                        "rel_muted",
                        "select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=issues_issue.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1",
                    ),
                    (
                        "rel_reminder",
                        "select uid from generic_reminder where \
                            generic_reminder.content_uid=issues_issue.uid \
                            and generic_reminder.content_type_id=%s \
                            and generic_reminder.user_id=%s limit 1",
                    ),
                    (
                        "user_items",
                        """select array_to_string(array_agg(distinct "uid"),', ') as uids from issues_issue where \
                            issues_issue.user_id=%s \
                            or issues_issue.assignee_id=%s""",
                    ),
                ]
            ),
            select_params=(
                issue_ct.pk,
                user.pk,
                issue_ct.pk,
                user.pk,
                issue_ct.pk,
                user.pk,
                issue_ct.pk,
                user.pk,
                user.pk,
                user.pk,
            ),
        )

    def for_custom_users(self, user_ids):
        """
        Filters the queryset to only return those deals that belong to a merchant.
        """
        uids = []
        for user_id in user_ids:
            if self.filter(custom_privacy__icontains=user_id).exists():
                uids.extend(
                    self.filter(custom_privacy__icontains=user_id).values_list(
                        "uid", flat=True
                    )
                )
        uids = set(uids)
        return self.filter(uid__in=uids)

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector("title", "description")).filter(
            Q(search=SearchQuery(string))
            | Q(title__icontains=string)
            | Q(description__icontains=string)
            | Q(user__username__icontains=string)
            | Q(user__first_name__icontains=string)
            | Q(user__last_name__icontains=string)
        )


class Issue(models.Model, CacheableMixin):
    class Types(CustomEnum):
        ISSUE = 0
        ENHANCEMENT = 1
        FEATURE = 2

    class Status(CustomEnum):
        OPEN = 0
        IN_PROGRESS = 1
        FIXED = 2
        CLOSED = 3
        POOL = 4
        RELEASED = 5

    class PriorityType(CustomEnum):
        P1 = 0
        P2 = 1
        P3 = 2
        NONE = 4

    class RepeatCycles(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        ONE_OFF = 4

    class RepeatFreequency(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        YEARLY = 4

    class CustomerTypes(CustomEnum):
        NONE = 0
        BUSINESS = 1
        INDIVIDUAL = 2
        NON_PROFIT = 3
        EDUCATION = 4
        RETAIL = 5
        HEALTH = 6
        GOVERNMENT = 7
        MUNICIPALITY = 8

    class SalesChannels(CustomEnum):
        NONE = 0
        ADS = 1
        SEARCH = 2
        SOCIAL_MEDIA = 3
        REFERENCE = 4
        PARTNER = 5

    class DealTypes(CustomEnum):
        NONE = 0
        POST_SALES = 1
        SALES = 2
        SERVICES = 3

    objects = models.Manager.from_queryset(IssueQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="user_issue", on_delete=models.CASCADE)
    assignee = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="user_assigned_issue",
        on_delete=models.SET_NULL,
    )
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    attachments = models.ManyToManyField("Attachment", related_name="attachments")
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    network = models.ForeignKey(
        Network,
        related_name="network_issue",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    # role_details = models.JSONField()
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    tags = models.ManyToManyField(HashTag, blank=True)
    mentioned_users = models.ManyToManyField(
        User, related_name="mentioned_issue_users", blank=True
    )
    type = models.IntegerField(
        default=Types.ISSUE.value, choices=Types.as_user_friendly()
    )

    # For issue
    product = models.ForeignKey(
        "Product", on_delete=models.CASCADE, null=True, blank=True
    )
    project = models.ForeignKey(
        "Project", on_delete=models.CASCADE, null=True, blank=True
    )

    status = models.IntegerField(choices=Status.as_user_friendly())
    priority = models.IntegerField(choices=PriorityType.as_user_friendly())
    estimate = models.FloatField(default=0, blank=True, null=True)
    elapsed_time = models.FloatField(default=0, blank=True, null=True)
    development_time = models.FloatField(default=0, blank=True, null=True)
    number_of_opens = models.IntegerField(default=0, blank=True, null=True)
    open_date = models.DateTimeField(blank=True, null=True)
    in_progress_date = models.DateTimeField(blank=True, null=True)
    fix_date = models.DateTimeField(blank=True, null=True)
    closed_date = models.DateTimeField(blank=True, null=True)
    pool_date = models.DateTimeField(blank=True, null=True)
    released_date = models.DateTimeField(blank=True, null=True)
    version_number = models.FloatField(default=0)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    one_off = models.DateTimeField(null=True, blank=True)
    repeat_cycle = models.IntegerField(
        choices=RepeatCycles.as_user_friendly(), blank=True, null=True
    )

    linked_issue = models.ForeignKey(
        "Issue", null=True, blank=True, on_delete=models.CASCADE
    )
    linked_post = models.ForeignKey(
        "posts.Post", null=True, blank=True, on_delete=models.CASCADE
    )
    due_time = models.CharField(max_length=10, null=True, blank=True)
    folder = models.ForeignKey(
        "folders.Folder", null=True, blank=True, on_delete=models.CASCADE
    )
    estimated_time = models.DateTimeField(null=True, blank=True)
    repeat_freequency = models.IntegerField(
        choices=RepeatFreequency.as_user_friendly(), blank=True, null=True
    )
    repeat_time = models.DateTimeField(null=True, blank=True)
    parent = models.ForeignKey(
        "Issue",
        null=True,
        blank=True,
        related_name="parent_issue",
        on_delete=models.CASCADE,
    )
    already_repeated = models.BooleanField(default=True)

    # For Customers
    deal_size = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, null=True, blank=True
    )
    currency = models.ForeignKey(
        "payments.Currency", on_delete=models.CASCADE, null=True, blank=True
    )
    sales_channel = models.IntegerField(
        default=SalesChannels.NONE.value, choices=SalesChannels.as_user_friendly()
    )
    deal_type = models.IntegerField(
        default=DealTypes.NONE.value, choices=DealTypes.as_user_friendly()
    )
    customer_type = models.IntegerField(
        default=CustomerTypes.NONE.value, choices=CustomerTypes.as_user_friendly()
    )

    address = models.ForeignKey(
        "geo.Address", null=True, blank=True, on_delete=models.CASCADE
    )
    customer = models.ForeignKey(
        "Customer", null=True, blank=True, on_delete=models.CASCADE
    )
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

    order = models.SmallIntegerField(null=True, blank=True)

    def __str__(self):
        return self.title or self.description or "--"

    class Meta:
        indexes = [models.Index(fields=["network"])]

    @property
    def my_relations(self):
        return {
            "rsvp": getattr(self, "rel_rsvp", None),
            "like": getattr(self, "rel_like", None),
            "flagged": getattr(self, "rel_flagged", None),
            "muted": getattr(self, "rel_muted", None),
            "reminder": getattr(self, "rel_reminder", None),
        }

    # @models.permalink
    # def get_api_uri(self):
    #     return ('issue-detail', (), {'issue_uid': self.uid})

    @property
    def get_description(self):
        return self.description if self.description != self.title else None

    @property
    def status_label(self):
        return self.Status.to_slug(self.status)

    @property
    def priority_label(self):
        return self.PriorityType.to_slug(self.priority)

    @property
    def type_label(self):
        return self.Types.to_slug(self.type)

    @property
    # @cached
    def assigned_user(self):
        from users.serializers import UserSerializer

        return (
            UserSerializer(self.assignee, property="simplified").data
            if self.assignee
            else None
        )

    @property
    # @cached
    def author(self):
        from users.serializers import UserSerializer

        return UserSerializer(self.user, property="simplified").data

    @property
    @cached
    def address_serialized_data(self):
        return self.address.serialized_data if self.address else {}

    @property
    def get_channel(self):
        return self.channel.simplified if self.channel_id else None

    @property
    def attachment_type(self):
        if self.attachments.exists():
            return Attachment.AttachmentTypes.to_slug(
                self.attachments.values("type").first()["type"]
            )
        return None

    @property
    def member_id(self):
        return (
            self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).values("member__uid")["member__uid"]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    def next_weekday(self, d, weekday):
        days_ahead = weekday - d.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        return d + timedelta(days_ahead)

    @property
    def set_one_off(self):
        if self.network and self.network.reminder_settings:
            settings = self.network.reminder_settings
            if type(settings) == str:
                settings = ast.literal_eval(settings)
            if self.network.timezone:
                tz_info = Timezone.objects.filter(name=self.network.timezone).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            elif (
                "time_zone" in settings
                and Timezone.objects.filter(name=settings["time_zone"]).first()
            ):
                tz_info = Timezone.objects.filter(name=settings["time_zone"]).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            else:
                one_off = datetime.now()
            hour = minute = 0
            if "work_day_starts" in settings:
                starts = settings["work_day_starts"]
                if len(starts.split(":")) == 2:
                    hour, minute = starts.split(":")
                else:
                    hour = starts.split(":")[0]
            if self.repeat_freequency == self.RepeatFreequency.DAILY.value:
                one_off = one_off.replace(
                    hour=int(hour), minute=int(minute), second=0
                ) + timedelta(days=1)
            elif self.repeat_freequency == self.RepeatFreequency.WEEKLY.value:
                start_week = settings.get("week_start", "Monday")
                week_day = list(calendar.day_name).index(start_week.capitalize())
                one_off = self.next_weekday(one_off, week_day).replace(
                    hour=int(hour), minute=0, second=0
                )
                if self.one_off:
                    one_off = self.one_off + timedelta(days=6)
            elif self.repeat_freequency == self.RepeatFreequency.MONTHLY.value:
                month_start = settings.get("month_start", "1")
                one_off = one_off.replace(
                    day=int(month_start), hour=int(hour), minute=0, second=0
                ) + relativedelta(months=1)
                if self.one_off:
                    one_off = self.one_off.replace(month=self.one_off.month + 1)
            elif self.repeat_freequency == self.RepeatFreequency.YEARLY.value:
                one_off = one_off.replace(
                    day=int(1), hour=int(hour), minute=0, second=0
                ) + relativedelta(years=1, month=1)
                if self.one_off:
                    one_off = self.one_off.replace(year=self.one_off.year + 1)
            self.repeat_time = one_off
            self.already_repeated = False
        return self

    @property
    @cached
    def get_customer(self):
        if self.customer:
            return {"uid": self.customer_id, "title": self.customer.title}
        return {}

    @property
    @cached
    def related_content(self):
        from posts.models import Post
        from posts.serializers import ChoiceSerializer

        result = {}
        if self.linked_issue:
            result["attachment_details"] = self.linked_issue.attachment_details
            result["title"] = self.linked_issue.title
            result["type"] = Issue.Types.to_slug(self.linked_issue.type)
            result["content_uid"] = self.linked_issue.uid
            result["content_type"] = "issue"
        elif self.linked_post:
            result["attachment_details"] = self.linked_post.attachment_details
            result["title"] = self.linked_post.title
            result["type"] = Post.Types.to_slug(self.linked_post.type)
            result["content_uid"] = self.linked_post.uid
            result["content_type"] = "post"
            if self.linked_post.type == Post.Types.QUESTION.value:
                result["choices"] = ChoiceSerializer(
                    self.linked_post.choices.all(), many=True
                ).data
        elif self.customer:
            result["attachment_details"] = self.customer.attachment_details
            result["title"] = self.customer.title
            result["type"] = result["content_type"] = "customer"
            result["content_uid"] = self.customer.uid
        return result

    @property
    @cached(timeout=1000)
    def get_folder(self):
        from folders.models import Folder

        if self.folder_id:
            return (
                Folder.objects.filter(uid=self.folder_id)
                .select_related("channel")
                .only(
                    "uid",
                    "name",
                    "content_privacy",
                    "custom_privacy",
                    "channel__uid",
                    "channel__name",
                    "channel__access",
                )
                .first()
            )
        return None

    @property
    @cached(timeout=1000)
    def folder_details(self):
        # from folders.models import Folder
        if self.folder_id and self.get_folder:
            return self.get_folder.get_serialized_for_issue
        return {}

    @property
    @cached(timeout=1000)
    def post_uid(self):
        # from folders.models import Folder
        if self.folder_id and self.get_folder:
            return self.get_folder.post_uid
        return None

    @property
    @cached
    def repeat_cycle_slug(self):
        return Issue.RepeatCycles.to_slug(self.repeat_cycle)

    @property
    @cached
    def repeat_freequency_slug(self):
        return (
            Issue.RepeatFreequency.to_slug(self.repeat_freequency)
            if self.repeat_freequency
            else None
        )

    @property
    @cached
    def sales_channel_slug(self):
        return (
            Issue.SalesChannels.to_slug(self.sales_channel)
            if self.sales_channel
            else None
        )

    @property
    @cached
    def deal_type_slug(self):
        return Issue.DealTypes.to_slug(self.deal_type) if self.deal_type else None

    @property
    @cached
    def customer_type_slug(self):
        return (
            Issue.CustomerTypes.to_slug(self.customer_type)
            if self.customer_type
            else None
        )

    @property
    @cached
    def attachments(self):
        return Attachment.objects.filter(issue=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(
            id__in=self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).values_list("upload", flat=True)
        )

    @property
    @cached
    def photo_attachments(self):
        return (
            [
                {"image": photo.upload.serialized_data}
                for photo in self.attachments.filter(
                    type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
                ).select_related("upload")
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).exists()
            else None
        )

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data["thumbnails"]["112"]
        elif self.upload_id:
            return self.upload.serialized_data["thumbnails"]["112"]
        return None

    @property
    @cached
    def url_attachments(self):
        if self.attachments.filter(
            type=Attachment.AttachmentTypes.URL.value, url__isnull=False
        ).exists():
            return [
                {"url": i["url"], "preview": i["preview"]}
                for i in self.attachments.filter(
                    type=Attachment.AttachmentTypes.URL.value, url__isnull=False
                ).values("url", "preview")
            ]
        return None

    @property
    @cached
    def member_attachments(self):
        return (
            self.attachments.filter(type=Attachment.AttachmentTypes.MEMBER.value)
            .select_related("member")
            .first()
            .member.serialized_data
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    @cached
    def location_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.LOCATION.value)
                .select_related("location")
                .first()
                .location.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.LOCATION.value
            ).exists()
            else None
        )

    @property
    @cached
    def doc_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.DOC.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.DOC.value
            ).exists()
            else None
        )

    @property
    @cached
    def audio_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.AUDIO.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.AUDIO.value
            ).exists()
            else None
        )

    @property
    @cached
    def video_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.VIDEO.value)
                .first()
                .select_related("upload")
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.VIDEO.value
            ).exists()
            else None
        )

    @property
    @cached
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response
        if self.photo_attachments:
            response["gallery"] = self.photo_attachments
        elif self.url_attachments:
            response["url"] = self.url_attachments
        elif self.member_attachments:
            response["member"] = self.member_attachments
        elif self.location_attachments:
            response["location"] = self.location_attachments
        elif self.doc_attachments:
            response["doc"] = self.doc_attachments
        elif self.audio_attachments:
            response["audio"] = self.audio_attachments
        elif self.video_attachments:
            response["video"] = self.video_attachments
        return response

    @property
    def privacy(self):
        return formatted_privacy_settings(self)

    @property
    def hashtags(self):
        return [
            {"uid": str(tag["uid"]), "name": tag["name"]}
            for tag in self.tags.values("uid", "name")
        ]

    @property
    def likes_count(self):
        rel_like = getattr(self, "rel_like", None)
        if rel_like and self.likes.exclude(uid=rel_like).exists():
            like = self.likes.exclude(uid=rel_like).first()
            return {"user": get_user_full_name(like.user), "count": self.likes.count()}
        else:
            like = self.likes.first()
            if like:
                return {
                    "user": get_user_full_name(like.user),
                    "count": self.likes.count(),
                }
        return {"count": self.likes.count()}

    @property
    def get_product(self):
        if self.product:
            return {
                "name": self.product.name,
                "uid": self.product.uid,
                "slug": self.product.slug,
                "archived": self.product.archived,
            }
        return None

    @property
    def get_project(self):
        if self.project:
            return {
                "name": self.project.name,
                "uid": self.project.uid,
                "slug": self.project.slug,
                "archived": self.project.archived,
            }
        return None

    @property
    def last_comments(self):
        if self.comments.exists():
            comment = self.comments.select_related(
                "user"
            ).first()  # Comment.summary_for_user(self, user)
            return comment.serialized_data
        return None

    @property
    def last_likes(self):
        like = self.likes.select_related("user").first()
        if like:
            return [like.serialized_data]
        return None

    # #
    # # Generic models and counts
    # #
    @property
    def comments(self):
        from generic.models import Comment

        return Comment.for_content(self).order_by("-created")

    @property
    def likes(self):
        from generic.models import Like

        return Like.for_content(self).order_by("-created")

    # @property
    # def bookmarks(self):
    #     from generic.models import Bookmark
    #     return Bookmark.for_content(self)

    @property
    def flags(self):
        from generic.models import Flag

        return Flag.for_content(self)

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()

    def save(self, *args, **kwargs):
        if self.product:
            if not self.content_privacy:
                self.content_privacy = self.product.content_privacy
            if not self.channel:
                self.channel = self.product.channel
            if not self.custom_privacy:
                self.custom_privacy = self.product.custom_privacy
        if self.folder:
            if not self.channel:
                self.channel = self.folder.channel
            if not self.custom_privacy:
                self.custom_privacy = self.folder.custom_privacy
            if not self.content_privacy:
                self.content_privacy = self.folder.content_privacy
        self.save_visible_users()
        super(Issue, self).save(*args, **kwargs)
        self.delete_from_cache()

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(
    #         content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
    #     super(Issue, self).delete(*args, **kwargs)


class BaseManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return super(BaseManager, self).get_queryset().exclude(archived=True)


class ArchivedManager(models.Manager):
    def get_queryset(self):
        return super(ArchivedManager, self).get_queryset().exclude(archived=False)


def default_arrow_indicator_value():
    return {
        "open": 2,
        "in_progress": 2,
        "fixed": 2,
        "closed": 2,
        "pool": 2,
        "released": 2,
    }


def default_bar_indicator_value():
    return {
        "open": 2,
        "fixed": 2,
        "net": 2,
    }


class Product(models.Model, CacheableMixin):
    """
    Categories to sort the posts.
    """

    active_objects = BaseManager.from_queryset(QuerySet)()
    archived_objects = ArchivedManager.from_queryset(QuerySet)()
    objects = models.Manager.from_queryset(QuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        User,
        related_name="user_product",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=100)
    network = models.ForeignKey(
        Network,
        related_name="network_products",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )

    archived = models.BooleanField(default=False)

    bar_indicator = models.JSONField(default=default_bar_indicator_value)
    arrow_indicator = models.JSONField(default=default_arrow_indicator_value)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)


    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.save_visible_users()
        super(Product, self).save(*args, **kwargs)
        self.delete_from_cache()

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["network"])]

    @property
    def get_channel(self):
        return (
            {"uid": self.channel_id, "name": self.channel.name}
            if self.channel_id
            else None
        )

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    def update_indicators(self):
        """Update indicates based on issues"""
        from utils.helpers import get_last_monday

        last_monday = get_last_monday().date()
        last_to_last_monday = last_monday - timedelta(days=7)

        issues = Issue.objects.using("reportdb").filter(product=self)

        # compare open issue count with previous week
        current_open_count = issues.filter(status=Issue.Status.OPEN.value).count()
        prev_open_count = issues.filter(
            status=Issue.Status.OPEN.value, created__lt=last_monday
        ).count()

        # compare fixed issue count with previous week
        current_fixed_count = issues.filter(
            status=Issue.Status.FIXED.value, fix_date__gte=last_monday
        ).count()
        prev_fixed_count = issues.filter(
            status=Issue.Status.FIXED.value,
            fix_date__gte=last_to_last_monday,
            fix_date__lt=last_monday,
        ).count()

        self.bar_indicator = {
            "open": int(current_open_count >= prev_open_count),
            "fixed": int(current_fixed_count >= prev_fixed_count),
            "net": int(current_fixed_count >= current_open_count),
        }

        in_progress_current = issues.filter(
            status=Issue.Status.IN_PROGRESS.value
        ).count()
        in_progress_prev = issues.filter(
            status=Issue.Status.IN_PROGRESS.value, in_progress_date__lt=last_monday
        ).count()

        closed_current = issues.filter(status=Issue.Status.IN_PROGRESS.value).count()
        closed_prev = issues.filter(
            status=Issue.Status.IN_PROGRESS.value,
            closed_date__lt=last_monday,
            closed_date__gte=last_to_last_monday,
        ).count()

        pool_current = issues.filter(
            pool_date__gte=last_monday, status=Issue.Status.POOL.value
        ).count()
        pool_prev = issues.filter(
            status=Issue.Status.POOL.value,
            pool_date__gte=last_to_last_monday,
            pool_date__lt=last_monday,
        ).count()

        release_current = issues.filter(
            released_date__gte=last_monday, status=Issue.Status.RELEASED.value
        ).count()
        release_prev = issues.filter(
            status=Issue.Status.RELEASED.value,
            released_date__gte=last_to_last_monday,
            released_date__lt=last_monday,
        ).count()

        self.arrow_indicator = {
            "open": 2
            if current_open_count == prev_open_count
            else int(current_open_count > prev_open_count),
            "fixed": 2
            if current_fixed_count == prev_fixed_count
            else int(current_fixed_count > prev_fixed_count),
            "in_progress": 2
            if in_progress_current == in_progress_prev
            else int(in_progress_current > in_progress_prev),
            "closed": 2
            if closed_current == closed_prev
            else int(closed_current > closed_prev),
            "pool": 2 if pool_current == pool_prev else int(pool_current > pool_prev),
            "released": 2
            if release_current == release_prev
            else int(release_current > release_prev),
        }
        self.save()


class ProjectQuerySet(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        return self.extra(
            select=SortedDict(
                [
                    (
                        "user_items",
                        """select array_to_string(array_agg(distinct "uid"),', ') as uids from issues_issue where \
                            issues_issue.project_id=issues_project.uid and \
                            issues_issue.user_id=%s""",
                    ),
                ]
            ),
            select_params=(user.pk, user.pk),
        )

    def for_custom_users(self, user_ids):
        """
        Filters the queryset to only return those deals that belong to a merchant.
        """
        uids = []
        for user_id in user_ids:
            if self.filter(custom_privacy__icontains=user_id).exists():
                uids.extend(
                    self.filter(custom_privacy__icontains=user_id).values_list(
                        "uid", flat=True
                    )
                )
        uids = set(uids)
        return self.filter(uid__in=uids)


class Project(models.Model, CacheableMixin):
    """
    Projects to sort the issues.
    """

    class Status(CustomEnum):
        ON_TRACK = 0
        AT_RISK = 1
        OFF_TRACK = 2
        ON_HOLD = 3
        COMPLETE = 4

    status = models.IntegerField(
        choices=Status.as_user_friendly(), default=Status.ON_TRACK.value
    )
    active_objects = BaseManager.from_queryset(ProjectQuerySet)()
    archived_objects = ArchivedManager.from_queryset(ProjectQuerySet)()
    objects = models.Manager.from_queryset(ProjectQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        User,
        related_name="user_project",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=100)
    network = models.ForeignKey(
        Network,
        related_name="network_project",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)

    archived = models.BooleanField(default=False)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

    email_last_sent = models.DateTimeField(null=True, blank=True)
    email_notifications = models.BooleanField(default=True)
    total_count = models.IntegerField(default=0)
    section_count = models.IntegerField(default=0)
    open_count = models.IntegerField(default=0)
    total_estimate_time = models.CharField(max_length=10, default="0")
    total_elapsed_time = models.CharField(max_length=10, default="0")
    happy_counts = models.IntegerField(default=0)
    sad_counts = models.IntegerField(default=0)
    neutral_counts = models.IntegerField(default=0)
    send_update_email = models.BooleanField(default=True, null=True, blank=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["network"])]

    def save(self, *args, **kwargs):
        self.save_visible_users()
        super(Project, self).save(*args, **kwargs)
        self.delete_from_cache()

    @property
    def todos(self):
        from generic.models import Section, SectionAttachments

        sections = Section.objects.filter(project=self)
        todo_uids = SectionAttachments.objects.filter(
            section__in=sections, todo_id__isnull=False
        ).values_list("todo_id", flat=True)
        return ToDo.objects.filter(
            Q(project=self, network_id=self.network_id) | Q(uid__in=todo_uids)
        )

    @property
    def reset_counts(self):
        from generic.models import Section

        self.total_count = self.todos.count()
        self.section_count = Section.objects.filter(
            project=self, network=self.network
        ).count()
        self.open_count = self.todos.filter(status=Issue.Status.OPEN.value).count()
        if self.todos.aggregate(Sum("estimate"))["estimate__sum"]:
            self.total_estimate_time = "{:.2f}".format(
                self.todos.aggregate(Sum("estimate"))["estimate__sum"]
            )
        else:
            self.total_estimate_time = 0
        if self.todos.aggregate(Sum("elapsed_time"))["elapsed_time__sum"]:
            self.total_elapsed_time = "{:.2f}".format(
                self.todos.aggregate(Sum("elapsed_time"))["elapsed_time__sum"]
            )
        else:
            self.total_elapsed_time = 0
        self.happy_counts = self.todos.filter(
            outcome=ToDo.OutcomeTypes.HAPPY.value
        ).count()
        self.sad_counts = self.todos.filter(outcome=ToDo.OutcomeTypes.SAD.value).count()
        self.neutral_counts = self.todos.filter(
            outcome=ToDo.OutcomeTypes.NEUTRAL.value
        ).count()
        return

    @property
    def get_channel(self):
        return (
            {"uid": str(self.channel_id), "name": self.channel.name}
            if self.channel_id
            else None
        )

    @property
    def outcome_counts(self):
        return {
            "happy": self.happy_counts,
            "sad": self.sad_counts,
            "neutral": self.neutral_counts,
        }

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    @cached
    def get_total_count(self):
        return Issue.objects.filter(project=self).count()

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()

    def get_open_tasks(self):
        """Get Open tasks"""
        return ToDo.objects.filter(
            project=self, status=ToDo.Status.OPEN.value
        ).distinct("title")

    def get_grouped_tasks(self):
        """Get Open tasks"""
        open_tasks = self.get_open_tasks()
        future_tasks = []
        past_tasks = []
        for t in open_tasks:
            if t.is_past:
                past_tasks.append(t)
            else:
                future_tasks.append(t)
        return {"past": past_tasks, "future": future_tasks}

    def get_past_tasks(self):
        """Get Open tasks"""
        return ToDo.objects.filter(project=self, status=ToDo.Status.OPEN.value)


class Attachment(models.Model):
    """Holds extra information about the relationship between an offer and its
    attachments.
    """

    class AttachmentTypes(CustomEnum):
        PHOTO = 0
        URL = 1
        DOC = 2
        LOCATION = 3
        MEMBER = 4
        VIDEO = 5
        AUDIO = 6

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE, null=True, blank=True)
    todo = models.ForeignKey("ToDo", on_delete=models.CASCADE, null=True, blank=True)
    customer = models.ForeignKey(
        "Customer", on_delete=models.CASCADE, null=True, blank=True
    )
    type = models.IntegerField(
        default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly()
    )
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    url = models.URLField(null=True, blank=True)
    # pdf = models.FileField(null=True, blank=True)
    preview = models.JSONField(null=True, blank=True)
    location = models.ForeignKey(
        "network_settings.Location", null=True, blank=True, on_delete=models.CASCADE
    )
    member = models.ForeignKey(
        "networks.Member", null=True, blank=True, on_delete=models.CASCADE
    )

    def __str__(self):
        if self.issue:
            return self.issue.title if self.issue.title else self.issue.description
        return ""

    # @property
    # def simplified(self):
    #     # Make sure not to fail if there's an error
    #     simple = {
    #         "uid": str(self.uid),
    #         "image": self.upload.simplified
    #     }
    #     return simple

    # @property
    # def preview_details(self):
    #     return json.loads(self.preview) if self.preview else None

    # @property
    # def summarized(self):
    #     summary = self.simplified
    #     return summary


class ToDoManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return (
            super(ToDoManager, self).get_queryset().filter(type=ToDo.Types.TODO.value)
        )


class AllToDoManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return super(AllToDoManager, self).get_queryset()


class SubTaskManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return (
            super(SubTaskManager, self)
            .get_queryset()
            .filter(type=ToDo.Types.SUB_TASK.value)
        )


class ToDoQuerySet(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        todo_ct = ContentType.objects.get_for_model(ToDo)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_like",
                        "select uid from generic_like where \
                            generic_like.content_uid=issues_todo.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1",
                    ),
                    (
                        "rel_flagged",
                        "select uid from generic_flag where \
                            generic_flag.content_uid=issues_todo.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1",
                    ),
                    (
                        "rel_muted",
                        "select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=issues_todo.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1",
                    ),
                    (
                        "rel_reminder",
                        "select uid from generic_reminder where \
                            generic_reminder.content_uid=issues_todo.uid \
                            and generic_reminder.content_type_id=%s \
                            and generic_reminder.user_id=%s limit 1",
                    ),
                    (
                        "user_items",
                        """select array_to_string(array_agg(distinct "uid"),', ') as uids from issues_todo where \
                            issues_todo.user_id=%s \
                            or issues_todo.assignee_id=%s""",
                    ),
                ]
            ),
            select_params=(
                todo_ct.pk,
                user.pk,
                todo_ct.pk,
                user.pk,
                todo_ct.pk,
                user.pk,
                todo_ct.pk,
                user.pk,
                user.pk,
                user.pk,
            ),
        )

    def for_custom_users(self, user_ids):
        """
        Filters the queryset to only return those deals that belong to a merchant.
        """
        uids = []
        for user_id in user_ids:
            if self.filter(custom_privacy__icontains=user_id).exists():
                uids.extend(
                    self.filter(custom_privacy__icontains=user_id).values_list(
                        "uid", flat=True
                    )
                )
        uids = set(uids)
        return self.filter(uid__in=uids)

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector("title", "description")).filter(
            Q(search=SearchQuery(string))
            | Q(title__icontains=string)
            | Q(description__icontains=string)
            | Q(user__username__icontains=string)
            | Q(user__first_name__icontains=string)
            | Q(user__last_name__icontains=string)
        )


class ToDo(models.Model, CacheableMixin):

    objects = ToDoManager.from_queryset(ToDoQuerySet)()
    sub_tasks = SubTaskManager.from_queryset(ToDoQuerySet)()
    all_objects = AllToDoManager.from_queryset(ToDoQuerySet)()

    class Types(CustomEnum):
        TODO = 1
        SUB_TASK = 2

    class Status(CustomEnum):
        OPEN = 0
        IN_PROGRESS = 1
        PAUSED = 2
        CLOSED = 3
        DONE = 4
        UNDONE = 5

    class PriorityType(CustomEnum):
        P1 = 0
        P2 = 1
        P3 = 2
        NONE = 4

    class RepeatCycles(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        ONE_OFF = 4

    class RepeatFreequency(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        YEARLY = 4

    class CustomerTypes(CustomEnum):
        NONE = 0
        BUSINESS = 1
        INDIVIDUAL = 2
        NON_PROFIT = 3
        EDUCATION = 4
        RETAIL = 5
        HEALTH = 6
        GOVERNMENT = 7
        MUNICIPALITY = 8

    class SalesChannels(CustomEnum):
        NONE = 0
        ADS = 1
        SEARCH = 2
        SOCIAL_MEDIA = 3
        REFERENCE = 4
        PARTNER = 5

    class DealTypes(CustomEnum):
        NONE = 0
        POST_SALES = 1
        SALES = 2
        SERVICES = 3

    class OutcomeTypes(CustomEnum):
        NONE = 0
        HAPPY = 1
        SAD = 2
        NEUTRAL = 3

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="user_todo", on_delete=models.CASCADE)
    assignee = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="user_assigned_todo",
        on_delete=models.SET_NULL,
    )
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    attachments = models.ManyToManyField("Attachment", related_name="attachments")
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    network = models.ForeignKey(
        Network,
        related_name="network_todo",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    # role_details = models.JSONField()
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    tags = models.ManyToManyField(HashTag, blank=True)
    mentioned_users = models.ManyToManyField(
        User, related_name="mentioned_todo_users", blank=True
    )
    type = models.IntegerField(
        default=Types.TODO.value, choices=Types.as_user_friendly()
    )

    # For issue
    product = models.ForeignKey(
        "Product", on_delete=models.CASCADE, null=True, blank=True
    )
    project = models.ForeignKey(
        "Project", on_delete=models.CASCADE, null=True, blank=True
    )

    status = models.IntegerField(choices=Status.as_user_friendly())
    priority = models.IntegerField(choices=PriorityType.as_user_friendly())
    estimate = models.FloatField(default=0, blank=True, null=True)
    elapsed_time = models.FloatField(default=0, blank=True, null=True)
    development_time = models.FloatField(default=0, blank=True, null=True)
    number_of_opens = models.IntegerField(default=0, blank=True, null=True)
    open_date = models.DateTimeField(blank=True, null=True)
    in_progress_date = models.DateTimeField(blank=True, null=True)
    paused_date = models.DateTimeField(blank=True, null=True)
    closed_date = models.DateTimeField(blank=True, null=True)
    version_number = models.FloatField(default=0)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    one_off = models.DateTimeField(null=True, blank=True)
    repeat_cycle = models.IntegerField(
        choices=RepeatCycles.as_user_friendly(), blank=True, null=True
    )

    linked_issue = models.ForeignKey(
        "Issue", null=True, blank=True, on_delete=models.CASCADE
    )
    linked_post = models.ForeignKey(
        "posts.Post", null=True, blank=True, on_delete=models.CASCADE
    )
    due_time = models.CharField(max_length=10, null=True, blank=True)
    folder = models.ForeignKey(
        "folders.Folder", null=True, blank=True, on_delete=models.CASCADE
    )
    estimated_time = models.DateTimeField(null=True, blank=True)
    repeat_freequency = models.IntegerField(
        choices=RepeatFreequency.as_user_friendly(), blank=True, null=True
    )
    repeat_time = models.DateTimeField(null=True, blank=True)
    parent = models.ForeignKey(
        "Issue",
        null=True,
        blank=True,
        related_name="parent_todo",
        on_delete=models.CASCADE,
    )
    already_repeated = models.BooleanField(default=True)
    customer = models.ForeignKey(
        "Customer", null=True, blank=True, on_delete=models.CASCADE
    )

    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE, null=True, blank=True
    )
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

    order = models.SmallIntegerField(null=True, blank=True)
    saved_from = models.CharField(max_length=250, null=True, blank=True)
    start_time = models.DateTimeField(null=True, blank=True)
    paused_time = models.DurationField(null=True, blank=True)
    outcome = models.IntegerField(
        choices=OutcomeTypes.as_user_friendly(), default=OutcomeTypes.NONE.value
    )
    from_time = models.DateTimeField(null=True, blank=True)
    to_time = models.DateTimeField(null=True, blank=True)
    form_data = models.TextField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["network"])]

    @property
    def reset(self):
        self.created = self.open_date = self.modified = datetime.now()
        self.closed_date = None
        self.start_time = None
        self.paused_time = None
        self.outcome = self.OutcomeTypes.NONE.value
        self.status = self.Status.OPEN.value
        self.estimated_time = None
        self.closed_date = None
        self.paused_date = None
        self.in_progress_date = None
        self.estimate = None
        self.elapsed_time = None
        self.development_time = None
        self.from_time = None
        self.to_time = None
        return self

    @property
    def my_relations(self):
        return {
            "rsvp": getattr(self, "rel_rsvp", None),
            "like": getattr(self, "rel_like", None),
            "flagged": getattr(self, "rel_flagged", None),
            "muted": getattr(self, "rel_muted", None),
            "reminder": getattr(self, "rel_reminder", None),
        }

    # @models.permalink
    # def get_api_uri(self):
    #     return ('issue-detail', (), {'issue_uid': self.uid})

    @property
    def get_description(self):
        return self.description if self.description != self.title else None

    @property
    def update_due_time(self):
        due = None
        due_days = datetime.now() - self.created
        if self.repeat_cycle == ToDo.RepeatCycles.ONE_OFF.value:
            if self.one_off and self.one_off < datetime.now():
                due_days = datetime.now() - self.one_off
            else:
                due = None

        if self.repeat_cycle == ToDo.RepeatCycles.WEEKLY.value:
            curr_weekday = self.created.weekday()
            if curr_weekday >= 5:
                end_day = self.created
            else:
                end_day = self.created + timedelta(days=5 - self.created.weekday())
            due_days = datetime.now() - end_day
            if due_days.days > 0:
                due = due_days.days // 7 or 1
        elif self.repeat_cycle == ToDo.RepeatCycles.MONTHLY.value:
            due = datetime.now().month - self.created.month
        else:
            due = due_days.days
        if due and self.is_past:
            self.due_time = str(due)
        else:
            self.due_time = None
        return self

    @property
    def is_past(self):
        past = True
        today = date.today()
        weekday = today.weekday()
        start_delta = timedelta(days=weekday, weeks=1)
        start_of_week = today - start_delta
        end_of_week = start_of_week + timedelta(days=5)

        end_of_month = today - timedelta(days=today.day)
        if self.repeat_cycle == ToDo.RepeatCycles.ONE_OFF.value:
            if self.one_off and self.one_off > datetime.now():
                past = False
        elif self.repeat_cycle == ToDo.RepeatCycles.DAILY.value:
            if self.created.date() >= today:
                past = False
        elif self.repeat_cycle == ToDo.RepeatCycles.WEEKLY.value:
            if self.created.date() >= end_of_week:
                past = False
        elif self.repeat_cycle == ToDo.RepeatCycles.MONTHLY.value:
            if self.created.date() >= end_of_month:
                past = False
        return past

    @property
    def get_due_time(self):
        if self.is_past:
            return self.due_time
        else:
            return None

    @property
    def get_upcoming_date_in_days(self):
        due_time = ""
        today = date.today()
        weekday = today.weekday()
        start_delta = timedelta(days=weekday, weeks=1)
        start_of_week = today - start_delta
        end_of_week = start_of_week + timedelta(days=5)

        end_of_month = today - timedelta(days=today.day)
        if self.repeat_cycle == ToDo.RepeatCycles.ONE_OFF.value:
            if self.one_off and self.one_off > datetime.now():
                due_time = (self.one_off - datetime.now()).days
        elif self.repeat_cycle == ToDo.RepeatCycles.DAILY.value:
            if self.created.date() >= today:
                due_time = (self.created - today).days
        elif self.repeat_cycle == ToDo.RepeatCycles.WEEKLY.value:
            if self.created.date() >= end_of_week:
                due_time = (self.created - end_of_week).days
        elif self.repeat_cycle == ToDo.RepeatCycles.MONTHLY.value:
            if self.created.date() >= end_of_month:
                due_time = (self.created - end_of_month).days
        due_time = 1 if due_time == 0 else due_time
        return due_time

    @property
    def fetch_retrieve_past_due(self):
        """Triggers update_due_time if due_time is none."""
        if self.is_past:
            if self.due_time:
                return self.due_time
            else:
                self.update_due_time
                return self.due_time

        else:
            return None

    @property
    def status_label(self):
        return self.Status.to_slug(self.status)

    @property
    def priority_label(self):
        return self.PriorityType.to_slug(self.priority)

    @property
    def type_label(self):
        return self.Types.to_slug(self.type)

    @property
    # @cached
    def assigned_user(self):
        from users.serializers import UserSerializer

        data = None
        if self.assignee:
            data = UserSerializer(self.assignee, property="simplified").data
            assignee_member = self.network.member_network.filter(
                user=self.assignee
            ).first()
            if assignee_member and assignee_member.manager:
                data["manager"] = assignee_member.manager.user.username
        return data

    @property
    # @cached
    def author(self):
        from users.serializers import UserSerializer

        return UserSerializer(self.user, property="simplified").data

    @property
    @cached
    def address_serialized_data(self):
        return self.address.serialized_data if self.address else {}

    @property
    def get_channel(self):
        return self.channel.simplified if self.channel_id else None

    @property
    def attachment_type(self):
        if self.attachments.exists():
            return Attachment.AttachmentTypes.to_slug(
                self.attachments.values("type").first()["type"]
            )
        return None

    @property
    def member_id(self):
        return (
            self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).values("member__uid")["member__uid"]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    def next_weekday(self, d, weekday):
        days_ahead = weekday - d.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        return d + timedelta(days_ahead)

    @property
    def set_one_off(self):
        if self.network and self.network.reminder_settings:
            settings = self.network.reminder_settings
            if type(settings) == str:
                settings = ast.literal_eval(settings)
            if self.user.profile.timezone:
                tz_info = Timezone.objects.filter(name=self.user.profile.timezone).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            elif (
                "time_zone" in settings
                and Timezone.objects.filter(name=settings["time_zone"]).first()
            ):
                tz_info = Timezone.objects.filter(name=settings["time_zone"]).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            elif (
                self.network.timezone
                and Timezone.objects.filter(name=self.network.timezone).first()
            ):
                tz_info = Timezone.objects.filter(name=self.network.timezone).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            else:
                one_off = datetime.now()
            hour = minute = 0
            if "work_day_starts" in settings:
                starts = settings["work_day_starts"]
                if len(starts.split(":")) == 2:
                    hour, minute = starts.split(":")
                else:
                    hour = starts.split(":")[0]
            if self.repeat_freequency == self.RepeatFreequency.DAILY.value:
                one_off = one_off.replace(
                    hour=int(hour), minute=int(minute), second=0
                ) + timedelta(days=1)
            elif self.repeat_freequency == self.RepeatFreequency.WEEKLY.value:
                start_week = settings.get("week_start", "Monday")
                week_day = list(calendar.day_name).index(start_week.capitalize())
                if self.one_off and self.one_off.date() <= one_off.date():
                    one_off = self.one_off + timedelta(days=7)
                    self.one_off = one_off
                else:
                    one_off = self.next_weekday(one_off, week_day).replace(
                        hour=int(hour), minute=0, second=0
                    )
            elif self.repeat_freequency == self.RepeatFreequency.MONTHLY.value:
                month_start = settings.get("month_start", "1")
                if self.one_off and self.one_off.date() <= one_off.date():
                    one_off = self.one_off.replace(month=self.one_off.month + 1)
                    self.one_off = one_off
                else:
                    one_off = one_off.replace(
                        day=int(month_start), hour=int(hour), minute=0, second=0
                    ) + relativedelta(months=1)
            elif self.repeat_freequency == self.RepeatFreequency.YEARLY.value:
                if self.one_off and self.one_off.date() <= one_off.date():
                    one_off = self.one_off.replace(year=self.one_off.year + 1)
                    self.one_off = one_off
                else:
                    one_off = one_off.replace(
                        day=int(1), hour=int(hour), minute=0, second=0
                    ) + relativedelta(years=1, month=1)
            else:
                one_off = self.one_off if self.one_off else self.created
            self.repeat_time = one_off
            self.already_repeated = False
        if self.start_time:
            self.start_time = self.start_time.replace(
                year=one_off.year, month=one_off.month, day=one_off.day
            )
        if self.estimated_time:
            self.estimated_time = self.estimated_time.replace(
                year=one_off.year, month=one_off.month, day=one_off.day
            )

        return self

    @property
    def set_from_and_to_dates(self):
        one_off = self.one_off if self.one_off else self.created
        if self.repeat_cycle == self.RepeatCycles.WEEKLY.value:
            weekday = one_off.weekday()
            start_delta = timedelta(days=weekday)
            self.from_time = one_off - start_delta
            self.to_time = one_off + timedelta(days=5)
        elif self.repeat_cycle == self.RepeatCycles.MONTHLY.value:
            self.to_time = one_off + relativedelta(day=1, months=+1, days=-1)
            self.from_time = one_off + relativedelta(day=1)
        elif (
            self.repeat_freequency == self.RepeatFreequency.DAILY.value
            or self.repeat_cycle == self.RepeatCycles.DAILY.value
        ):
            self.from_time = one_off.replace(hour=0, minute=0, second=0)
            self.to_time = one_off.replace(hour=23, minute=59, second=59)
        elif self.repeat_freequency == self.RepeatFreequency.WEEKLY.value:
            self.from_time = one_off.replace(hour=0, minute=0, second=0)
            self.to_time = one_off.replace(
                hour=23, minute=59, second=59
            ) + relativedelta(weeks=1)
        elif self.repeat_freequency == self.RepeatFreequency.MONTHLY.value:
            self.from_time = one_off.replace(hour=0, minute=0, second=0)
            self.to_time = one_off.replace(
                hour=23, minute=59, second=59
            ) + relativedelta(months=1)
        elif self.repeat_freequency == self.RepeatFreequency.YEARLY.value:
            self.from_time = one_off.replace(hour=0, minute=0, second=0)
            self.to_time = one_off.replace(
                hour=23, minute=59, second=59
            ) + relativedelta(years=1)
        else:
            self.from_time = one_off.replace(hour=0, minute=0, second=0)
            self.to_time = one_off.replace(hour=23, minute=59, second=59)
        # print("one_off: %s, from_time: %s, to_time: %s" % (one_off, self.from_time, self.to_time))
        self.save()

    @property
    @cached
    def get_customer(self):
        if self.customer:
            return {"uid": self.customer_id, "title": self.customer.title}
        return {}

    @property
    @cached
    def related_content(self):
        from posts.models import Post
        from posts.serializers import ChoiceSerializer

        result = {}
        if self.linked_issue_id:
            result["attachment_details"] = self.linked_issue.attachment_details
            result["title"] = self.linked_issue.title
            result["type"] = Issue.Types.to_slug(self.linked_issue.type)
            result["content_uid"] = self.linked_issue.uid
            result["content_type"] = "issue"
        elif self.linked_post_id:
            result["attachment_details"] = self.linked_post.attachment_details
            result["title"] = self.linked_post.title
            result["type"] = Post.Types.to_slug(self.linked_post.type)
            result["content_uid"] = self.linked_post.uid
            result["content_type"] = "post"
            if self.linked_post.type == Post.Types.QUESTION.value:
                result["choices"] = ChoiceSerializer(
                    self.linked_post.choices.all(), many=True
                ).data
        elif self.customer:
            result["attachment_details"] = self.customer.attachment_details
            result["title"] = self.customer.title
            result["type"] = result["content_type"] = "customer"
            result["content_uid"] = self.customer.uid
        return result

    @property
    @cached(timeout=1000)
    def get_folder(self):
        from folders.models import Folder

        if self.folder_id:
            return (
                Folder.objects.filter(uid=self.folder_id)
                .select_related("channel")
                .only(
                    "uid",
                    "name",
                    "content_privacy",
                    "custom_privacy",
                    "channel__uid",
                    "channel__name",
                    "channel__access",
                )
                .first()
            )
        return None

    @property
    @cached(timeout=1000)
    def folder_details(self):
        # from folders.models import Folder
        if self.folder_id and self.get_folder:
            return self.get_folder.get_serialized_for_issue
        return {}

    @property
    @cached(timeout=1000)
    def post_uid(self):
        # from folders.models import Folder
        if self.folder_id and self.get_folder:
            return self.get_folder.post_uid
        return None

    @property
    @cached
    def repeat_cycle_slug(self):
        return self.RepeatCycles.to_slug(self.repeat_cycle)

    @property
    @cached
    def repeat_freequency_slug(self):
        return (
            self.RepeatFreequency.to_slug(self.repeat_freequency)
            if self.repeat_freequency
            else None
        )

    @property
    @cached
    def sales_channel_slug(self):
        return (
            self.SalesChannels.to_slug(self.sales_channel)
            if self.sales_channel
            else None
        )

    @property
    @cached
    def deal_type_slug(self):
        return self.DealTypes.to_slug(self.deal_type) if self.deal_type else None

    @property
    @cached
    def customer_type_slug(self):
        return (
            self.CustomerTypes.to_slug(self.customer_type)
            if self.customer_type
            else None
        )

    @property
    @cached
    def attachments(self):
        return Attachment.objects.filter(todo=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(
            id__in=self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).values_list("upload", flat=True)
        )

    @property
    @cached
    def photo_attachments(self):
        return (
            [
                {"image": photo.upload.serialized_data}
                for photo in self.attachments.filter(
                    type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
                ).select_related("upload")
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).exists()
            else None
        )

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data["thumbnails"]["112"]
        elif self.upload_id:
            return self.upload.serialized_data["thumbnails"]["112"]
        return None

    @property
    @cached
    def url_attachments(self):
        if self.attachments.filter(
            type=Attachment.AttachmentTypes.URL.value, url__isnull=False
        ).exists():
            return [
                {"url": i["url"], "preview": i["preview"]}
                for i in self.attachments.filter(
                    type=Attachment.AttachmentTypes.URL.value, url__isnull=False
                ).values("url", "preview")
            ]
        return None

    @property
    @cached
    def member_attachments(self):
        return (
            self.attachments.filter(type=Attachment.AttachmentTypes.MEMBER.value)
            .select_related("member")
            .first()
            .member.serialized_data
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    @cached
    def location_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.LOCATION.value)
                .select_related("location")
                .first()
                .location.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.LOCATION.value
            ).exists()
            else None
        )

    @property
    @cached
    def doc_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.DOC.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.DOC.value
            ).exists()
            else None
        )

    @property
    @cached
    def audio_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.AUDIO.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.AUDIO.value
            ).exists()
            else None
        )

    @property
    @cached
    def video_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.VIDEO.value)
                .first()
                .select_related("upload")
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.VIDEO.value
            ).exists()
            else None
        )

    @property
    @cached
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response
        if self.photo_attachments:
            response["gallery"] = self.photo_attachments
        elif self.url_attachments:
            response["url"] = self.url_attachments
        elif self.member_attachments:
            response["member"] = self.member_attachments
        elif self.location_attachments:
            response["location"] = self.location_attachments
        elif self.doc_attachments:
            response["doc"] = self.doc_attachments
        elif self.audio_attachments:
            response["audio"] = self.audio_attachments
        elif self.video_attachments:
            response["video"] = self.video_attachments
        return response

    @property
    def privacy(self):
        return formatted_privacy_settings(self)

    @property
    def hashtags(self):
        return [
            {"uid": str(tag["uid"]), "name": tag["name"]}
            for tag in self.tags.values("uid", "name")
        ]

    @property
    def likes_count(self):
        rel_like = getattr(self, "rel_like", None)
        if rel_like and self.likes.exclude(uid=rel_like).exists():
            like = self.likes.exclude(uid=rel_like).first()
            return {"user": get_user_full_name(like.user), "count": self.likes.count()}
        else:
            like = self.likes.first()
            if like:
                return {
                    "user": get_user_full_name(like.user),
                    "count": self.likes.count(),
                }
        return {"count": self.likes.count()}

    @property
    def get_product(self):
        if self.product:
            return {
                "name": self.product.name,
                "uid": self.product.uid,
                "slug": self.product.slug,
                "archived": self.product.archived,
            }
        return None

    @property
    def get_project(self):
        if self.project:
            return {
                "name": self.project.name,
                "uid": self.project.uid,
                "slug": self.project.slug,
                "archived": self.project.archived,
            }
        return None

    @property
    def last_comments(self):
        if self.comments.exists():
            comment = self.comments.select_related(
                "user"
            ).first()  # Comment.summary_for_user(self, user)
            return comment.serialized_data
        return None

    @property
    def last_likes(self):
        like = self.likes.select_related("user").first()
        if like:
            return [like.serialized_data]
        return None

    # #
    # # Generic models and counts
    # #
    @property
    def comments(self):
        from generic.models import Comment

        return Comment.for_content(self).order_by("-created")

    @property
    def likes(self):
        from generic.models import Like

        return Like.for_content(self).order_by("-created")

    @property
    def flags(self):
        from generic.models import Flag

        return Flag.for_content(self)

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()

    def save(self, *args, **kwargs):
        if self.product:
            if not self.content_privacy:
                self.content_privacy = self.product.content_privacy
            if not self.channel:
                self.channel = self.product.channel
            if not self.custom_privacy:
                self.custom_privacy = self.product.custom_privacy
        if self.folder:
            if not self.channel:
                self.channel = self.folder.channel
            if not self.custom_privacy:
                self.custom_privacy = self.folder.custom_privacy
            if not self.content_privacy:
                self.content_privacy = self.folder.content_privacy
        self.save_visible_users()
        super(ToDo, self).save(*args, **kwargs)
        if not self.from_time:
            self.set_from_and_to_dates
        if self.folder:
            self.folder.delete_from_cache()
        self.delete_from_cache()

    # def delete(self, *args, **kwargs):
    #     from generic.models import SectionAttachments
    #     SectionAttachments.objects.filter(todo=self).delete()
    #     super(ToDo, self).delete(*args, **kwargs)

    def priority_points_multiplier(self):
        """Calculate points based on priority"""
        if self.priority == self.PriorityType.P1.value:
            return 1.2
        elif self.priority == self.PriorityType.P2.value:
            return 1
        elif self.priority == self.PriorityType.P3.value:
            return 0.8
        return 1

    def estimates_points_multiplier(self):
        if self.estimate != 0:
            # if self.elapsed_time > self.estimate:
            #     return 0.8
            if self.estimate >= self.elapsed_time:
                return 1.2
            else:
                try:
                    return self.estimate / self.elapsed_time
                except Exception as e:
                    logger.exception(str(e))
                    return 0.8
        return 0.8

    def due_dates_points_multiplier(self):
        dues = 0
        try:
            if self.estimated_time:
                dues = (self.closed_date - self.estimated_time).days
            elif self.one_off:
                dues = (self.closed_date - self.one_off).days
            if dues > 0:
                return max(1 - (dues * 0.1), 0.1)
        except Exception as e:
            logger.exception(str(e))
        return 1

    def actual_time_multiplier(self):
        multiplier = min(3, self.elapsed_time or 1)
        return multiplier or 1

    def calculate_points(self, points):
        priority_points_multiplier = self.priority_points_multiplier()
        estimates_points_multiplier = self.estimates_points_multiplier()
        due_dates_points_multiplier = self.due_dates_points_multiplier()
        actual_time_multiplier = self.actual_time_multiplier()
        msg = (
            f"points: {points} priority_points_multiplier: {priority_points_multiplier} "
            f"estimates_points_multiplier: {estimates_points_multiplier} "
            f"due_dates_points_multiplier: {due_dates_points_multiplier} actual_time_multiplier: {actual_time_multiplier}"
        )
        calculated = (
            points
            * priority_points_multiplier
            * estimates_points_multiplier
            * due_dates_points_multiplier
            * actual_time_multiplier
        )
        return round(calculated, 0), msg


class CustomerQueryset(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        customer_ct = ContentType.objects.get_for_model(Customer)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_like",
                        "select uid from generic_like where \
                            generic_like.content_uid=issues_customer.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1",
                    ),
                    (
                        "rel_flagged",
                        "select uid from generic_flag where \
                            generic_flag.content_uid=issues_customer.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1",
                    ),
                    (
                        "rel_muted",
                        "select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=issues_customer.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1",
                    ),
                    (
                        "rel_reminder",
                        "select uid from generic_reminder where \
                            generic_reminder.content_uid=issues_customer.uid \
                            and generic_reminder.content_type_id=%s \
                            and generic_reminder.user_id=%s limit 1",
                    ),
                    (
                        "user_items",
                        """select array_to_string(array_agg(distinct "uid"),', ') as uids from issues_customer where \
                            issues_customer.user_id=%s \
                            or issues_customer.assignee_id=%s""",
                    ),
                ]
            ),
            select_params=(
                customer_ct.pk,
                user.pk,
                customer_ct.pk,
                user.pk,
                customer_ct.pk,
                user.pk,
                customer_ct.pk,
                user.pk,
                user.pk,
                user.pk,
            ),
        )

    def for_custom_users(self, user_ids):
        """
        Filters the queryset to only return those deals that belong to a merchant.
        """
        uids = []
        for user_id in user_ids:
            if self.filter(custom_privacy__icontains=user_id).exists():
                uids.extend(
                    self.filter(custom_privacy__icontains=user_id).values_list(
                        "uid", flat=True
                    )
                )
        uids = set(uids)
        return self.filter(uid__in=uids)

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector("title", "description")).filter(
            Q(search=SearchQuery(string))
            | Q(title__icontains=string)
            | Q(description__icontains=string)
            | Q(user__username__icontains=string)
            | Q(user__first_name__icontains=string)
            | Q(user__last_name__icontains=string)
        )


class Customer(models.Model, CacheableMixin):
    class Status(CustomEnum):
        OPEN = 0
        IN_PROGRESS = 1
        FIXED = 2
        CLOSED = 3
        POOL = 4
        RELEASED = 5

    class CustomerTypes(CustomEnum):
        NONE = 0
        BUSINESS = 1
        INDIVIDUAL = 2
        NON_PROFIT = 3
        EDUCATION = 4
        RETAIL = 5
        HEALTH = 6
        GOVERNMENT = 7
        MUNICIPALITY = 8

    class SalesChannels(CustomEnum):
        NONE = 0
        ADS = 1
        SEARCH = 2
        SOCIAL_MEDIA = 3
        REFERENCE = 4
        PARTNER = 5

    class DealTypes(CustomEnum):
        NONE = 0
        POST_SALES = 1
        SALES = 2
        SERVICES = 3

    class PriorityType(CustomEnum):
        P1 = 0
        P2 = 1
        P3 = 2
        NONE = 4

    objects = models.Manager.from_queryset(CustomerQueryset)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    assignee = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="user_assigned_customer",
        on_delete=models.SET_NULL,
    )
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    attachments = models.ManyToManyField("Attachment", related_name="attachments")
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    network = models.ForeignKey(
        Network,
        related_name="network_customer",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    # role_details = models.JSONField()
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    tags = models.ManyToManyField(HashTag, blank=True)
    mentioned_users = models.ManyToManyField(
        User, related_name="mentioned_customer_users", blank=True
    )
    # type = models.IntegerField(default=Types.ISSUE.value, choices=Types.as_user_friendly())

    # For issue
    products = models.ManyToManyField("Product", blank=True)
    # project = models.ForeignKey('Project', on_delete=models.CASCADE, null=True, blank=True)

    status = models.IntegerField(
        choices=Status.as_user_friendly(), default=Status.OPEN.value
    )
    priority = models.IntegerField(
        choices=PriorityType.as_user_friendly(), default=PriorityType.NONE.value
    )
    # estimate = models.FloatField(default=0, blank=True, null=True)
    elapsed_time = models.FloatField(default=0, blank=True, null=True)
    development_time = models.FloatField(default=0, blank=True, null=True)
    # number_of_opens = models.IntegerField(default=0, blank=True, null=True)
    open_date = models.DateTimeField(blank=True, null=True)
    in_progress_date = models.DateTimeField(blank=True, null=True)
    fix_date = models.DateTimeField(blank=True, null=True)
    closed_date = models.DateTimeField(blank=True, null=True)
    # version_number = models.FloatField(default=0)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    # one_off = models.DateTimeField(null=True, blank=True)
    # repeat_cycle = models.IntegerField(
    #     choices=RepeatCycles.as_user_friendly(), blank=True, null=True)

    # linked_issue = models.ForeignKey('Issue', null=True, blank=True, on_delete=models.CASCADE)
    # linked_post = models.ForeignKey('posts.Post', null=True, blank=True, on_delete=models.CASCADE)
    # due_time = models.CharField(max_length=10, null=True, blank=True)
    # folder = models.ForeignKey('folders.Folder', null=True, blank=True, on_delete=models.CASCADE)
    # estimated_time = models.DateTimeField(null=True, blank=True)
    # repeat_freequency = models.IntegerField(
    #     choices=RepeatFreequency.as_user_friendly(), blank=True, null=True)
    # repeat_time = models.DateTimeField(null=True, blank=True)
    parent = models.ForeignKey(
        "Customer",
        null=True,
        blank=True,
        related_name="parent_issue",
        on_delete=models.CASCADE,
    )
    # already_repeated = models.BooleanField(default=True)

    # For Customers
    deal_size = models.DecimalField(
        max_digits=10, decimal_places=2, default=0, null=True, blank=True
    )
    currency = models.ForeignKey(
        "payments.Currency", on_delete=models.CASCADE, null=True, blank=True
    )
    sales_channel = models.IntegerField(
        default=SalesChannels.NONE.value, choices=SalesChannels.as_user_friendly()
    )
    deal_type = models.IntegerField(
        default=DealTypes.NONE.value, choices=DealTypes.as_user_friendly()
    )
    customer_type = models.IntegerField(
        default=CustomerTypes.NONE.value, choices=CustomerTypes.as_user_friendly()
    )

    address = models.ForeignKey(
        "geo.Address", null=True, blank=True, on_delete=models.CASCADE
    )
    reference_id = models.UUIDField(null=True, blank=True)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

    order = models.SmallIntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["network"])]

    @property
    def my_relations(self):
        return {
            "rsvp": getattr(self, "rel_rsvp", None),
            "like": getattr(self, "rel_like", None),
            "flagged": getattr(self, "rel_flagged", None),
            "muted": getattr(self, "rel_muted", None),
            "reminder": getattr(self, "rel_reminder", None),
        }

    def save(self, *args, **kwargs):
        self.save_visible_users()
        super(Customer, self).save(*args, **kwargs)
        self.delete_from_cache()

    # @models.permalink
    # def get_api_uri(self):
    #     return ('issue-detail', (), {'issue_uid': self.uid})

    @property
    def get_description(self):
        return self.description if self.description != self.title else None

    @property
    def status_label(self):
        return self.Status.to_slug(self.status)

    @property
    def priority_label(self):
        return self.PriorityType.to_slug(self.priority)

    @property
    def type_label(self):
        return self.Types.to_slug(self.type)

    @property
    # @cached
    def assigned_user(self):
        from users.serializers import UserSerializer

        return (
            UserSerializer(self.assignee, property="simplified").data
            if self.assignee
            else None
        )

    @property
    # @cached
    def author(self):
        from users.serializers import UserSerializer

        return UserSerializer(self.user, property="simplified").data

    @property
    @cached
    def address_serialized_data(self):
        return self.address.serialized_data if self.address else {}

    @property
    def get_channel(self):
        return self.channel.simplified if self.channel_id else None

    @property
    def attachment_type(self):
        if self.attachments.exists():
            return Attachment.AttachmentTypes.to_slug(
                self.attachments.values("type").first()["type"]
            )
        return None

    @property
    def member_id(self):
        return (
            self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).values("member__uid")["member__uid"]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    # def next_weekday(self, d, weekday):
    #     days_ahead = weekday - d.weekday()
    #     if days_ahead <= 0:
    #         days_ahead += 7
    #     return d + timedelta(days_ahead)

    # @property
    # def set_one_off(self):
    #     if self.network and self.network.reminder_settings:
    #         settings = self.network.reminder_settings
    #         if type(settings) == str:
    #             settings = ast.literal_eval(settings)
    #         if 'time_zone' in settings and Timezone.objects.filter(name=settings['time_zone']).first():
    #             tz_info = Timezone.objects.filter(name=settings['time_zone']).first()
    #             one_off = datetime.now(tz_info.as_pytz_timezone)
    #         else:
    #             one_off = datetime.now()
    #         hour = int(settings['work_day_starts']) if 'work_day_starts' in settings else 0
    #         if self.repeat_freequency == self.RepeatFreequency.DAILY.value:
    #             one_off = one_off.replace(hour=hour, minute=0, second=0) + timedelta(days=1)
    #         elif self.repeat_freequency == self.RepeatFreequency.WEEKLY.value:
    #             start_week = settings.get('week_start', 'Monday')
    #             week_day = list(calendar.day_name).index(start_week.capitalize())
    #             one_off = self.next_weekday(one_off, week_day).replace(hour=hour, minute=0, second=0)
    #         elif self.repeat_freequency == self.RepeatFreequency.MONTHLY.value:
    #             month_start = settings.get('month_start', '1')
    #             one_off = one_off.replace(
    #                 day=int(month_start), hour=hour, minute=0, second=0) + relativedelta(months=1)
    #         elif self.repeat_freequency == self.RepeatFreequency.YEARLY.value:
    #             one_off = one_off.replace(
    #                 day=int(1), hour=hour, minute=0, second=0) + relativedelta(years=1, month=1)
    #         self.repeat_time = one_off
    #         self.already_repeated = False
    #     return self

    # @property
    # @cached
    # def customer(self):
    #     if self.parent and Customer.objects.filter(uid=self.parent_id).exists():
    #         return {"uid": self.parent_id, "title": self.parent.title}
    #     return {}

    # @property
    # @cached
    # def related_content(self):
    #     from posts.models import Post
    #     from posts.serializers import ChoiceSerializer
    #     result = {}
    #     if self.linked_issue_id:
    #         result['attachment_details'] = self.linked_issue.attachment_details
    #         result['title'] = self.linked_issue.title
    #         result['type'] = Issue.Types.to_slug(self.linked_issue.type)
    #         result['content_uid'] = self.linked_issue.uid
    #         result['content_type'] = 'issue'
    #     elif self.linked_post_id:
    #         result['attachment_details'] = self.linked_post.attachment_details
    #         result['title'] = self.linked_post.title
    #         result['type'] = Post.Types.to_slug(self.linked_post.type)
    #         result['content_uid'] = self.linked_post.uid
    #         result['content_type'] = 'post'
    #         if self.linked_post.type == Post.Types.QUESTION.value:
    #             result['choices'] = ChoiceSerializer(self.linked_post.choices.all(), many=True).data
    #     return result

    # @property
    # @cached
    # def folder_details(self):
    #     if self.folder_id:
    #         return self.folder.get_serialized_for_issue
    #     return {}

    @property
    @cached
    def sales_channel_slug(self):
        return (
            self.SalesChannels.to_slug(self.sales_channel)
            if self.sales_channel
            else None
        )

    @property
    @cached
    def deal_type_slug(self):
        return self.DealTypes.to_slug(self.deal_type) if self.deal_type else None

    @property
    @cached
    def customer_type_slug(self):
        return (
            self.CustomerTypes.to_slug(self.customer_type)
            if self.customer_type
            else None
        )

    @property
    @cached
    def attachments(self):
        return Attachment.objects.filter(customer=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(
            id__in=self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).values_list("upload", flat=True)
        )

    @property
    @cached
    def photo_attachments(self):
        return (
            [
                {"image": photo.upload.serialized_data}
                for photo in self.attachments.filter(
                    type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
                ).select_related("upload")
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).exists()
            else None
        )

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data["thumbnails"]["112"]
        elif self.upload_id:
            return self.upload.serialized_data["thumbnails"]["112"]
        return None

    @property
    @cached
    def url_attachments(self):
        if self.attachments.filter(
            type=Attachment.AttachmentTypes.URL.value, url__isnull=False
        ).exists():
            return [
                {"url": i["url"], "preview": i["preview"]}
                for i in self.attachments.filter(
                    type=Attachment.AttachmentTypes.URL.value, url__isnull=False
                ).values("url", "preview")
            ]
        return None

    @property
    @cached
    def member_attachments(self):
        return (
            self.attachments.filter(type=Attachment.AttachmentTypes.MEMBER.value)
            .select_related("member")
            .first()
            .member.serialized_data
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    @cached
    def location_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.LOCATION.value)
                .select_related("location")
                .first()
                .location.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.LOCATION.value
            ).exists()
            else None
        )

    @property
    @cached
    def doc_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.DOC.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.DOC.value
            ).exists()
            else None
        )

    @property
    @cached
    def audio_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.AUDIO.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.AUDIO.value
            ).exists()
            else None
        )

    @property
    @cached
    def video_attachments(self):
        return (
            [
                self.attachments.filter(type=Attachment.AttachmentTypes.VIDEO.value)
                .first()
                .select_related("upload")
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=Attachment.AttachmentTypes.VIDEO.value
            ).exists()
            else None
        )

    @property
    @cached
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response
        if self.photo_attachments:
            response["gallery"] = self.photo_attachments
        elif self.url_attachments:
            response["url"] = self.url_attachments
        elif self.member_attachments:
            response["member"] = self.member_attachments
        elif self.location_attachments:
            response["location"] = self.location_attachments
        elif self.doc_attachments:
            response["doc"] = self.doc_attachments
        elif self.audio_attachments:
            response["audio"] = self.audio_attachments
        elif self.video_attachments:
            response["video"] = self.video_attachments
        return response

    @property
    def privacy(self):
        return formatted_privacy_settings(self)

    @property
    def hashtags(self):
        return [
            {"uid": str(tag["uid"]), "name": tag["name"]}
            for tag in self.tags.values("uid", "name")
        ]

    @property
    def likes_count(self):
        rel_like = getattr(self, "rel_like", None)
        if rel_like and self.likes.exclude(uid=rel_like).exists():
            like = self.likes.exclude(uid=rel_like).first()
            return {"user": get_user_full_name(like.user), "count": self.likes.count()}
        else:
            like = self.likes.first()
            if like:
                return {
                    "user": get_user_full_name(like.user),
                    "count": self.likes.count(),
                }
        return {"count": self.likes.count()}

    @property
    def get_products(self):
        return [
            {"name": product.name, "uid": product.uid, "slug": product.slug}
            for product in self.products.all()
        ]

    @property
    def last_comments(self):
        if self.comments.exists():
            comment = self.comments.select_related(
                "user"
            ).first()  # Comment.summary_for_user(self, user)
            return comment.serialized_data
        return None

    @property
    def last_likes(self):
        like = self.likes.select_related("user").first()
        if like:
            return [like.serialized_data]
        return None

    # #
    # # Generic models and counts
    # #
    @property
    def comments(self):
        from generic.models import Comment

        return Comment.for_content(self).order_by("-created")

    @property
    def likes(self):
        from generic.models import Like

        return Like.for_content(self).order_by("-created")

    # @property
    # def bookmarks(self):
    #     from generic.models import Bookmark
    #     return Bookmark.for_content(self)

    @property
    def flags(self):
        from generic.models import Flag

        return Flag.for_content(self)

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()


def update_todo_report_and_counts(sender, instance, **kwargs):
    """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""
    from folders.models import Folder

    # Updating todo counts of the todolist. THis will use in toto's serializer
    if Folder.objects.filter(uid=instance.folder_id).exists():
        todo_list = instance.folder
        count_dict = {
            "closed_todos": todo_list.todos.filter(
                status=ToDo.Status.CLOSED.value
            ).count(),
            "total_count": todo_list.todos.count(),
            "open_todos": todo_list.todos.filter(status=ToDo.Status.OPEN.value).count(),
        }
        cache.set("%s-todos" % instance.folder_id, count_dict, timeout=172800)

    import pika
    from django.conf import settings

    if "created" not in kwargs and instance.created.date() < datetime.now().date():
        return

    # Start the connection
    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
    connection = pika.BlockingConnection(parameters)

    channel = connection.channel()

    body = json.dumps(
        {
            "folder_uid": str(instance.folder_id),
            "user_id": instance.assignee_id,
            "date": str(datetime.now().date()),
        }
    )

    channel.queue_declare(
        queue="todo-reports", durable=True, exclusive=False, auto_delete=False
    )
    channel.basic_publish(exchange="", routing_key="todo-reports", body=body)

    connection.close()


def update_issue_trend(sender, instance, **kwargs):
    """Update product issue trend analysis whenever an issue
    is added/updated/deleted
    """
    if instance.product_id and Product.objects.filter(uid=instance.product_id).exists():
        Product.objects.get(uid=instance.product_id).update_indicators()


# post_save.connect(update_todo_report_and_counts, sender=ToDo, dispatch_uid='update_todo_report')
#
# post_delete.connect(update_todo_report_and_counts, sender=ToDo, dispatch_uid='update_todo_report_on_delete')

post_save.connect(update_issue_trend, sender=Issue, dispatch_uid="update_issue_trend")
post_delete.connect(
    update_issue_trend, sender=Issue, dispatch_uid="update_issue_trend_on_delete"
)


@receiver(post_delete, sender=ToDo, dispatch_uid="todo_delete_signal")
def remove_reward_for_todo(sender, instance, using, **kwargs):
    from payments.models import Reward
    from users.models import ActivityLog

    ActivityLog.objects.filter(tasks_uids__icontains=str(instance.uid)).delete()
    Reward.remove_reward(instance.uid, ToDo)


# @receiver(pre_save, sender=ToDo, dispatch_uid='todo_pre_save')
# def send_notification_todo_reopen(sender, instance, raw, using, **kwargs):
#     """
#     Add the credit card as a "Customer" on Stripe
#     """

#     from users.tasks import send_info_email
#     if not instance.uid:
#         return None
#     current = instance
#     previous = ToDo.objects.filter(uid=instance.uid).first()
#     if previous:
#         current_status = ToDo.Status.to_slug(current.status)
#         old_status = ToDo.Status.to_slug(previous.status)
#         if current_status == 'open' and old_status == 'closed':
#             send_info_email.delay({
#                 'updated_user': str(instance.user.get_full_name()),
#                 'uid': str(instance.uid),
#                 'old_status': str(old_status),
#                 'saved_from': current.saved_from,
#                 'status': str(current_status)})


def generate_project_update_email(sender, instance, **kwargs):
    """Generate an email to send project updates."""
    try:
        if not instance.project:
            return
        update_data = {}
        todo = ToDo.objects.filter(uid=instance.uid).first()
        if not todo:
            update_data = {
                "{} has added a new task".format(
                    instance.user.get_full_name()
                ): instance.title
            }
        else:
            if todo.status == instance.status:
                return
            elif instance.status == ToDo.Status.CLOSED.value:
                update_data = {
                    "{} has updated status of task to {}".format(
                        instance.assigned_user.get("name"),
                        instance.get_status_display(),
                    ): instance.title
                }
        from issues.tasks import send_project_update

        if update_data:
            if instance.project and instance.project.send_update_email:
                send_project_update.delay(instance.project.uid, update_data)
    except Exception as e:
        logger.exception(e)


pre_save.connect(
    generate_project_update_email,
    sender=ToDo,
    dispatch_uid="generate_project_update_email",
)


def update_todo_socket(sender, instance, created, raw, **kwargs):
    """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

    import pika
    from django.conf import settings

    if not created and (datetime.now() - instance.modified).total_seconds() > 120:
        return

    # Start the connection
    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
    connection = pika.BlockingConnection(parameters)

    channel = connection.channel()

    body = json.dumps(
        {
            "type": "todo-create",
            "todoId": str(instance.uid),
            "networkId": str(instance.network_id),
        }
    )
    # channel.exchange_declare(exchange=uri, exchange_type='direct')
    channel.queue_declare(
        queue="socketio-queue", durable=True, exclusive=False, auto_delete=False
    )
    channel.basic_publish(exchange="", routing_key="socketio-queue", body=body)

    connection.close()

    update_todo_report_and_counts(sender, instance, **kwargs)
    if created:
        from utils.webhooks import post_to_albato_web_hook
        post_to_albato_web_hook.delay("todo", str(instance.uid))


def update_socket_todo_delete(sender, instance, **kwargs):
    """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

    # if created:
    import pika
    from django.conf import settings
    from folders.models import FolderContents
    from generic.models import Comment

    InAppNotifications.objects.filter(content_uid=instance.uid).delete()
    comment_uids = Comment.objects.filter(content_uid=instance.uid).values_list(
        "uid", flat=True
    )
    InAppNotifications.objects.filter(
        content_uid__in=[str(i) for i in comment_uids]
    ).delete()
    Comment.objects.filter(content_uid=instance.uid).delete()
    FolderContents.objects.filter(content_uid=instance.uid).delete()

    # Start the connection
    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
    connection = pika.BlockingConnection(parameters)

    channel = connection.channel()

    body = json.dumps(
        {
            "type": "todo-delete",
            "todoId": str(instance.uid),
            "networkId": str(instance.network_id),
        }
    )
    # channel.exchange_declare(exchange=uri, exchange_type='direct')
    channel.queue_declare(
        queue="socketio-queue", durable=True, exclusive=False, auto_delete=False
    )
    channel.basic_publish(exchange="", routing_key="socketio-queue", body=body)

    connection.close()

    update_todo_report_and_counts(sender, instance, **kwargs)


post_save.connect(
    update_todo_socket, sender=ToDo, dispatch_uid="update__todo_socket_io"
)

post_delete.connect(
    update_socket_todo_delete, sender=ToDo, dispatch_uid="update_socket_io_todo_delete"
)

def update_albato_web_hook(sender, instance, created, raw, **kwargs):
    if created:
        from utils.webhooks import post_to_albato_web_hook
        post_to_albato_web_hook.delay("project", str(instance.uid))


post_save.connect(
    update_albato_web_hook, sender=Project, dispatch_uid="update_albato_web_hook"
)

def invalidate_post_cat_cache(sender, instance, **kwargs):

    for user_id in instance.visible_users:
        cache.delete(f"{user_id}-post-cats")


post_save.connect(
    invalidate_post_cat_cache, sender=Project, dispatch_uid="invalidate_post_cat_cache"
)

post_delete.connect(
    invalidate_post_cat_cache, sender=Product, dispatch_uid="invalidate_post_cat_cache"
)

pre_delete.connect(
    invalidate_post_cat_cache, sender=Project, dispatch_uid="invalidate_post_cat_cache"
)

pre_delete.connect(
    invalidate_post_cat_cache, sender=Product, dispatch_uid="invalidate_post_cat_cache"
)