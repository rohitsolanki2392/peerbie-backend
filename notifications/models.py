from __future__ import unicode_literals
from django.utils.translation import ugettext as _
from django.utils import translation


# import pytz
import json
import logging
import inflect
import uuid
import html
from html.parser import HTMLParser
from datetime import datetime, timedelta
from bs4 import BeautifulSoup

# from cache.utils import cached
# from django.db.models import Q
from django.db import models
from django.db.models import Sum
from django.db.models.signals import post_save
from django.contrib.postgres.fields import ArrayField
from django.db.models import QuerySet
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import User
from django.contrib.gis.db import models as gismodels

# from search.utils.postgresql import generate_tsquery
# from utils.models import ListField
from utils.constants import BONUS_REWARD_SLUG
from utils.datastructures import CustomEnum

# from uuidfield.fields import UUIDField
from django.contrib.contenttypes.fields import GenericForeignKey
from users.models import Profile
from uploads.models import Upload

from django.contrib.postgres.search import SearchVector, SearchQuery
from django.db.models import Q

from utils.cache.utils import cached
from utils.cache.mixins import CacheableMixin


error_log = logging.getLogger("commands")

UA_URL_SCHEMA = "bulaapp://"
FOLLOW_URL = "%(intent)s/%(data)s"


def encode_html(content):
    if content:
        return html.escape(content)
    else:
        return content


def decode_html(content):
    h = HTMLParser.HTMLParser()
    return h.unescape(content)


class InAppNotificationType(models.Model):
    class Visibility(CustomEnum):
        OFF = 0
        ON = 1

    class Types(CustomEnum):
        ACTIVITY = 0
        ACCOUNT = 1

    name = models.CharField(max_length=75)
    slug = models.SlugField(max_length=75, unique=True)
    description = models.TextField(max_length=500, null=True, blank=True)
    type = models.PositiveSmallIntegerField(choices=Types.as_user_friendly(), default=0)
    public = models.BooleanField(default=False)
    phone_notifications = models.BooleanField(default=True)

    def __str__(self):
        return self.slug

    class Meta:
        verbose_name_plural = "InAppNotification Type"
        # db_table = 'users_inappnotificationtype'

    @property
    def summarized(self):
        summary = {"slug": self.slug}
        return summary


class InAppNotificationsQuerySet(QuerySet):
    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.annotate(search=SearchVector("title", "body")).filter(Q(search=SearchQuery(string)))


class InAppNotifications(gismodels.Model, CacheableMixin):
    class States(CustomEnum):
        DELETED = 0
        UNREAD = 1
        READ = 2

    # class ExclusiveType(CustomEnum):
    #     FOLLOW = 0
    #     GROUP = 1

    objects = models.Manager.from_queryset(InAppNotificationsQuerySet)()
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = gismodels.DateTimeField(auto_now_add=True)
    state = gismodels.PositiveSmallIntegerField(choices=States.as_user_friendly(), default=1)
    title = gismodels.CharField(max_length=100)
    body = gismodels.TextField(max_length=250)
    follow_url = gismodels.CharField(max_length=100, null=True, blank=True)
    inappnotification_type = gismodels.ForeignKey(
        InAppNotificationType, related_name="messages", on_delete=models.CASCADE
    )
    image = gismodels.ForeignKey(
        Upload,
        related_name="messages",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )

    # user relationship
    user = gismodels.ForeignKey(User, related_name="messages", null=True, blank=True, on_delete=models.CASCADE)

    # merchant relationship
    account = gismodels.ForeignKey(
        "network_settings.Account",
        related_name="messages",
        null=True,
        blank=True,
        verbose_name="Contributor",
        on_delete=models.CASCADE,
    )

    # group relationship
    network = gismodels.ForeignKey(
        "networks.Network",
        related_name="messages",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    channel = gismodels.ForeignKey(
        "networks.Channel",
        related_name="messages",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    point = gismodels.PointField(null=True, blank=True)

    # content relationship
    content_type = gismodels.ForeignKey(ContentType, null=True, blank=True, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)

    content = GenericForeignKey("content_type", "content_uid")

    public = models.BooleanField(default=False)

    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    role_details = models.JSONField(null=True, blank=True)
    external_notification = models.BooleanField(default=False)

    class Meta:
        ordering = ("-created",)
        verbose_name_plural = "InAppNotifications"
        # db_table = 'users_inappnotifications'

    def __str__(self):
        return self.title

    def delete(self, *args, **kwargs):
        InAppNotificationReport.objects.filter(notification=self).delete()
        super(InAppNotifications, self).delete(*args, **kwargs)

    @property
    @cached
    def collection_id(self):
        from folders.models import FolderContents
        from issues.models import Issue

        if isinstance(self.content, FolderContents):
            return str(self.content.folder_id)
        elif isinstance(self.content, Issue):
            folder_content = (
                FolderContents.objects.filter(
                    content_uid=self.content_uid,
                    content_type=ContentType.objects.get_for_model(Issue),
                )
                .values("folder_id")
                .first()
            )
            if folder_content:
                return str(folder_content["folder_id"])
        else:
            return str(self.content_uid)
        return None

    @property
    @cached
    def post(self):
        from posts.models import Post

        if isinstance(self.content, Post):
            return self.content
        elif getattr(self.content, "content", None) and isinstance(self.content.content, Post):
            return self.content.content
        elif getattr(self.content, "post", None):
            return self.content.post
        return None

    @property
    @cached
    def get_common_title(self):
        if self.channel_id:
            return self.channel.name
        elif self.network_id:
            return self.network.name
        else:
            return "Contacts"

    def get_content_property(self, property_name):
        try:
            if self.content_uid:
                if hasattr(self.content, property_name):
                    return str(getattr(self.content, property_name))
            return None
        except:
            return None

    @property
    @cached
    def get_parent_type(self):
        parent_type = None
        if getattr(self.content, "content", None) and self.content.content_type.model in ["issue", "todo"]:
            parent_type = self.content.content.type_label.capitalize()
        elif getattr(self.content, "content", None) and self.content.content_type.model == "customer":
            parent_type = "Customer"
        elif getattr(self.content, "content", None) and self.content.content_type.model == "post":
            parent_type = "Post"
        return parent_type

    @property
    @cached
    def get_parent_type_uid(self):
        parent_uid = None
        if getattr(self.content, "content", None) and self.content.content_type.model in ["issue", "todo", "customer"]:
            parent_uid = str(self.content.content_uid)
        elif getattr(self.content, "content", None) and self.content.content_type.model == "post":
            parent_uid = str(self.content.content_uid)
        return parent_uid

    @property
    def safe_image(self):
        try:
            return self.image.serialized_data if self.image_id else None
        except:
            return None

    def safe_get_user(self):
        "return smplified user object"
        if self.user_id:
            try:
                author_info = self.user.profile.simplified_for_message
            except:
                author_info = self.serialize_user(self.user)
            return author_info
        return None

    @property
    @cached
    def get_image(self):
        if self.content_type.name == "location":
            return self.content.image

        if self.content_type.name == "post":
            if self.content.upload_id:
                return self.content.upload
            else:
                return None
        if self.inappnotification_type.slug in [
            "new-member-request",
            "new-network-member",
            "member-termination",
        ]:
            try:
                return self.content.user.profile.images.filter()[0]
            except:
                return None

        if self.inappnotification_type.slug in [
            "new-channel-member-request",
            "new-channel-member",
            "new-channel-member-by-admin",
        ]:
            try:
                return self.content.member.user.profile.images.filter()[0]
            except:
                return None

    @cached
    def get_follow_url(self, gen_obj=None):
        engine = inflect.engine()
        from networks.models import Member

        if self.content_type.name == "offer":
            follow_url = FOLLOW_URL % {
                "intent": "offers",
                "data": str(self.content_uid),
            }
        elif self.content_type.name == "event":
            follow_url = FOLLOW_URL % {
                "intent": "events",
                "data": str(self.content_uid),
            }
        elif self.content_type.name == "gallery item":
            follow_url = None
        elif self.inappnotification_type.slug == "new-member-request":
            follow_url = FOLLOW_URL % {
                "intent": "networks",
                "data": str(self.network_id),
            }
        elif self.inappnotification_type.slug in [
            "new-network-member",
            "network-request",
            "network-activated",
        ]:
            follow_url = FOLLOW_URL % {
                "intent": "networks",
                "data": str(self.network_id),
            }
        elif self.inappnotification_type.slug in [
            "new-channel-member-request",
            "new-channel-member",
            "new-channel-member-by-admin",
        ]:
            follow_url = FOLLOW_URL % {
                "intent": "channels",
                "data": str(self.channel_id),
            }
        elif self.inappnotification_type.slug == "new-points":
            follow_url = FOLLOW_URL % {
                "intent": "credits",
                "data": str(self.content_uid),
            }
        elif self.inappnotification_type.slug in [
            "post-like",
            "new-post",
            "post-bookmark",
            "post-flag",
            "post-attachment",
        ]:
            follow_url = FOLLOW_URL % {"intent": "posts", "data": str(self.content_uid)}
        elif self.inappnotification_type.slug in ["post-comment-like"]:
            follow_url = FOLLOW_URL % {
                "intent": "posts",
                "data": str(self.content.content_uid),
            }
        elif self.inappnotification_type.slug in ["new-question", "question-vote"]:
            follow_url = FOLLOW_URL % {
                "intent": "questions",
                "data": str(self.content_uid),
            }
        elif self.inappnotification_type.slug == "post-saved":
            follow_url = FOLLOW_URL % {
                "intent": "savedposts",
                "data": str(self.content_uid),
            }
        elif self.inappnotification_type.slug in [
            "post-comment",
            "comment-mention",
            "comment-reply",
        ]:
            follow_url = FOLLOW_URL % {
                "intent": "posts",
                "data": str(self.content.content_uid),
            }
        elif self.inappnotification_type.slug == "new-follower":
            if self.network_id and Member.objects.filter(network=self.network, user=self.user).exists():
                membership_uid = (
                    Member.objects.filter(network=self.network, user=self.user).values("uid").first()["uid"]
                )
                follow_url = FOLLOW_URL % {
                    "intent": "memberships",
                    "data": str(membership_uid),
                }
            else:
                follow_url = FOLLOW_URL % {
                    "intent": engine.plural(str(self.content_type.model)),
                    "data": str(self.content_uid),
                }
        elif self.inappnotification_type.slug == "check-in":
            follow_url = FOLLOW_URL % {
                "intent": "locations",
                "data": str(self.content.location.uid),
            }
        elif "folder" in self.inappnotification_type.slug:
            follow_url = FOLLOW_URL % {
                "intent": "folders",
                "data": str(self.content_uid),
            }
        elif self.inappnotification_type.slug in ["start-day", "end-day"]:
            follow_url = FOLLOW_URL % {
                "intent": "posts",
                "data": str(self.content.post_id),
            }

        elif self.inappnotification_type.slug == BONUS_REWARD_SLUG:
            follow_url = FOLLOW_URL % {"intent": "rewards", "data": "points_ladder"}
        else:
            try:
                follow_url = FOLLOW_URL % {
                    "intent": engine.plural(str(self.content_type.model)),
                    "data": str(self.content_uid),
                }
            except:
                follow_url = None
        return follow_url

    def get_point_from_user(self, user):
        from devices.models import Record

        point = None
        if user.profile.point:
            return user.profile.point
        if user.profile.city:
            point = user.profile.city.point
        elif user.devices.all().exists():
            if user.devices.filter(city__isnull=False).exists():
                point = user.devices.filter(city__isnull=False)[0].city.point
            else:
                if Record.objects.filter(device=user.devices.all()[0]).exists():
                    last_record = Record.objects.filter(device__in=user.devices.all()).order_by("-created")[0]
                    point = last_record.point
        return point

    @property
    def get_point(self):
        # from offers.models import Offer
        # from events.models import Event
        from networks.models import Member, ChannelMember
        from network_settings.models import Contributor, Checkin
        from posts.models import Post

        point = None

        if isinstance(self.content, Post):
            point = self.content.point
        elif isinstance(self.content, Checkin):
            point = self.content.location.point
        elif isinstance(self.content, Contributor):
            point = self.get_point_from_user(self.content.merchant.admin)
        elif isinstance(self.content, Member):
            point = self.get_point_from_user(self.content.user)
        elif isinstance(self.content, ChannelMember):
            point = self.get_point_from_user(self.content.member.user)
        else:
            if self.user and Profile.objects.filter(user=self.user).exists():
                point = self.get_point_from_user(self.user)
        return point

    @property
    def generate_title(self):
        from network_settings.models import Role

        if self.inappnotification_type.slug == "new-device-login":
            title = "<b>Unrecognised login from a new device</b>"
        elif self.inappnotification_type.slug == "photo-flagged":
            title = _("Photo Reported")
        elif self.inappnotification_type.slug == BONUS_REWARD_SLUG:
            title = _("Good job!  points rewarded!")
        elif self.network:
            if self.role_details:
                role_details = self.role_details
                if role_details.get("role"):
                    title = role_details.get("role")
                    if Role.objects.filter(slug=title).exists():
                        title = Role.objects.filter(slug=title).first().name
                    else:
                        title = title.title()
                elif role_details.get("department"):
                    title = role_details.get("department")
                elif getattr(self.content, "channel", None):
                    title = getattr(self.content, "channel", None).name
                elif self.channel:
                    title = self.channel.name
                else:
                    title = self.network.formatted_name
            else:
                title = self.network.formatted_name
        else:
            title = _("Contacts")
        return title

    def generate_body(self, generic_obj=None):
        from issues.models import Issue, ToDo, Customer

        body = "Message Body"
        if generic_obj:
            return generic_obj.message_body
        if not self.content:
            return body

        if self.inappnotification_type.slug == "credit-expiry":
            body = _("Your %(credit)s are expiring soon. Please use it.") % {
                "credit": sum(
                    [
                        c.amount
                        for c in self.user.reward_set.filter(
                            state=0,
                            expires__lt=(datetime.utcnow() + timedelta(days=7)),
                            expires__gt=(datetime.utcnow() + timedelta(days=6)),
                        )
                    ]
                )
            }

        elif self.inappnotification_type.slug == "new-post":
            title = ""
            if self.content.title:
                title = "({0}) ".format(self.content.title)
            if self.content.category.slug == "recommendations":
                body = _("<b>%(user)s</b> recommended: <b>%(post)s<b> %(body)s") % {
                    "user": self.safe_user_name,
                    "post": title,
                    "body": self.content.body,
                }
            else:
                body = _("<b>%(user)s</b> posted: <b>%(post)s<b> %(body)s") % {
                    "user": self.safe_user_name,
                    "post": title,
                    "body": self.content.body,
                }

        elif self.inappnotification_type.slug == "post-bookmark":
            body = _("<b>%(user)s</b> saved <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "post-flag":
            body = _("<b>%(user)s</b> flagged your post <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug in [
            "post-comment",
            "issue-comment",
            "customer-comment",
            "todo-comment",
        ]:
            post_body = None
            if hasattr(self.content, "content") and self.content.content:
                if isinstance(self.content.content, Issue):
                    post_body = self.content.content.description
                elif isinstance(self.content.content, Customer):
                    post_body = self.content.content.description
                elif isinstance(self.content.content, ToDo):
                    post_body = self.content.content.title
                else:
                    post_body = self.content.content.body
            body = _("<b>%(user)s</b> made a comment: (%(post)s) <b>%(comment)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.content.title or post_body),
                "comment": encode_html(self.content.text),
            }

        elif self.inappnotification_type.slug == "post-comment-like":
            body = _('<b>%(user)s</b> liked a comment: "%(comment)s"') % {
                "user": self.safe_user_name,
                "comment": encode_html("\n".join(self.content.text.split("\n")[:2])),
            }

        elif self.inappnotification_type.slug == "post-like":
            body = _("<b>%(user)s</b> liked a post: <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "question-create":
            body = _("New Question: <b>%(question)s</b>") % {
                "question": encode_html(self.content.title or self.content.body)
            }

        elif self.inappnotification_type.slug == "question-vote":
            body = _("<b>%(user)s</b> replied to <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "question-bookmark":
            body = _("<b>%(user)s</b> saved <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "question-flag":
            body = _("<b>%(user)s</b> flagged <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "question-comment":
            body = _("<b>%(user)s</b> commented on <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "question-comment-like":
            body = _('<b>%(user)s</b> liked the comment "%(comment)s"') % {
                "user": self.safe_user_name,
                "comment": encode_html(self.content.text),
            }

        elif self.inappnotification_type.slug == "question-like":
            body = _("<b>%(user)s</b> liked <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "new-question":
            body = _("<b>%(user)s</b> asked a question: <b>%(question)s</b>") % {
                "user": self.safe_user_name,
                "question": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "post-saved":
            body = _("<b>%(user)s</b> saved <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.post.title),
            }

        elif self.inappnotification_type.slug == "post-attachment":
            body = _("<b>%(user)s</b> posted %(attachment)s <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "attachment": encode_html(self.content.attachment_type),
                "post": encode_html(self.content.post.title),
            }

        elif self.inappnotification_type.slug == "flagged-content":
            body = _("<b>%(user)s</b> flagged <b>%(flag)s</b>") % {
                "user": self.safe_user_name,
                "flag": encode_html(getattr(self.content, "title", None)),
            }

        elif self.inappnotification_type.slug == "comment-liked":
            body = _("<b>%(user)s</b> liked <b>%(comment)s</b>") % {
                "user": self.safe_user_name,
                "comment": encode_html(self.content.text),
            }

        elif self.inappnotification_type.slug == "new-event":
            body = _("<b>%(user)s</b> is inviting you to an event: <b>%(event)s</b>") % {
                "user": self.safe_user_name,
                "event": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "event-attendance":
            body = _("<b>%(user)s</b> is attending an event: <b>%(event)s</b>") % {
                "user": self.safe_user_name,
                "event": encode_html(self.content.title or self.content.body),
            }

        # elif self.inappnotification_type.slug == 'new-network-member':
        #     body = _('<b>%(user)s</b> joined. Welcome him!') % {'user': self.safe_user_name}

        elif self.inappnotification_type.slug == "new-channel-member":
            body = _("You are approved to %(channel)s channel. Click here to get started!") % {
                "channel": encode_html(self.channel.name)
            }

        elif self.inappnotification_type.slug == "new-channel-member-by-admin":
            body = _("You are added to %(channel)s channel by <b>%(admin)s</b>") % {
                "admin": self.get_safe_user_name(self.user),
                "channel": encode_html(self.channel.name),
            }
        # elif self.inappnotification_type.slug == 'member-termination':
        #     if self.channel:
        #         body = _('<b>%(user)s</b> terminated from <b>%(network)s</b>') % {
        #             'user': self.safe_user_name, 'network': encode_html(self.channel.name)}
        #     else:
        #         body = _('<b>%(user)s</b> terminated from <b>%(network)s</b>') % {
        #             'user': self.safe_user_name, 'network': encode_html(self.network.name)}

        elif self.inappnotification_type.slug == "network-request":
            if self.channel:
                body = _("<b>%(network)s</b> requested") % {"network": encode_html(self.channel.name)}
            else:
                body = _("<b>%(network)s</b> requested") % {"network": encode_html(self.content.name)}

        # elif self.inappnotification_type.slug == 'network-activated':
        #     if self.channel:
        #         body = _('<b>%(network)s</b> is activated.') % {'network': encode_html(self.channel.name)}
        #     else:
        #         body = _('<b>%(network)s</b> is activated.') % {'network': encode_html(self.network.name)}

        elif self.inappnotification_type.slug == "classified-added":
            body = _("New item for sale: <b>%(offer)s</b>") % {
                "offer": encode_html(self.content.title or self.content.body)
            }
            # if getattr(self.content, 'price_high', False):
            #     if self.content.price_high == 0:
            #         body = _('<b>%(user)s</b> is giving away stuff:<b>%(offer)s</b>') % {
            #             'user': self.safe_user_name, 'offer': encode_html(self.content.title or self.content.body)}
            try:
                if self.content.price_high is None or self.content.price_high == 0:
                    body = _("<b>%(user)s</b> is giving away stuff: <b>%(offer)s</b>") % {
                        "user": self.safe_user_name,
                        "offer": encode_html(self.content.title or self.content.body),
                    }
            except:
                pass

        elif self.inappnotification_type.slug == "new-follower":
            from_user_name = self.content.from_user.profile.get_full_name
            body = _("<b>%(user)s</b> sent a follow request") % {"user": from_user_name}

        elif self.inappnotification_type.slug == "classified-sold":
            body = _("<b>%(offer)s</b> you saved is sold") % {
                "offer": encode_html(self.content.title or self.content.body)
            }

        elif self.inappnotification_type.slug == "classfied-removed":
            body = _("<b>%(offer)s</b> has been removed") % {
                "offer": encode_html(self.content.title or self.content.body)
            }

        elif self.inappnotification_type.slug == "event-updated":
            body = _("<b>%(user)s</b> updated the event: <b>%(event)s</b>") % {
                "user": self.safe_user_name,
                "event": encode_html(self.content.title or self.content.body),
            }

        elif self.inappnotification_type.slug == "network-invite":
            body = _("<b>%(user)s</b> invited you to join <b>%(network)s</b>") % {
                "user": self.safe_user_name,
                "network": encode_html(self.content.network.name),
            }

        elif self.inappnotification_type.slug == "invitee-joins":
            invitee = self.content.user.profile.get_full_name
            body = _("Your invitee <b>%(user)s</b> joined <b>%(network)s</b>") % {
                "user": invitee,
                "network": encode_html(self.content.network.name),
            }

        # elif self.inappnotification_type.slug == 'discounts-expiring':
        #     # Work around here like 'credit-expiry'
        #     body = _('Your discounts will expire soon.')

        # elif self.inappnotification_type.slug == 'network-request':
        #     body = _('<b> %(user)s </b> requested <b> %(network)s </b>') % {
        #         'user': self.safe_user_name, 'network': self.network.formatted_name}

        elif self.inappnotification_type.slug == "network-activated":
            if self.channel:
                body = _("<b> %(network)s </b> is activated, please follow the join link.") % {"network": self.channel}
            else:
                body = _("<b> %(network)s </b> is activated, please follow the join link.") % {
                    "network": self.network.formatted_name
                }

        elif self.inappnotification_type.slug == "new-network-member":
            if self.channel:
                body = _("<b>%(user)s</b> joined <b>%(network)s</b>") % {
                    "user": self.safe_user_name,
                    "network": self.channel.name,
                }
            else:
                body = _("<b>%(user)s</b> joined <b>%(network)s</b>") % {
                    "user": self.safe_user_name,
                    "network": self.network.formatted_name,
                }

        elif self.inappnotification_type.slug == "member-termination":
            if self.channel:
                body = _("Your membership is terminated from <b> %(network)s</b>") % {"network": self.channel.name}
            else:
                body = _("Your membership is terminated from <b> %(network)s</b>") % {
                    "network": self.network.formatted_name
                }

        elif self.inappnotification_type.slug == "new-member-request":
            body = _("<b>%(user)s</b> wants to join <b> %(network)s</b>. Please enable request") % {
                "user": self.get_safe_user_name(self.content.user),
                "network": self.network.formatted_name,
            }
        elif self.inappnotification_type.slug == "new-channel-member-request":
            body = _("<b>%(user)s</b> wants to join <b> %(network)s</b>. Please enable request") % {
                "user": self.safe_user_name,
                "network": self.channel.name,
            }

        elif self.inappnotification_type.slug == "new-points":
            body = _("You earned %(reward)s because <b>%(reason)s</b>") % {
                "reward": self.content.reward_value,
                "reason": self.content.get_reason,
            }

        elif self.inappnotification_type.slug == "event-flag":
            body = _("<b>%(user)s</b> flagged <b>%(event)s</b>") % {
                "user": self.safe_user_name,
                "event": encode_html(self.content.title or self.content.body),
            }
        elif self.inappnotification_type.slug == "check-in":
            body = _("<b>%(user)s</b> checked in to <b>%(location)s</b>") % {
                "user": self.safe_user_name,
                "location": encode_html(self.content.location.name),
            }
        elif self.inappnotification_type.slug == "new-device-login":
            body = self.body
        elif self.inappnotification_type.slug == "event-like":
            body = _("<b>%(user)s</b> liked <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "post": encode_html(self.content.title or self.content.body),
            }
        elif self.inappnotification_type.slug == "new-folder-with-collaboration":
            body = _("<b>%(user)s</b> wants to collaborate with you for %(folder)s") % {
                "user": self.safe_user_name,
                "folder": encode_html(self.content.name),
            }
        elif self.inappnotification_type.slug == "new-folder":
            body = _("<b>%(user)s</b> wants to share collection %(folder)s") % {
                "user": self.safe_user_name,
                "folder": encode_html(self.content.name),
            }
        elif self.inappnotification_type.slug == "folder-content-added":
            body = _("<b>%(user)s</b> added to collection: (%(folder)s) <b>%(post)s</b>") % {
                "user": self.safe_user_name,
                "folder": encode_html(self.content.folder.name),
                "post": encode_html(self.content.content.title or self.content.content.body),
            }
        elif self.inappnotification_type.slug == "folder-content-removed":
            body = _("<b>%(user)s</b> removed from collection: (%(folder)s)") % {
                "user": self.safe_user_name,
                "folder": encode_html(self.content.name),
            }
        elif self.inappnotification_type.slug == "member-welcome":
            body = _("%(user)s welcomed you to %(network)s") % {
                "user": self.safe_user_name,
                "network": self.content.network.formatted_name,
            }
        elif self.inappnotification_type.slug in ["comment-mention"]:
            body = _("<b>%(user)s</b> mentioned about you: <b>%(comment)s</b>") % {
                "user": self.safe_user_name,
                "comment": encode_html("\n".join(self.content.text.split("\n")[:2])),
            }
        elif self.inappnotification_type.slug == "comment-reply":
            body = _("<b>%(user)s</b> replied to your post: <b>%(comment)s</b>.") % {
                "user": self.safe_user_name,
                "comment": encode_html("\n".join(self.content.text.split("\n")[:2])),
            }
        elif self.inappnotification_type.slug == "issue":
            # post = '%(product)s %(priority)s %(title)s' % {
            #     'product': ', '.join(self.content.products.all().values_list('name', flat=True)),
            #     'priority': Post.PriorityType.to_slug(self.content.priority),
            #     'title': encode_html(self.content.title or self.content.body)}
            post = encode_html(self.content.title or self.content.description)
            if self.content.status == Issue.Status.OPEN.value:
                body = _("New Issue Created %(post)s") % {"post": post}
            elif self.content.status == Issue.Status.FIXED.value:
                body = _("Issue Fixed %(post)s") % {"post": post}
            elif self.content.status == Issue.Status.CLOSED.value:
                body = _("Issue Closed %(post)s") % {"post": post}
            elif self.content.status == Issue.Status.POOL.value:
                body = _("Feature Pooled %(post)s") % {"post": post}
            elif self.content.status == Issue.Status.RELEASED.value:
                body = _("Feature Released %(post)s") % {"post": post}
            elif self.content.status == Issue.Status.IN_PROGRESS.value:
                body = _("Work Got Started %(post)s") % {"post": post}
        elif self.inappnotification_type.slug == "new-reminder":
            title = encode_html(self.content.title or (self.content.description or self.content.body))
            body = _("Reminder about %(title)s") % {"title": title}
        elif self.inappnotification_type.slug == "new-todo":
            body = _("<b>%(user)s</b> added a new todo %(todo)s") % {
                "user": self.safe_user_name,
                "todo": encode_html(self.content.title),
            }
        elif self.inappnotification_type.slug == "todo":
            body = _("<b>%(user)s</b> updated %(todo)s") % {
                "user": self.safe_user_name,
                "todo": encode_html(self.content.title),
            }
        elif self.inappnotification_type.slug == "new-todolist":
            body = _("<b>%(user)s</b> wants to collaborate with you for %(folder)s") % {
                "user": self.safe_user_name,
                "folder": encode_html(self.content.name),
            }
        elif self.inappnotification_type.slug == "todo-assigned":
            body = _("<b>%(user)s</b> assigned you a task %(task)s") % {
                "user": self.safe_user_name,
                "task": encode_html(self.content.title),
            }
        elif self.inappnotification_type.slug == "forgot-start-day":
            body = _('Have you forgotten to take "Start-Day" action?')
        elif self.inappnotification_type.slug == "create-todo-tasks":
            body = _("It's time to add some to-do tasks and get productive!")
        elif self.inappnotification_type.slug == "forgot-end-day":
            body = _('Have you forgotten to take "End-Day" action?')
        elif self.inappnotification_type.slug == "pending-tasks-complete":
            body = _("You have pending tasks to complete today")
        elif self.inappnotification_type.slug == "congrats-end-day":
            body = _("Good Job! You've achieved plenty today :)")
        elif self.inappnotification_type.slug == "member-status-update":
            body = _("<b>%(user)s</b> changed his availability to %(status)s") % {
                "user": self.safe_user_name,
                "status": _(encode_html(self.content.availability_status)),
            }
        elif self.inappnotification_type.slug == "start-day":
            body = _("<b>%(user)s</b> started his work day with %(task)s tasks") % {
                "user": self.safe_user_name,
                "task": str(self.content.total_tasks),
            }
        elif self.inappnotification_type.slug == "end-day":
            if self.content and self.content.all_tasks_uids:
                elapsed_time = ToDo.all_objects.filter(uid__in=self.content.all_tasks_uids).aggregate(
                    Sum("elapsed_time")
                )["elapsed_time__sum"]
            else:
                elapsed_time = 0
            body = _(
                "<b>%(user)s</b> worked %(hour)s hours today and completed %(task)s tasks in %(elapsed)s hours"
            ) % {
                "user": self.safe_user_name,
                "hour": self.content.working_hours,
                "task": str(self.content.total_tasks),
                "elapsed": "{:0.2f}".format(elapsed_time) if elapsed_time else 0,
            }
        elif self.inappnotification_type.slug == BONUS_REWARD_SLUG:
            body = _("%(manager)s rewarded you %(reward)s points. '%(body)s'") % {
                "manager": self.safe_user_name,
                "reward": self.content.reward_value,
                "body": self.content.description,
            }
        elif self.inappnotification_type.slug == "project-status-update":
            body = _("<b>%(project)s</b> status updated to %(status)s by <b>%(user)s</b>") % {
                "user": self.safe_user_name,
                "project": encode_html(self.content.name),
                "status": self.content.Status.to_slug(self.content.status),
            }
        elif self.inappnotification_type.slug == "new-table-item":
            body = _("<b>%(title)s</b>: You have a pending action: <b>%(action)s</b>") % {
                "title": encode_html(self.content.app.title),
                "action": self.content.action["name"],
            }
        elif self.inappnotification_type.slug == "photo-flagged":
            try:
                reporter_name = self.safe_user_name
                location_name = getattr(self.content, "location", None).name if getattr(self.content, "location", None) else ""
                reason = getattr(self.content, "reason", "")
                photo_id = getattr(self.content, "content_uid", None)
                network_id = self.network.uid if self.network else None

                body = _("<b>%(user)s</b> reported a photo at <b>%(location)s</b>. Reason: %(reason)s. [Photo ID: %(photo_id)s]") % {
                    "user": reporter_name,
                    "location": encode_html(location_name),
                    "reason": encode_html(reason),
                    "photo_id": photo_id,
                    "network_id": network_id or ""
                }
            except Exception:
                body = _("A photo was flagged for review.")
        elif self.inappnotification_type.slug == "business-claim-request":
            try:
                requester_name = self.safe_user_name
                location_name = getattr(self.content, "name", "")
                body = _("<b>%(user)s</b> has requested to claim the business <b>%(location)s</b>.") % {
                    "user": requester_name,
                    "location": encode_html(location_name),
                }
            except Exception:
                body = _("A business claim request was submitted.")

        elif self.inappnotification_type.slug == "business-claim-approved":
            try:
                approver_name = self.safe_user_name
                location_name = getattr(self.content, "name", "")
                body = _("<b>%(user)s</b> has approved your claim request for <b>%(location)s</b>.") % {
                    "user": approver_name,
                    "location": encode_html(location_name),
                }
            except Exception:
                body = _("Your business claim request was approved.")

        elif self.inappnotification_type.slug == "business-unclaimed":
            try:
                unclaimer_name = self.safe_user_name
                location_name = getattr(self.content, "name", "")
                body = _("<b>%(user)s</b> has unclaimed the business <b>%(location)s</b>.") % {
                    "user": unclaimer_name,
                    "location": encode_html(location_name),
                }
            except Exception:
                body = _("A business was unclaimed.")
        
        elif self.inappnotification_type.slug == "business-claim-rejected":
            try:
                unclaimer_name = self.safe_user_name
                location_name = getattr(self.content, "name", "")
                body = _("<b>%(user)s</b> has rejected the business <b>%(location)s</b>.") % {
                    "user": unclaimer_name,
                    "location": encode_html(location_name),
                }
            except Exception:
                body = _("A business request is rejected.")

        return body

    @property
    @cached
    def safe_body(self):
        body = self.generate_body()
        body = body.replace("<b>", "").replace("</b>", "")
        return decode_html(body)

    @property
    def safe_title(self):
        title = self.title
        title = title.replace("<b>", "").replace("</b>", "")
        return decode_html(title)

    @property
    @cached
    def safe_user_name(self):
        return self.user.profile.get_full_name

    @cached
    def get_safe_user_name(self, user):
        return user.profile.get_full_name

    def clean(self):
        if not self.content_type.model_class().objects.filter(uid=self.content_uid).exists():
            from django.core.exceptions import ValidationError

            raise ValidationError(_("ContentUid does not exist for the given content type."))

    @property
    @cached
    def get_network(self):
        from networks.models import Network

        network = getattr(self.content, "network", None)
        if not network:
            if getattr(self.content, "content", None):
                network = getattr(self.content.content, "network", None)

        if network and isinstance(network, Network):
            return network
        return None

    @property
    @cached
    def get_channel(self):
        from networks.models import Channel

        channel = getattr(self.content, "channel", None)
        if not channel:
            if getattr(self.content, "content", None):
                channel = getattr(self.content.content, "channel", None)

        if channel and isinstance(channel, Channel):
            return channel
        return None

    def save(self, *args, **kwargs):
        import uuid
        from networks.models import Member

        # set image
        if self.content and not self.image:
            upload = self.get_image
            if upload:
                self.image = upload
        if self.content:
            if not self.content_privacy:
                self.content_privacy = getattr(self.content, "content_privacy", None)
            if not self.custom_privacy:
                self.custom_privacy = getattr(self.content, "custom_privacy", None)
            self.role_details = getattr(self.content, "role_details", None)

            if getattr(self.content, "content", None):
                if not self.content_privacy:
                    self.content_privacy = getattr(self.content.content, "content_privacy", None)
                if not self.role_details:
                    self.role_details = getattr(self.content.content, "role_details", None)
                if not self.custom_privacy:
                    self.custom_privacy = getattr(self.content.content, "custom_privacy", None)
                if not self.channel:
                    self.channel = getattr(self.content.content, "channel", None)
            if getattr(self.content, "post", None):
                if not self.content_privacy:
                    self.content_privacy = getattr(self.content.post, "content_privacy", None)
                if not self.role_details:
                    self.role_details = getattr(self.content.post, "role_details", None)
                if not self.custom_privacy:
                    self.custom_privacy = getattr(self.content.post, "custom_privacy", None)
                if not self.channel:
                    self.channel = getattr(self.content.post, "channel", None)
            if getattr(self.content, "folder", None):
                if not self.content_privacy:
                    self.content_privacy = getattr(self.content.folder, "content_privacy", None)
                if not self.role_details:
                    self.role_details = getattr(self.content.folder, "role_details", None)
                if not self.custom_privacy:
                    self.custom_privacy = getattr(self.content.folder, "custom_privacy", None)
                if not self.channel:
                    self.channel = getattr(self.content.folder, "channel", None)
            if getattr(self.content, "product", None):
                if not self.content_privacy:
                    self.content_privacy = getattr(self.content.product, "content_privacy", None)
                if not self.role_details:
                    self.role_details = getattr(self.content.product, "role_details", None)
                if not self.custom_privacy:
                    self.custom_privacy = getattr(self.content.product, "custom_privacy", None)
                if not self.channel:
                    self.channel = getattr(self.content.product, "channel", None)
            if getattr(self.content, "project", None):
                if not self.content_privacy:
                    self.content_privacy = getattr(self.content.project, "content_privacy", None)
                if not self.role_details:
                    self.role_details = getattr(self.content.project, "role_details", None)
                if not self.custom_privacy:
                    self.custom_privacy = getattr(self.content.project, "custom_privacy", None)
                if not self.channel:
                    self.channel = getattr(self.content.project, "channel", None)
            if Member.objects.filter(network=self.network, user=self.user).exists():
                member = Member.objects.filter(network=self.network, user=self.user).first()
                if member.role and member.role.slug == "external":
                    self.external_notification = True
                if not self.role_details:
                    self.role_details = member.role_details

        # set point
        if not self.point:
            self.point = self.get_point

        if not self.network:
            self.network = self.get_network

        if not self.channel:
            self.channel = self.get_channel
        # set action url
        if self.content and not self.follow_url:
            self.follow_url = self.get_follow_url()

        # set title and body
        if self.inappnotification_type:
            self.title = self.generate_title
            self.body = self.generate_body()

        self.uid = uuid.uuid4() if not self.uid else self.uid
        super(InAppNotifications, self).save(*args, **kwargs)

    def prepare_notification_payload(self, device):
        from networks.models import Member
        from posts.models import Post
        """Prepare payload for an offer purchase"""
        URL_SCHEMA = "otspeerbie://%(intent)s/%(data)s"
        try:
            locale = device.user.profile.get_default_locale
            translation.activate(locale)
        except Exception as e:
            print("Locale Exception-----------", e)

        # collapse_key = content.follow_url.replace('/', '_') if content.follow_url else ''
        collapse_key = None
        body = BeautifulSoup(self.generate_body()).text
        title = self.network.formatted_name if self.network else "Contacts"
        if self.network:
            intent = "networks/%s" % str(self.network.uid)
        else:
            intent = "contacts/"
        intent = intent + self.follow_url if self.follow_url else ""
        intent = intent.replace("//", "/")
        member_id = (
            self.get_content_property("member_id") or self.content_uid
            if isinstance(self.content, Member)
            else None
        )
        category = self.content.__class__.__name__.lower()
        if isinstance(self.content, Post):
            category = Post.Types.to_slug(self.content.type)
        elif "like" in self.inappnotification_type.slug:
            category = "like"
        elif "member-request" in self.inappnotification_type.slug:
            category = self.inappnotification_type.slug

        payload = {
            "url": URL_SCHEMA % {"intent": intent, "data": str(self.uid)},
            "message_title": title,
            "message_body": body,
            "uid": str(self.uid),
            "network_id": str(self.network_id),
            "type": self.network.get_network_type if self.network else None,
            "category": category,
            "channel_id": self.get_content_property("channel_id")
            or self.get_content_property("channel_id"),
            "location_id": self.get_content_property("location_id"),
            "post_id": self.get_content_property("post_uid"),
            "member_id": str(member_id) if member_id else None,
            "collection_id": self.collection_id,
            "username": self.user.username,
            "slug": self.inappnotification_type.slug,
        }
        if getattr(self, "content", None):
            payload["contentType"] = self.content.__class__.__name__
            payload["contentUid"] = str(self.content.pk)

            if self.content_type.model == "issue":
                payload["contentType"] = (
                    "ToDo"
                    if ToDo.objects.filter(uid=self.content_uid).exists()
                    else "Issue"
                )
                payload["contentUid"] = str(self.content_uid)
            if self.content_type.model == "folder":
                payload["contentType"] = (
                    "ToDoList"
                    if ToDoList.objects.filter(uid=self.content_uid).exists()
                    else "Folder"
                )
                payload["contentUid"] = str(self.content_uid)

            if self.content_type.model == "useractivitylog":
                payload["contentType"] = "Post"
                payload["contentUid"] = str(self.content.post_id)

            if self.content.__class__.__name__ == "Comment":
                if getattr(self.content, "content", None) and isinstance(
                    self.content.content, Post
                ):
                    payload["contentType"] = "Post"
                    payload["contentUid"] = str(self.content.content_uid)
                    payload["comment_id"] = str(self.content_uid)
                elif (
                    getattr(self.content, "content", None)
                    and self.content.content_type.model == "issue"
                ):
                    payload["contentType"] = (
                        "ToDo"
                        if ToDo.objects.filter(uid=self.content.content_uid).exists()
                        else "Issue"
                    )
                    payload["contentUid"] = str(self.content.content_uid)
                    payload["comment_id"] = str(self.content_uid)
                elif (
                    getattr(self.content, "content", None)
                    and self.content.content_type.model == "folder"
                ):

                    payload["contentType"] = (
                        "ToDoList"
                        if ToDoList.objects.filter(
                            uid=self.content.content_uid
                        ).exists()
                        else "Folder"
                    )
                    payload["contentUid"] = str(self.content.content_uid)
                    payload["comment_id"] = str(self.content_uid)
                payload["parentCommentUid"] = (
                    str(self.content.get_parent().uid)
                    if getattr(self.content, "get_parent", None)
                    else None
                )
            if self.inappnotification_type.slug in [
                "forgot-end-day",
                "forgot-start-day",
            ]:
                payload["contentType"] = "StatusUpdate"
            if self.inappnotification_type.slug in [
                "pending-tasks-complete",
                "create-todo-tasks",
                "congrats-end-day",
            ]:
                payload["contentType"] = "TaskUpdate"
            payload["slug"] = self.inappnotification_type.slug

        return payload


class UserNotification(models.Model):
    class MutePeriod(CustomEnum):
        THIRTY_MINUTES = 0
        ONE_HOUR = 1
        TWO_HOUR = 2
        FOUR_HOUR = 3
        TODAY = 4
        THIS_WEEK = 5
        ALL_THE_TIME = 6

    class NotificationMethod(CustomEnum):
        PHONE = 0
        EMAIL = 1

    class NotificationType(CustomEnum):
        ALL = 0
        ONLY_ME = 1
        NONE = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="user_notification", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    contact = models.ForeignKey("users.ContactInformation", null=True, blank=True, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    mute_period = models.PositiveSmallIntegerField(null=True, blank=True, choices=MutePeriod.as_user_friendly())
    mute_from = models.DateTimeField(null=True, blank=True)
    mute_to = models.DateTimeField(null=True, blank=True)
    mute = models.BooleanField(default=False)
    daily_digest = models.BooleanField(default=False)
    muted_user = models.ForeignKey(User, related_name="muted_user", null=True, blank=True, on_delete=models.CASCADE)
    content_type = models.ForeignKey(ContentType, blank=True, null=True, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")
    notification_method = ArrayField(models.CharField(max_length=50), null=True, blank=True)
    notification_type = models.PositiveSmallIntegerField(
        default=0, null=True, blank=True, choices=NotificationType.as_user_friendly()
    )
    mute_items = models.CharField(max_length=200, null=True, blank=True)

    @property
    def is_muted(self):
        if self.mute:
            return True
        today = datetime.now()
        if self.mute_period == self.MutePeriod.ALL_THE_TIME.value:
            return True
        elif self.mute_period == self.MutePeriod.THIRTY_MINUTES.value:
            return today <= self.mute_from + timedelta(minutes=30)
        elif self.mute_period == self.MutePeriod.ONE_HOUR.value:
            return today <= self.mute_from + timedelta(hours=1)
        elif self.mute_period == self.MutePeriod.TWO_HOUR.value:
            return today <= self.mute_from + timedelta(hours=2)
        elif self.mute_period == self.MutePeriod.FOUR_HOUR.value:
            return today <= self.mute_from + timedelta(hours=4)
        elif self.mute_period == self.MutePeriod.TODAY.value:
            return today.date() == self.mute_from.date()
        elif self.mute_period == self.MutePeriod.THIS_WEEK.value:
            return today.date() <= self.mute_from.date() + timedelta(days=(6 - self.mute_from.date().weekday()))

    # def __str__(self):
    #     return self.user.username

    @property
    def get_notification_type(self):
        return self.NotificationType.to_slug(self.notification_type) if self.notification_type else None

    @property
    def get_content_serializer(self):
        return self.content.serialized_data if self.content else None


class UserNetworkNotificationSetting(models.Model):
    class MutePeriod(CustomEnum):
        THIRTY_MINUTES = 0
        ONE_HOUR = 1
        TWO_HOUR = 2
        FOUR_HOUR = 3
        TODAY = 4
        THIS_WEEK = 5
        ALL_THE_TIME = 6

    class NotificationType(CustomEnum):
        ALL = 0
        ONLY_ME = 1
        NONE = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="user_network_notifications", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    mute_period = models.PositiveSmallIntegerField(null=True, blank=True, choices=MutePeriod.as_user_friendly())
    mute_from = models.DateTimeField(null=True, blank=True)
    notification_type = models.PositiveSmallIntegerField(
        default=0, null=True, blank=True, choices=NotificationType.as_user_friendly()
    )

    @property
    def is_muted(self):
        today = datetime.now()
        if self.mute_period == self.MutePeriod.ALL_THE_TIME.value:
            return True
        elif self.mute_period == self.MutePeriod.THIRTY_MINUTES.value:
            return today <= self.mute_from + timedelta(minutes=30)
        elif self.mute_period == self.MutePeriod.ONE_HOUR.value:
            return today <= self.mute_from + timedelta(hours=1)
        elif self.mute_period == self.MutePeriod.TWO_HOUR.value:
            return today <= self.mute_from + timedelta(hours=2)
        elif self.mute_period == self.MutePeriod.FOUR_HOUR.value:
            return today <= self.mute_from + timedelta(hours=4)
        elif self.mute_period == self.MutePeriod.TODAY.value:
            return today.date() == self.mute_from.date()
        elif self.mute_period == self.MutePeriod.THIS_WEEK.value:
            return today.date() <= self.mute_from.date() + timedelta(days=(6 - self.mute_from.date().weekday()))


class UserContentNotification(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="user_content_notifications", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    content_type = models.ForeignKey(ContentType, blank=True, null=True, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")

    # @property
    # def is_muted(self):
    #     today = datetime.now()
    #     if self.mute_period == self.MutePeriod.ALL_THE_TIME.value:
    #         return True
    #     elif self.mute_period == self.MutePeriod.THIRTY_MINUTES.value:
    #         return today <= self.mute_from + timedelta(minutes=30)
    #     elif self.mute_period == self.MutePeriod.ONE_HOUR.value:
    #         return today <= self.mute_from + timedelta(hours=1)
    #     elif self.mute_period == self.MutePeriod.TWO_HOUR.value:
    #         return today <= self.mute_from + timedelta(hours=2)
    #     elif self.mute_period == self.MutePeriod.FOUR_HOUR.value:
    #         return today <= self.mute_from + timedelta(hours=4)
    #     elif self.mute_period == self.MutePeriod.FOUR_HOUR.value:
    #         return today.date() == self.mute_from.date
    #     elif self.mute_period == self.MutePeriod.THIS_WEEK.value:
    #         today.date() <= self.mute_from.date() + timedelta(days=(6 - self.mute_from.date().weekday()))


class InAppNotificationReport(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device = models.ForeignKey("devices.Device", related_name="report_device", on_delete=models.CASCADE)
    notification = models.ForeignKey(InAppNotifications, related_name="report_notification", on_delete=models.CASCADE)
    message_id = models.CharField(null=True, blank=True, max_length=50)
    status_message = models.CharField(null=True, blank=True, max_length=50)
    multicast_id = models.CharField(null=True, blank=True, max_length=500)

    def __str__(self):
        return "%(notification)s - %(user)s" % {
            "notification": self.notification.title,
            "user": self.device.user.get_full_name() if self.device and self.device.user else None,
        }


class UsersInAppNotification(models.Model):
    """
    For keeping relation between notification and user for easy quering of Inappnotifictions
    """

    user = models.ForeignKey(User, related_name="notification_data", on_delete=models.CASCADE)
    notification = models.ForeignKey(InAppNotifications, related_name="user_notifications", on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return "%(notification)s - %(user)s" % {
            "notification": self.notification.title,
            "user": self.user.get_full_name() if self.user else None,
        }


def create_notifications(sender, instance, created, raw, **kwargs):
    from devices.tasks import send_notifications, send_reminders
    import pika
    from django.conf import settings
    from utils.brain_helper import publish_notification
    from notifications.serializers import InAppNotificationSerializer

    if created:
        if instance.inappnotification_type.phone_notifications:
            if instance.inappnotification_type.slug == "new-reminder":
                send_reminders.delay(str(instance.uid))
            else:
                send_notifications.delay(str(instance.uid))

        # Pushing notification to clients for updating the list
        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()

        body = json.dumps(
            {
                "type": "noti-create",
                "notificationType": instance.inappnotification_type.type,
                "notificationId": str(instance.uid),
                "networkId": str(instance.network_id),
            }
        )
        channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
        channel.basic_publish(exchange="", routing_key="socketio-queue", body=body)

        connection.close()
        if instance.inappnotification_type.slug in ["new-reminder", "comment-mention", "todo-assigned", "comment-reply"]:
            # Push notifications to peerbie brain channel
            users = []
            if instance.inappnotification_type.slug in ["todo-assigned"]:
                users.append(instance.content.assignee)
            elif instance.inappnotification_type.slug in ["new-reminder"]:
                users.append(instance.content.user)
            elif instance.inappnotification_type.slug in ["comment-mention"]:
                for user in instance.content.mentioned_users.all():
                    users.append(user)
            elif instance.inappnotification_type.slug in ["comment-reply"]:
                if instance.content.parent:
                    user = instance.content.parent.user
                else:
                    user = instance.content.content.user
                users.append(user)
            if users:
                for user in users:
                    notification = InAppNotificationSerializer(instance).data
                    exclude_list = ['Good Morning! My todays tasks are:', 'Task completed:', 'Good Bye! I worked']
                    if user.id != notification['user']['userId'] and not any(exclude in notification['body'] for exclude in exclude_list):
                        data = json.dumps(notification)
                        publish_notification(user.id, str(instance.network_id),data)



post_save.connect(
    create_notifications,
    sender=InAppNotifications,
    dispatch_uid="notifications.models.create_notifications",
)