# import json
# import logging
import uuid
from decimal import Decimal
from datetime import datetime, timedelta

from django.db.models.signals import pre_delete
from django.dispatch import receiver
from django.utils.translation import ugettext as _

from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from utils.datastructures import SortedDict
from utils.cache.mixins import CacheableMixin


# from django.db import connection, transaction

from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.conf import settings
from django.db.models import QuerySet

# from cache.utils import cached
from uploads.models import Upload, GalleryItem

# from merchants.models import Location
from networks.models import Member, Network, Channel
from network_settings.models import Location
from users.models import ContactInformation

# from questions.models import Question
# from api.interfaces import ISerializable
# from cache.mixins import CacheableMixin
from utils.datastructures import CustomEnum

# from utils import bitly
# from cache.utils import delete
from users.models import Profile
from notifications.models import InAppNotifications, InAppNotificationType
from posts.models import Post
from issues.models import Issue, Customer, ToDo
from manageable_apps.models import TableItem

# from search.utils.postgresql import generate_tsquery
# from signals import generic_deleted

from .forms import (
    CommentForm,
    RatingForm,
    FlagForm,
    PurchaseForm,
    VoucherForm,
    RSVPForm,
)

# DEFAULT_VOUCHER_REFUND_DAYS = getattr(settings, 'PAYMENTS_DEFAULT_VOUCHER_REFUND_DAYS')

POST_SORTING_TIMEFRAME_REF = getattr(settings, "POST_SORTING_TIMEFRAME_REF", 24)
POST_SORTING_LIKE_COUNT = getattr(settings, "POST_SORTING_LIKE_COUNT", 5)
POST_SORTING_COMMENT_COUNT = getattr(settings, "POST_SORTING_COMMENT_COUNT", 2)


#
# Exceptions thrown by this module
#


class ConfigurationError(Exception):
    pass


class ValidationError(Exception):
    """Encapsulates the form's errors dictionary in a exception for reuse by
    the calling code"""

    def __init__(self, errors):
        self.errors = errors
        super(ValidationError, self).__init__()


#
# The models
#


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class GenericBase(models.Model):
    """Base class for all other elements that can be applied to any object"""

    # Default options
    __sort_options__ = {"created": "created", "created_desc": "-created"}

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    # content relationship
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")

    # user relationship
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    def save(self, *args, **kwargs):
        if self.content:
            ctype = ContentType.objects.get_for_model(Post)
            time_frame = datetime.now() - timedelta(hours=POST_SORTING_TIMEFRAME_REF)
            if isinstance(self.content, Post):
                self.post = self.content
                self.post.delete_from_cache()
                if (
                    Like.objects.filter(
                        content_uid=self.content.uid,
                        content_type=ctype,
                        created__gt=time_frame,
                    ).count()
                    >= POST_SORTING_LIKE_COUNT
                ) or (
                    Comment.objects.filter(
                        content_uid=self.content.uid,
                        content_type=ctype,
                        created__gt=time_frame,
                    ).count()
                    >= POST_SORTING_COMMENT_COUNT
                ):
                    self.content.save()
                self.post.update_related_counts
                self.post.save(update_visible_users=False)
            if hasattr(self.content, "content") and isinstance(
                self.content.content, Post
            ):
                self.post = self.content.content
                self.post.delete_from_cache()
                if (
                    Like.objects.filter(
                        content_uid=self.content.content.uid,
                        content_type=ctype,
                        created__gt=time_frame,
                    ).count()
                    >= POST_SORTING_LIKE_COUNT
                ) or (
                    Comment.objects.filter(
                        content_uid=self.content.content.uid,
                        content_type=ctype,
                        created__gt=time_frame,
                    ).count()
                    >= POST_SORTING_COMMENT_COUNT
                ):
                    self.content.content.save()
                self.post.update_related_counts
                self.post.save()

            if not self.network and hasattr(self.content, "network"):
                self.network = self.content.network
        super(GenericBase, self).save(*args, **kwargs)

    @classmethod
    def get_supported_types(cls):
        """Returns a dictionary with the supported Models, where the keys
        are the model name as defined in the ContentType objects"""
        model_classes = getattr(cls, "__supported_types__", [])

        # make sure the member is defined in the subclass
        if not model_classes:
            raise ConfigurationError(
                "Subclasses of GenericBase must specify \
                    a __supported_types__ member."
            )

        # generate the dictionary
        result = {}
        for klass in model_classes:
            try:
                content_type = ContentType.objects.get_for_model(klass)
            except ContentType.DoesNotExist:
                raise ConfigurationError(
                    "Elements listed in the \
                        __supported_types__ member must be registered models."
                )

            result[content_type.model] = klass

        return result

    @classmethod
    def get_sort_options(cls):
        """Returns the dictionary defined in the subclass as
        __sort_options__.
        """
        return getattr(cls, "__sort_options__", {})

    @classmethod
    def form_for_fields(cls):
        """If a form is defined in the __form_for_fields__ member, return it.
        Returns None otherwise"""
        return getattr(cls, "__form_for_fields__", None)

    @classmethod
    def for_content(cls, content=None):
        if content:
            content_type = ContentType.objects.get_for_model(content)
            return cls.objects.filter(content_type=content_type, content_uid=content.pk)
        return cls.objects.none()

    @classmethod
    def for_model(cls, model):
        content_type = ContentType.objects.get_for_model(model)
        return cls.objects.filter(content_type=content_type)

    @classmethod
    def for_user(cls, user):
        if cls == Voucher:
            return cls.objects.filter(
                (Q(gift_flag=False) & Q(user=user)) | Q(gift_user=user)
            ).select_related()
        return cls.objects.filter(user=user).select_related()

    # @classmethod
    # def voucher_for_user(cls, user):
    #     return cls.objects.filter(user=user).select_related()

    @classmethod
    def create(cls, user, content, fields_data={}, welcomed_user=None):
        """Generic method for creating objects in subclasses. Simplifies
        fetching the linked content's content type, etc.

        Parameters:
            - user
            - content
            - keyword arguments: each should match a member in the subclass.
        """

        # set the basic fields
        generic = cls()
        generic.content = content
        generic.user = user

        if welcomed_user is not None:
            generic.welcomed_user = welcomed_user

        # process the rest of the fields using a form, or ignore
        form_class = cls.form_for_fields()
        if form_class:
            form = form_class(fields_data)
            if form.is_valid():
                generic = form.save(generic, commit=False)
            else:
                raise ValidationError(form.errors)

        # save and return the newly created object
        generic.save()
        return generic

    def create_inappnotifications(self, inappnotification_type, user=None):
        """Creates the message for the given messagestype."""
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content_type=self.content_type,
            content_uid=self.content_uid,
            user=user,
        )
        msg.save()

        return msg

    # @property
    # def get_full_name(self):
    #     username = self.user.profile.get_full_name
    #     return username.strip()

    @property
    def member(self):
        return Member.objects.filter(user=self.user, network=self.network).first()

    @property
    # @cached
    def summarized(self):
        # No need of 'user' if the it is voucher since it will be
        # over written from voucher summarized
        summary = {
            # content information
            "contentType": self.content_type.model,
            "contentUid": self.content_uid,
            self.content_type.model: self.content.get_api_uri(),
            # generic's info
            "uid": self.pk,
            "created": self.created,
            "resourceUri": self.get_api_uri(),
        }

        if type(self) not in [Voucher, Purchase, RSVP]:
            user = Profile.objects.get(
                user=self.user
            ).simplified_basic  # simplified_account_override
            member = (
                Member.objects.filter(user=self.user, network=self.network)
                .values("formatted_role", "uid", "primary_role")
                .first()
            )
            if member:
                user["formattedRole"] = member["formatted_role"]
                user["memberId"] = member["uid"]
                user["primaryRole"] = member["primary_role"]
            summary["user"] = user
        if getattr(self, "attachment_details", None):
            summary["attachmentDetails"] = self.attachment_details
        if getattr(self, "parent", None):
            summary["parent"] = True
            summary["parentUsername"] = self.parent.get_full_name
            summary["parentComment"] = self.parent.summarized
        if getattr(self, "children", None):
            summary["childrenCount"] = self.children.count()

        return summary

    def my_relations(self, user):
        return {
            "like": self.likes.filter(user=user).values("uid").first()["uid"]
            if self.likes.filter(user=user).exists()
            else None,
            "flag": self.flags.filter(user=user).values("uid").first()["uid"]
            if self.flags.filter(user=user).exists()
            else None,
        }

    # @property
    # def simplified(self):
    #     summary = self.summarized
    #     return summary

    # def summarized_with_simplified_user(self, content=True, network=None):
    #     "Comment object customized for post comment list"
    #     summary = {
    #         'uid': self.pk,
    #         'created': self.created,
    #         # 'resourceUri': self.get_api_uri(),
    #         'username': self.get_full_name,
    #     }
    #     user = Profile.objects.get(user=self.user).summarized_with_image_list_view
    #     summary['user'] = user
    #     if isinstance(self, Comment):
    #         summary.update({
    #             'text': self.text,
    #             'likeCount': self.likes.count(),
    #             'hashtags': self.get_tags,
    #             'mentioned_users': self.get_mentioned_users,
    #         })
    #     elif isinstance(self, Like):
    #         summary.update({'type': 'like'})
    #     if network:
    #         member = Member.objects.filter(
    #             network=network, user=self.user).values('uid', 'formatted_role', 'primary_role')
    #         if member:
    #             summary['user']['formattedRole'] = member[0]['formatted_role']
    #             summary['user']['memberId'] = member[0]['uid']
    #             summary['user']['primaryRole'] = member[0]['primary_role']
    #     if getattr(self, 'attachment_details', None):
    #         summary['attachmentDetails'] = self.attachment_details
    #     if getattr(self, 'parent', None):
    #         summary['parent'] = True
    #         summary['parentUsername'] = self.parent.get_full_name
    #         summary['parentComment'] = self.parent.summarized
    #     if getattr(self, 'children', None):
    #         summary['childrenCount'] = self.children.count()

    #     return summary

    # def simplified_for_user_post_comment(self, user):
    #     summary = self.summarized_with_simplified_user(content=False, network=self.network)
    #     summary['likeCount'] = self.likes.count()
    #     summary['myRelations'] = {"like": self.likes.filter(user=user)[0].uid
    #                               if self.likes.filter(user=user).exists() else None,
    #                               "flag": self.flags.filter(user=user)[0].uid
    #                               if self.flags.filter(user=user).exists() else None,
    #                               }
    #     return summary

    # def simplified_for_user(self, user, modified_content=False):
    #     # Fetch data associated with the user
    #     # queryset = self.content_type.model_class().objects.all().annotate_for_user(user)
    #     # content = queryset.get(pk=self.content_uid)

    #     # If there's no content we are stuffed anyways
    #     summary = self.summarized
    #     if isinstance(self, Comment):
    #         summary['likeCount'] = self.likes.count()
    #         summary['likesCount'] = Like.summary_count_for_user(self, user)
    #         summary['myRelations'] = {"like": self.likes.filter(user=user)[0].uid
    #                                   if self.likes.filter(user=user).exists() else None
    #                                   }

    #     return summary

    # @models.permalink
    # def get_api_uri(self):
    #     """Creates a URI by using the detail view specified in the subclass"""

    #     # get the view name from the subclass
    #     view_name = getattr(self.__class__, '__detail_view_name__', None)
    #     if not view_name:
    #         raise ConfigurationError('Subclass must define __detail_view_name__')

    #     return (view_name, (), {
    #         'pk': self.uid,
    #         'username': self.user.username,
    #     })

    class Meta:
        abstract = True
        ordering = ("-created",)
        get_latest_by = "created"

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(GenericBase, self).delete(*args, **kwargs)


class Rating(GenericBase, CacheableMixin):
    __supported_types__ = Location
    __detail_view_name__ = "user-ratings-detail"
    __form_for_fields__ = RatingForm

    rating = models.PositiveSmallIntegerField(
        choices=(
            (1, "*"),
            (2, "**"),
            (3, "***"),
            (4, "****"),
            (5, "*****"),
        )
    )
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    @property
    def serialized_data(self):
        from generic.serializers import RatingSerializer

        return RatingSerializer(instance=self).data

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")


class CommentQuerySet(QuerySet):
    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""

        # If the string is empty, then do nothing
        if not string:
            return self

        # bits = generate_tsquery(string)

        posts = self.extra(
            tables=["posts_post"],
            where=[
                "generic_comment.content_uid = posts_post.uid",
                "((generic_comment.text ilike %s) OR\
                posts_post.title ilike %s) OR \
                posts_post.body ilike %s))",
            ],
            params=["%" + string + "%", "%" + string + "%", "%" + string + "%"],
        )
        comments = [e.uid for e in posts]
        return Comment.objects.filter(uid__in=comments)

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        comment_ct = ContentType.objects.get_for_model(Comment)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_like",
                        "select uid from generic_like where \
                            generic_like.content_uid=generic_comment.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1",
                    ),
                    (
                        "rel_flagged",
                        "select uid from generic_flag where \
                            generic_flag.content_uid=generic_comment.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1",
                    ),
                ]
            ),
            select_params=(comment_ct.pk, user.pk, comment_ct.pk, user.pk),
        )


class Comment(GenericBase, CacheableMixin):
    __supported_types__ = (
        Location,
        Post,
        GalleryItem,
        Issue,
        Customer,
        ToDo,
        TableItem,
    )
    __detail_view_name__ = "user-comments-detail"
    __form_for_fields__ = CommentForm

    objects = BaseManager.from_queryset(CommentQuerySet)()

    text = models.TextField(null=True, blank=True)
    parent = models.ForeignKey(
        "Comment", null=True, blank=True, on_delete=models.CASCADE
    )
    attachments = models.ManyToManyField(
        "uploads.Upload",
        related_name="attached_to_comment",
        through="CommentAttachment",
    )
    tags = models.ManyToManyField(
        "hashtags.HashTag", related_name="tags_comments", blank=True
    )
    mentioned_users = models.ManyToManyField(
        User, related_name="comment_mentioned_users", blank=True
    )
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    post = models.ForeignKey(
        "posts.Post", null=True, blank=True, on_delete=models.CASCADE
    )
    visited_users = models.ManyToManyField(
        User, blank=True, related_name="comment_seen_users"
    )
    auto_generated = models.BooleanField(default=False)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.text

    @property
    def likes(self):
        return Like.for_content(self)

    @property
    def flags(self):
        return Flag.for_content(self)

    @property
    def serialized_data(self):
        from generic.serializers import CommentSerializer

        return CommentSerializer(instance=self).data

    @property
    def attachment_type(self):
        if self.attachments.exists():
            return CommentAttachment.AttachmentTypes.to_slug(
                self.attachments.all().first().type
            )
        return None

    @property
    def attachments(self):
        return CommentAttachment.objects.filter(comment=self)

    @property
    def photos(self):
        return Upload.objects.filter(
            id__in=self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).values_list("upload", flat=True)
        )

    # @property
    # def get_image(self):
    #     if self.photos.exists():
    #         return self.photos[0].simplified['thumbnails']['112']
    #     elif self.upload:
    #         return self.upload.simplified['thumbnails']['112']
    #     return None

    @property
    def url_attachments(self):
        return [
            {"url": i["url"], "preview": i["preview"]}
            for i in self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.URL.value, url__isnull=False
            ).values("url", "preview")
        ]

    @property
    def member_attachments(self):
        return (
            self.attachments.filter(type=CommentAttachment.AttachmentTypes.MEMBER.value)
            .first()
            .member.serialized_data
            if self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.MEMBER.value
            ).exists()
            else None
        )

    @property
    def location_attachments(self):
        return (
            [
                self.attachments.filter(
                    type=CommentAttachment.AttachmentTypes.LOCATION.value
                )
                .first()
                .location.serialized_data
            ]
            if self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.LOCATION.value
            ).exists()
            else None
        )

    @property
    def get_gallery_simplified(self):
        return (
            [{"image": i.serialized_data} for i in self.photos] if self.photos else None
        )

    @property
    # @cached
    def doc_attachments(self):
        return (
            [
                self.attachments.filter(
                    type=CommentAttachment.AttachmentTypes.DOC.value
                )
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.DOC.value
            ).exists()
            else None
        )

    @property
    # @cached
    def audio_attachments(self):
        return (
            [
                self.attachments.filter(
                    type=CommentAttachment.AttachmentTypes.AUDIO.value
                )
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.AUDIO.value
            ).exists()
            else None
        )

    @property
    # @cached
    def video_attachments(self):
        return (
            [
                self.attachments.filter(
                    type=CommentAttachment.AttachmentTypes.VIDEO.value
                )
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(
                type=CommentAttachment.AttachmentTypes.VIDEO.value
            ).exists()
            else None
        )

    @property
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response
        if self.photos:
            response["gallery"] = self.get_gallery_simplified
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
        return response if response else None

    def get_children(self, children=[]):
        for child in Comment.objects.filter(parent=self):
            if child.uid not in children:
                children.append(child.uid)
                for n_child in Comment.objects.filter(parent=child):
                    if n_child.uid not in children:
                        children.append(n_child.uid)
                    n_child.get_children(children)
        return children

    # @property
    # def get_parent(self):
    #     if not self.parent:
    #         return self
    #     return self.parent.get_parent

    def get_parent(self, parent=None):
        if not parent:
            parent = self
        if parent.parent:
            parent = parent.get_parent(parent.parent)
        return parent

    @property
    def child(self):
        return Comment.objects.filter(parent=self).first()

    @property
    def children(self):
        return Comment.objects.filter(parent=self)

    def create_inappnotifications(self, inappnotification_type, user=None):
        """Creates the message for the given messagestype."""
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        msg.save()
        return msg


class CommentAttachment(models.Model):
    """Holds extra information about the relationship between an offer and its
    attachments.
    """

    class AttachmentTypes(CustomEnum):
        PHOTO = 0
        URL = 1
        PDF = 2
        LOCATION = 3
        MEMBER = 4
        DOC = 5
        VIDEO = 6
        AUDIO = 7

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE)
    type = models.IntegerField(
        default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly()
    )
    upload = models.ForeignKey(
        "uploads.Upload", null=True, blank=True, on_delete=models.CASCADE
    )
    url = models.URLField(null=True, blank=True)
    pdf = models.FileField(null=True, blank=True)
    preview = models.JSONField(null=True, blank=True)
    location = models.ForeignKey(
        "network_settings.Location", null=True, blank=True, on_delete=models.CASCADE
    )
    member = models.ForeignKey(
        "networks.Member", null=True, blank=True, on_delete=models.CASCADE
    )

    def __str__(self):
        return self.comment.text

    @property
    def serialized_data(self):
        from generic.serializers import CommentAttachmentSerializer

        return CommentAttachmentSerializer(instance=self).data

    # class Meta:
    #     db_table = 'generic_comment_attachments'


class Flag(GenericBase, CacheableMixin):
    __supported_types__ = (
        Location,
        GalleryItem,
        Post,
        Network,
        Member,
        Comment,
        Issue,
        Customer,
    )
    __detail_view_name__ = "user-flags-detail"
    __form_for_fields__ = FlagForm

    reason = models.CharField(max_length=15)
    text = models.CharField(max_length=200, blank=True, null=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    @property
    def serialized_data(self):
        from generic.serializers import FlagSerializer

        return FlagSerializer(instance=self).data

    @classmethod
    def get_reasons(cls):
        return {
            "Comment": {
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Location": {
                "wrongname": _("Incorrect Name"),
                "wrongaddress": _("Incorrect Address"),
                "outofbusiness": _("Out Of Business"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Event": {
                "wrongdate": _("Incorrect Date"),
                "wronglocation": _("Incorrect Location"),
                "wronginfo": _("No such event"),
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "GalleryItem": {
                "inappropriate": _("Inappropriate Image"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Post": {
                "inappropriate": _("Incorrect Post"),
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Issue": {
                "inappropriate": _("Incorrect Post"),
                "other": _("Something Else"),
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
            },
            "Offer": {
                "inappropriate": _("Incorrect Post"),
                "other": _("Something Else"),
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
            },
            "Question": {
                "inappropriate": _("Incorrect Question"),
                "offensive": _("Offensive Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Network": {
                "spam": _("Spam"),
                "offensive": _("Offensive Information"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
            "Member": {
                "imitation": _("Imitating Someone Else"),
                "offensive": _("Offensive Behavior"),
                "inaccurate": _("Inaccurate Information"),
                "spam": _("Spam"),
                "harassment": _("Bullying, threatening or harassing"),
                "violence": _("Violent, pornographic or sexually explicit"),
                "fake": _("Pretending to be someone else"),
                "illegal": _("Illegal"),
                "other": _("Something Else"),
            },
        }

    # @property
    # def message_body(self):
    #     'Creates message body for flag'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.get_full_name + '<b> flagged <b>' + encode_html(
    #             self.content.title or self.content.body) + '</b>'
    #     # elif isinstance(self.content, Event):
    #     #     return '<b>' + self.get_full_name + '</b> flagged <b>' + encode_html(self.content.name) + '</b>'
    #     elif isinstance(self.content, Location):
    #         return '<b>' + self.get_full_name + '</b> flagged <b>' + encode_html(self.content.name) + '</b>'

    # @property
    # def summarized(self):
    #     summarized = super(Flag, self).summarized
    #     summarized.update({
    #         'text': self.text,
    #         'reason': self.reason,
    #     })
    #     return summarized

    # def __str__(self):
    #     return "%s flagged %s" % (self.user.username, unicode(self.content))

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")


class Follow(GenericBase, CacheableMixin):
    __supported_types__ = (Location,)
    __detail_view_name__ = "user-follows-detail"

    # objects = BaseManager.from_queryset(FollowQuerySet)()
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    @property
    def serialized_data(self):
        from generic.serializers import FollowSerializer

        return FollowSerializer(instance=self).data


class PurchaseQuerySet(QuerySet):
    "Adds filters and certains calculations"

    def redemptions(self):
        "Only return redemptions"
        return self.filter(redeemed=True)

    def purchases(self):
        "Only return purchases"
        return self.filter(redeemed=False)

    def sum_revenue(self):
        "Returns the total of all vouchers `total_spent` field"
        result = self.aggregate(total=models.Sum("total_spent"))
        total = result.get("total", None)
        return total if total is not None else 0

    def sum_redemption_amount(self):
        "Returns the total of all vouchers `redemption_amount` field"
        result = self.aggregate(total=models.Sum("redemption_amount"))
        total = result.get("total", None)
        return total if total is not None else 0

    def sum_savings(self):
        "Sum all savings for the vouchers in the queryset"
        result = self.aggregate(total=models.Sum("savings"))
        total = result.get("total", None)
        return total if total is not None else 0

    # def fulltext(self, string):
    #     """Add SQL to do a full-text lookup on the tsvector fields"""
    #     # If the string is empty, then do nothing
    #     if not string:
    #         return self

    #     # bits = generate_tsquery(string)
    #     return self.extra(
    #         tables=['offers_offer', 'merchants_location'],
    #         where=[
    #             'generic_purchase.content_uid = offers_offer.uid',
    #             'offers_offer.location_id = merchants_location.uid',
    #             "((offers_offer.product_name_tsv @@ to_tsquery('simple', %s) OR \
    #             offers_offer.description_tsv @@ to_tsquery('simple', %s)) OR \
    #             (merchants_location.name_tsv @@ to_tsquery('simple', %s) OR \
    #             merchants_location.cluster_name_tsv @@ to_tsquery('simple', %s)))"
    #         ],
    #         params=[bits, bits, bits, bits]
    #     )

    def for_content(self, content):
        content_type = ContentType.objects.get_for_model(content)
        return self.filter(content_type=content_type, content_uid=content.pk)


class Purchase(GenericBase, CacheableMixin):
    """
    Links a user to offers he's purchased. Stores the dollar value of the savings
    over the original price of the object.
    """

    class InStore(CustomEnum):
        NA = 0
        AT_LOCATION = 1
        NOT_LOCATION = 2
        NO_GPS = 3

    __supported_types__ = (Post,)
    __detail_view_name__ = "user-purchases-detail"
    __form_for_fields__ = PurchaseForm

    objects = BaseManager.from_queryset(PurchaseQuerySet)()

    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    savings = models.DecimalField(max_digits=10, decimal_places=2)
    redeemed = models.BooleanField(default=False)
    total_spent = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)
    redemption_amount = models.DecimalField(
        max_digits=10, decimal_places=2, default=0.0
    )
    at_location = models.IntegerField(
        default=0, choices=InStore.as_user_friendly(), verbose_name="At Location"
    )

    @property
    def serialized_data(self):
        from generic.serializers import PurchaseSerializer

        return PurchaseSerializer(instance=self).data

    # @classmethod
    # def total_savings_for_user(cls, user):
    #     """
    #     Returns the total savings for a user
    #     """
    #     return cls.for_user(user).sum_savings()

    # @classmethod
    # def monthly_savings_for_user(cls, user):
    #     """
    #     Returns the savings for user in the last month
    #     """
    #     # Get the month's range
    #     now = datetime.utcnow()
    #     first_day = datetime(now.year, now.month, 1)

    #     if now.month == 12:
    #         next_month = datetime(now.year + 1, 1, 1)
    #     else:
    #         next_month = datetime(now.year, now.month + 1, 1)

    #     # Get the purchases for that time
    #     purchases = cls.for_user(user).filter(created__range=(first_day, next_month))

    #     return purchases.sum_savings()

    # @classmethod
    # def yearly_savings_for_user(cls, user):
    #     now = datetime.utcnow()

    #     first_day = datetime(now.year, 1, 1)
    #     next_year = datetime(now.year + 1, 1, 1)

    #     purchases = cls.for_user(user).filter(created__range=(first_day, next_year))

    #     return purchases.sum_savings()

    # def __str__(self):
    #     return "User %s purchased %s" % (self.user.username, unicode(self.content))

    # @property
    # def message_body(self):
    #     'Creates message body for redeemed'
    #     if isinstance(self.content, Post) and self.redeemed:
    #         return '<b>' + self.get_full_name + '</b> redeemed <b>' + encode_html(
    #             self.content.product_name) + '</b>'

    # @property
    # def summarized(self):
    #     summarized = super(Purchase, self).summarized
    #     summarized.update({
    #         'savings': float(self.savings) if self.savings else self.savings,
    #         'redeemed': self.redeemed,
    #         'totalSpent': float(self.total_spent),
    #     })

    #     return summarized


class VoucherQuerySet(QuerySet):
    "Adds filters and certains calculations"

    def used(self):
        "Only return used vouchers"
        return self.filter(used__lt=datetime.utcnow())

    def available(self):
        "Return only unused vouchers"
        q = Q(used__isnull=True) & Q(expires__gt=datetime.utcnow())
        q &= Q(state=Voucher.States.OK.value)
        return self.filter(q)

    def user_available(self):
        "Return only unused vouchers"
        q = Q(gift_flag=False) & Q(expires__gt=datetime.utcnow())
        q &= Q(state=Voucher.States.OK.value) & Q(used__isnull=True)
        return self.filter(q)

    def expired(self):
        "Return deals with the state set to expired"
        return self.filter(state=Voucher.States.EXPIRED.value)

    def refunded(self):
        "Return deals with the state set to refunded"
        return self.filter(state=Voucher.States.REFUNDED.value)

    def sum_revenue(self):
        "Returns the total of all vouchers `total_spent` field"
        result = self.aggregate(total=models.Sum("total_spent"))
        total = result.get("total", None)
        return total if total is not None else 0

    def sum_savings(self):
        "Sum all savings for the vouchers in the queryset"
        result = self.aggregate(total=models.Sum("savings"))
        total = result.get("total", None)
        return total if total is not None else 0

    def payable(self):
        "Returns vouchers that should be paid to the merchant (not failed or refunded)"
        f = Q(state=Voucher.States.OK.value) | Q(state=Voucher.States.EXPIRED.value)
        return self.filter(f)

    def for_content(self, content):
        content_type = ContentType.objects.get_for_model(content)
        return self.filter(content_type=content_type, content_uid=content.pk)


class Voucher(GenericBase, CacheableMixin):
    """Links a user to offers he's purchased"""

    __supported_types__ = (Post,)
    __detail_view_name__ = "user-vouchers-detail"
    __form_for_fields__ = VoucherForm

    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    #
    # Exceptions thrown by this model
    #
    class RefundError(Exception):
        "Thrown when a refund fails"
        pass

    objects = BaseManager.from_queryset(VoucherQuerySet)()

    class States(CustomEnum):
        OK = 0
        FAILED = 1
        REFUNDED = 2
        EXPIRED = 3
        UNCLAIMED = 4

    class DeliveryMethod(CustomEnum):
        PRINT = 0
        EMAIL = 1

    class ItemTypes(CustomEnum):
        STANDARD = 0
        CREDIT = 1
        MEMBERSHIP = 2
        REWARD = 3

    state = models.PositiveSmallIntegerField(
        choices=States.as_user_friendly(), default=States.OK
    )
    savings = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal(0.0))
    item_value = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveSmallIntegerField(default=1)
    expires = models.DateTimeField()
    used = models.DateTimeField(null=True, blank=True)
    refunded = models.DateTimeField(null=True, blank=True)
    code = models.IntegerField(default=0)  # Ordinal with respect to the merchant
    total_spent = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)

    gift_flag = models.BooleanField(default=False)
    gift_user = models.ForeignKey(
        User,
        related_name="user_gift_vouchers",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    gift_to_name = models.CharField(null=True, blank=True, max_length=30)
    gift_to_email = models.EmailField(null=True, blank=True)
    gift_to_message = models.TextField(null=True, blank=True)
    gift_delivery_method = models.PositiveSmallIntegerField(
        choices=DeliveryMethod.as_user_friendly(), null=True, blank=True
    )
    item_type = models.PositiveSmallIntegerField(
        choices=ItemTypes.as_user_friendly(),
        null=True,
        blank=True,
        default=ItemTypes.STANDARD,
    )

    @property
    def serialized_data(self):
        from generic.serializers import VoucherSerializer

        return VoucherSerializer(instance=self).data

    # @classmethod
    # def total_savings_for_user(cls, user):
    #     """
    #     Returns the total savings for a user
    #     """
    #     vouchers = cls.voucher_for_user(user)
    #     vouchers = vouchers.exclude(state=Voucher.States.REFUNDED)
    #     return vouchers.sum_savings()

    # @classmethod
    # def monthly_savings_for_user(cls, user):
    #     """
    #     Returns the savings for user in the last month
    #     """
    #     # Get the month's range
    #     now = datetime.utcnow()
    #     first_day = datetime(now.year, now.month, 1)

    #     if now.month == 12:
    #         next_month = datetime(now.year + 1, 1, 1)
    #     else:
    #         next_month = datetime(now.year, now.month + 1, 1)

    #     # Get the purchases for that time
    #     vouchers = cls.voucher_for_user(user).filter(created__range=(first_day, next_month))
    #     vouchers = vouchers.exclude(state=Voucher.States.REFUNDED)

    #     return vouchers.sum_savings()

    # @classmethod
    # def yearly_savings_for_user(cls, user):
    #     now = datetime.utcnow()

    #     first_day = datetime(now.year, 1, 1)
    #     next_year = datetime(now.year + 1, 1, 1)

    #     vouchers = cls.voucher_for_user(user).filter(created__range=(first_day, next_year))
    #     vouchers = vouchers.exclude(state=Voucher.States.REFUNDED)

    #     return vouchers.sum_savings()

    # def __str__(self):
    #     return "User %s purchased %s" % (self.user.username, unicode(self.content))

    # def get_absolute_url(self):
    #     "Returns a web view of the voucher"

    #     voucher_url = getattr(settings, 'PAYMENTS_VOUCHER_URL', None)
    #     if voucher_url is not None:
    #         url = voucher_url % {
    #             'uid': self.uid,
    #             'api_key': self.user.api_key.key
    #         }
    #     else:
    #         url = ''

    #     return url

    # @property
    # def is_expired(self):
    #     return (self.state == self.States.EXPIRED) or (self.expires < datetime.utcnow())

    # @property
    # def is_used(self):
    #     return self.used is not None

    # @property
    # def is_refunded(self):
    #     return self.state == self.States.REFUNDED

    # @property
    # def is_claimed(self):
    #     return (
    #         self.gift_flag and self.state == self.States.OK and self.gift_delivery_method == self.DeliveryMethod.EMAIL
    #     )

    # @property
    # def is_usable(self):
    #     return not any([self.is_used, self.is_expired, self.is_refunded, self.is_claimed])

    # @property
    # def is_refundable(self):
    #     "`True` if the voucher is newer than DEFAULT_VOUCHER_REFUND_LIMIT"
    #     return self.created > (datetime.utcnow() - timedelta(DEFAULT_VOUCHER_REFUND_DAYS))

    # @property
    # def item_total(self):
    #     return self.item_value * self.quantity

    # @property
    # def message_body(self):
    #     'Creates message body for voucher'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.content.body + '</b> was purchased at <b>' + self.content.location.name + '</b>'

    # def mark_expired(self):
    #     "Marks the voucher as expired and saves it"
    #     self.state = self.States.EXPIRED
    #     self.save()

    # def refund(self, force_refund=False):
    #     "Refund all payments associated to the voucher"
    #     logger = logging.getLogger("payments.Vouchers")

    #     # need to refund even if it's older or expired in case of force_refund
    #     if force_refund:
    #         message = None
    #         if self.is_used:
    #             message = _("Voucher is already used")
    #         elif self.is_refunded:
    #             message = _("Voucher has already been refunded")
    #         elif self.is_claimed:
    #             message = _("Cannot refund a claimed gift")
    #         if message:
    #             raise self.RefundError(message)
    #     else:
    #         # Make sure this voucher can actually be refunded
    #         if not(self.is_usable and self.is_refundable):
    #             if self.is_used:
    #                 message = _("Voucher is already used")
    #             elif self.is_refunded:
    #                 message = _("Voucher has already been refunded")
    #             elif self.is_expired:
    #                 message = _("Voucher is expired")
    #             elif not self.is_refundable:
    #                 message = _("Voucher is older than %(day)d days") % {'day': DEFAULT_VOUCHER_REFUND_DAYS}
    #             elif self.is_claimed:
    #                 message = _("Cannot refund a claimed gift")

    #             raise self.RefundError(message)

    #     # Refund all payments
    #     refunds = [payment.refund() for payment in self.payments.all()]
    #     success = all(refunds)

    #     # If everything's peachy, update the state, otherwise log the error
    #     if success:
    #         # Change the state
    #         self.state = self.States.REFUNDED
    #         self.refunded = datetime.utcnow()
    #         self.save()
    #         # Save to the text logs
    #         logger.info("[Voucher:%s] refunded", self.pk)

    #         # Log to the proper metrics tables
    #         self.content.log_voucher_refunded()
    #     else:
    #         logger.error("[Voucher:%s] error refunding payment", self.pk)
    #         message = _("Error refunding payment associated to the voucher" % self.pk)
    #         raise self.RefundError(message)

    #     return success

    # def delivery_method_text(self):
    #     if self.gift_delivery_method is None:
    #         return None

    #     mapper = {
    #         self.DeliveryMethod.PRINT: 'print',
    #         self.DeliveryMethod.EMAIL: 'email',
    #     }
    #     return mapper[self.gift_delivery_method]

    # @transaction.atomic
    # def save(self, *args, **kwargs):
    #     "Override to set the expiration date"

    #     # Fall back to doing SQL manually so I can lock the table
    #     cursor = connection.cursor()
    #     # merchant = self.content.location.merchant

    #     cursor.execute("LOCK TABLE generic_voucher IN EXCLUSIVE MODE")

    #     # # Count all vouchers on the merchant
    #     # if isinstance(self.content, Offer):
    #     #     # Make sure created is a valid value
    #     #     if self.created is None:
    #     #         self.created = datetime.utcnow()
    #     #         self.expires = self.content.ends
    #     #         # get the highest voucher code value or 0
    #     #         code_max = merchant.all_vouchers.aggregate(Max('code'))['code__max'] or 0
    #     #         self.code = code_max + 1

    #     return super(Voucher, self).save(*args, **kwargs)

    # @property
    # # @cached
    # def simplified_cached(self):
    #     summarized = super(Voucher, self).summarized
    #     gift_user_profile = None
    #     if self.gift_user:
    #         gift_user_profile = Profile.objects.get(user=self.gift_user).summarized_full
    #     summarized.update({
    #         'savings': float(self.savings),
    #         # 'used': self.used,
    #         'refunded': self.refunded,
    #         'quantity': self.quantity,
    #         'payments': [p.summarized for p in self.payments.all()],
    #         # 'state': self.States.to_slug(self.state),
    #         'expires': self.expires,
    #         'voucherUrl': self.get_absolute_url(),
    #         # 'totalSpent': float(self.total_spent),
    #         'code': self.code,
    #         'itemValue': float(self.item_value),
    #         'content': self.content,  # .simplified,
    #         'user': Profile.objects.get(user=self.user).summarized_full,
    #         'giftFlag': self.gift_flag,
    #         'giftUser': gift_user_profile,
    #         'giftToName': self.gift_to_name,
    #         'giftToEmail': self.gift_to_email,
    #         'giftToMessage': self.gift_to_message,
    #         'giftDeliveryMethod': self.delivery_method_text(),
    #     })

    #     return summarized

    # @property
    # def summarized(self):
    #     summarized = self.simplified_cached
    #     membership_id = None
    #     if self.item_type == Voucher.ItemTypes.MEMBERSHIP:
    #         if bool(self.content.location.merchant.network):
    #             network = self.content.location.merchant.network
    #             if self.user and bool(Member.objects.filter(user=self.user, network=network).exists()):
    #                 membership_id = Member.objects.get(user=self.user, network=network).uid

    #     summarized['membershipId'] = membership_id
    #     return summarized

    # @property
    # def summarized_with_extra(self):
    #     summarized = self.summarized
    #     summarized.update({
    #         'used': self.used,
    #         'state': self.States.to_slug(self.state),
    #         'totalSpent': float(self.total_spent),
    #     })
    #     return summarized

    # @property
    # def simplified(self):
    #     summary = self.summarized_with_extra

    #     if self.content:
    #         summary['content'] = self.content.simplified

    #     return summary

    # @property
    # def summarized_for_merchant(self):
    #     summarized = self.summarized_with_extra
    #     summarized.update({
    #         'content': self.content.simplified,
    #     })

    #     return summarized

    # @property
    # def summarized_for_user(self):
    #     summarized = self.summarized_with_extra
    #     summarized.update({
    #         'content': self.content.simplified,
    #     })

    #     return summarized

    # def simplified_for_user(self, user):
    #     "Overiding generic base property for cache change"

    #     summarized = self.summarized_with_extra
    #     queryset = self.content_type.model_class().objects.all().annotate_for_user(user)
    #     content = queryset.get(pk=self.content_uid)
    #     if content:
    #         summarized.update({
    #             'content': self.content.simplified,
    #         })

    #     return summarized


class RSVPQuerySet(QuerySet):
    pass
    # def fulltext(self, string):
    #     """Add SQL to do a full-text lookup on the tsvector fields"""
    #     # If the string is empty, then do nothing
    #     if not string:
    #         return self

    #     bits = generate_tsquery(string)
    #     return self.extra(

    #         tables=['"events_event" AS "events"'],
    #         where=[
    #             'generic_rsvp.content_uid = events.uid ',
    #             "(events.name_tsv @@ to_tsquery('simple', %s) OR \
    #             events.description_tsv @@ to_tsquery('simple', %s))"
    #         ],
    #         params=[bits, bits]
    #     )


class RSVP(GenericBase, CacheableMixin):
    __supported_types__ = (Post,)
    __detail_view_name__ = "user-rsvps-detail"
    __form_for_fields__ = RSVPForm

    class Attending(CustomEnum):
        NOT_GOING = 0
        GOING = 1
        MAYBE = 2

    objects = BaseManager.from_queryset(RSVPQuerySet)()
    attending = models.PositiveSmallIntegerField(
        choices=Attending.as_user_friendly(), default=Attending.GOING
    )
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")

    @property
    def serialized_data(self):
        from generic.serializers import RSVPSerializer

        return RSVPSerializer(instance=self).data

    # @property
    # def summarized(self):
    #     summary = super(RSVP, self).summarized
    #     summary.update({'attending': self.attending})
    #     user = Profile.objects.get(user=self.user).summarized_full
    #     network = {}
    #     if self.content.network:
    #         network['name'] = self.content.network.formatted_name
    #         network['uid'] = self.content.network.uid
    #         network['logo'] = self.content.network.safe_logo
    #         member = ContentType.objects.get(
    #             app_label="networks", model="member").model_class().objects.filter(
    #             user=self.user, network=self.content.network)
    #         if member:
    #             member = member[0]
    #             user['formattedRole'] = member.formatted_role
    #             user['memberId'] = member.uid
    #             user['primaryRole'] = member.primary_role
    #     else:
    #         network = None
    #     summary.update({'network': network})
    #     summary.update({'user': user})
    #     return summary

    # @property
    # def simplified(self):
    #     summary = {'attending': self.attending, 'uid': self.uid}
    #     user = self.user.profile.summarized_with_image
    #     if self.content.network:
    #         member = ContentType.objects.get(
    #             app_label="networks", model="member").model_class().objects.filter(
    #             user=self.user, network=self.content.network)
    #         if member:
    #             member = member[0]
    #             user['formattedRole'] = member.formatted_role
    #             user['memberId'] = member.uid
    #             user['primaryRole'] = member.primary_role
    #     summary['user'] = user
    #     return summary

    @classmethod
    def summary_count_for_user(cls, content, selection, user=None):
        rsvps = cls.for_content(content).order_by("-created")
        if selection == "attending":
            rsvps = rsvps.filter(attending=1)
        elif selection == "maybe attending":
            rsvps = rsvps.filter(attending=2)
        elif selection == "not attending":
            rsvps = rsvps.filter(attending=0)

        resp = rsvps.count()
        if not rsvps.count():
            return rsvps.count()
        if user:
            if rsvps.filter(user=user).exists():
                if rsvps.count() == 1:
                    return _("You are %(attending)s this") % {"attending": selection}
                elif rsvps.count() == 2:
                    return _("You and %(user)s %(attending)s") % {
                        "user": rsvps.exclude(user=user)
                        .first()
                        .user.profile.get_full_name,
                        "attending": selection,
                    }
                elif rsvps.count() > 2:
                    return _("You, %(user)s and %(user2)s others") % {
                        "user": rsvps.exclude(user=user)
                        .first()
                        .user.profile.get_full_name,
                        "user2": rsvps.count() - 2,
                    }
            else:
                if rsvps.count() == 1:
                    return _("%(user)s %(attending)s this") % {
                        "user": rsvps.first().user.profile.get_full_name,
                        "attending": selection,
                    }
                else:
                    return _("%(user)s and %(user2)s others") % {
                        "user": rsvps.first().user.profile.get_full_name,
                        "user2": rsvps.count() - 1,
                    }
        else:
            if rsvps.count() == 1:
                return _("%(user)s %(attending)s this") % {
                    "user": rsvps.first().user.profile.get_full_name,
                    "attending": selection,
                }
            else:
                return _("%(user)s and %(user2)s others") % {
                    "user": rsvps.first().user.profile.get_full_name,
                    "user2": rsvps.count() - 1,
                }
        return resp

    # @property
    # def message_body(self):
    #     'Creates message body for rsvp'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.get_full_name + '</b> confirmed attendance to <b>' + encode_html(
    #             self.content.body) + '</b>'

    # def __str__(self):
    #     return "User %s RSVP'd to %s" % (self.user.username, unicode(self.content))


class Like(GenericBase, CacheableMixin):
    __supported_types__ = (GalleryItem, Post, Comment, Location, Issue, Customer, ToDo)
    __detail_view_name__ = "user-likes-detail"

    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    post = models.ForeignKey(
        "posts.Post", null=True, blank=True, on_delete=models.CASCADE
    )

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")

    def __str__(self):
        return "User %s liked %s" % (self.user.username, str(self.content))

    @property
    def serialized_data(self):
        from generic.serializers import LikeSerializer

        return LikeSerializer(instance=self).data

    # @property
    # def message_body(self):
    #     'Creates message body for like'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.get_full_name + '</b> liked <b>' + encode_html(self.content.body) + '</b>'
    #     elif isinstance(self.content, GalleryItem):
    #         return '<b>' + self.get_full_name + '</b> liked gallery image for <b>' + encode_html(
    #             self.content.gallery.content.name) + '</b>'
    #     # elif isinstance(self.content, Event):
    #     #     return '<b>' + self.get_full_name + '</b> liked <b>' + encode_html(self.content.name) + '</b>'

    # @property
    # def summarized(self):
    #     summary = super(Like, self).summarized
    #     summary.update({'type': 'like'})
    #     return summary

    @classmethod
    def summary_count_for_user(cls, content, user=None):
        likes = cls.for_content(content).order_by("-created")
        resp = likes.count()
        if not likes.count():
            return likes.count()
        if user:
            if likes.filter(user=user).exists():
                if likes.count() == 1:
                    return _("You liked this")
                elif likes.count() == 2:
                    return _("You and %(user)s liked") % {
                        "user": likes.exclude(user=user)
                        .first()
                        .user.profile.get_full_name
                    }
                elif likes.count() > 2:
                    return _("You, %(user)s and %(count)s others") % {
                        "user": likes.exclude(user=user)
                        .first()
                        .user.profile.get_full_name,
                        "count": likes.count() - 2,
                    }
            else:
                if likes.count() == 1:
                    return _("%(user)s liked this") % {
                        "user": likes.first().user.profile.get_full_name
                    }
                else:
                    return _("%(user)s and %(count)s others") % {
                        "user": likes.first().user.profile.get_full_name,
                        "count": likes.count() - 1,
                    }
        else:
            if likes.count() == 1:
                return _("%(user)s liked this") % {
                    "user": likes.first().user.profile.get_full_name
                }
            else:
                return _("%(user)s and %(count)s others") % {
                    "user": likes.first().user.profile.get_full_name,
                    "count": likes.count() - 1,
                }
        return resp


class Dislike(GenericBase, CacheableMixin):
    __supported_types__ = (Post, Location)
    __detail_view_name__ = "user-dislikes-detail"

    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")

    def __str__(self):
        return "User %s disliked %s" % (self.user.username, unicode(self.content))

    @property
    def serialized_data(self):
        from generic.serializers import DislikeSerializer

        return DislikeSerializer(instance=self).data

    # @property
    # def message_body(self):
    #     'Creates message body for dislike'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.get_full_name + '</b> disliked <b>' + encode_html(
    #             self.content.body) + '</b>. Dislikes are shared privately with business only.'

    # @property
    # def summarized(self):
    #     summary = super(Dislike, self).summarized
    #     summary.update({'type': 'dislike'})
    #     return summary


class Share(GenericBase, CacheableMixin):
    __supported_types__ = (Post,)
    __detail_view_name__ = "user-shares-detail"

    short_url = models.CharField(max_length=100, blank=True, null=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )

    # Default options
    __sort_options__ = {"created": "added", "created_desc": "-added"}

    @property
    def serialized_data(self):
        from generic.serializers import ShareSerializer

        return ShareSerializer(instance=self).data

    # def __str__(self):
    #     return "User %s shared %s" % (self.user.username, unicode(self.content))

    # def get_absolute_url(self):
    #     "Append the share UID to the content's URL"
    #     return "%s:%s" % (self.content.get_absolute_url(), self.uid)

    # def get_short_url(self):
    #     "Create a short URL on Bitly if there's none on the share already"
    #     if not self.short_url:
    #         self.short_url = bitly.shorten_url(self.get_long_url())
    #         self.save()

    #     return self.short_url

    # def get_long_url(self):
    #     """Creates a URI by using the detail view specified in the subclass"""
    #     from django.contrib.sites.models import Site
    #     from django.core.urlresolvers import reverse

    #     # get the view name from the subclass
    #     view_name = getattr(self.__class__, '__detail_view_name__', None)
    #     if not view_name:
    #         raise ConfigurationError('Subclass must define __detail_view_name__')

    #     share_url = reverse(view_name, args=(), kwargs={
    #         'pk': self.uid,
    #         'username': self.user.username,
    #     })

    #     base = 'http://%s' % Site.objects.get_current().domain
    #     return base + share_url

    # def get_api_uri(self):
    #     short_url = self.get_short_url()
    #     return short_url if short_url else self.get_long_url()

    # @property
    # def message_body(self):
    #     'Creates message body for share'
    #     if isinstance(self.content, Post):
    #         return '<b>' + self.get_full_name + '</b> shared <b>' + encode_html(self.content.body) + '</b>'
    #     # elif isinstance(self.content, Event):
    #     #     return '<b>' + self.get_full_name + '</b> shared <b>' + encode_html(self.content.name) + '</b>'

    # @property
    # def summarized(self):
    #     summarized = super(Share, self).summarized
    #     summarized.update({
    #         'shortUrl': self.get_short_url(),
    #     })

    #     return summarized


class Reminder(GenericBase, CacheableMixin):
    __supported_types__ = (Post, Issue, Customer, ToDo)
    __detail_view_name__ = "user-reminders-detail"

    class ReminderPeriod(CustomEnum):
        IN_TWENTY_MINUTES = 1
        IN_ONE_HOUR = 2
        IN_THREE_HOURS = 3
        TOMORROW = 4
        NEXT_WEEK = 5

    class EventReminderOptions(CustomEnum):
        EVENT_TIME = 1
        FIVE_MINUTES_BEFORE = 2
        TEN_MINUTES_BEFORE = 3
        FIFTEEN_MINUTES_BEFORE = 4
        THIRTY_MINUTES_BEFORE = 5
        ONE_HOUR_BEFORE = 6
        TWO_HOUR_BEFORE = 7
        ONE_DAY_BEFORE = 8
        TWO_DAY_BEFORE = 9
        ONE_WEEK_BEFORE = 10

    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    reminder_option = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=ReminderPeriod.as_user_friendly()
    )
    event_reminder_option = models.PositiveSmallIntegerField(
        null=True, blank=True, choices=EventReminderOptions.as_user_friendly()
    )

    reminder_at = models.DateTimeField(null=True, blank=True)
    end = models.BooleanField(default=False)
    repeat = models.BooleanField(default=False)

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid")

    def __str__(self):
        return "User %s added a reminder %s" % (self.user.username, str(self.content))

    @property
    def serialized_data(self):
        from generic.serializers import ReminderSerializer

        return ReminderSerializer(instance=self).data

    # @property
    # def summarized(self):
    #     summary = super(Reminder, self).summarized
    #     summary['reminder'] = self.reminder_at
    #     summary['reminderOption'] = self.ReminderPeriod.to_slug(self.reminder_option) \
    #         if self.reminder_option else None
    #     summary['eventReminderOption'] = self.EventReminderOptions.to_slug(self.event_reminder_option) \
    #         if self.event_reminder_option else None
    #     return summary

    # @property
    # def simplified_for_list_view(self):
    #     summary = super(Reminder, self).summarized
    #     if self.content:
    #         summary['content'] = self.content.simplified_for_list_view
    #     return summary

    # def simplified_for_user_for_list_view(self, user):
    #     # Fetch data associated with the user
    #     queryset = self.content_type.model_class().objects.all().annotate_for_user(user)
    #     content = queryset.get(pk=self.content_uid)

    #     # If there's no content we are stuffed anyways
    #     summary = super(Reminder, self).summarized
    #     if content:
    #         summary['content'] = content.simplified_for_user_for_list_view(user)

    #     return summary


# content request related models
class MaxRequestError(Exception):
    pass


class RequestType(models.Model):

    name = models.CharField(max_length=75)
    slug = models.SlugField(max_length=75, unique=True)

    def __str__(self):
        return self.slug


class Request(models.Model):
    class States(CustomEnum):
        ACTIVE = 0
        ARCHIVED = 1
        DELETED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True, verbose_name="Updated")
    state = models.PositiveSmallIntegerField(
        choices=States.as_user_friendly(), default=0
    )
    anonymous_requests = models.IntegerField(default=0)
    request_type = models.ForeignKey(
        RequestType, related_name="requests", on_delete=models.CASCADE
    )

    # user relationship
    users = models.ManyToManyField(User, related_name="requests")
    # content relationship
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)

    content = GenericForeignKey("content_type", "content_uid")

    class Meta:
        verbose_name = "Request"
        verbose_name_plural = "Requests"

    @property
    def serialized_data(self):
        from generic.serializers import RequestSerializer

        return RequestSerializer(instance=self).data

    # def save(self, *args, **kwargs):
    #     super(Request, self).save(*args, **kwargs)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Request, self).delete(*args, **kwargs)

    # def allocate_credit(self):
    #     return False

    @classmethod
    def for_content(cls, content):
        content_type = ContentType.objects.get_for_model(content)
        return cls.objects.filter(content_type=content_type, content_uid=content.pk)

    @classmethod
    def get_active_one(cls, content, request_type_slug):
        content_request = None
        if (
            cls.for_content(content)
            .filter(request_type__slug=request_type_slug)
            .filter(state=cls.States.ACTIVE)
            .exists()
        ):
            if (
                cls.for_content(content)
                .filter(request_type__slug=request_type_slug)
                .filter(state=cls.States.ACTIVE)
                .count()
                > 1
            ):
                content_request = cls.for_content(content).filter(
                    request_type__slug=request_type_slug, state=cls.States.ACTIVE
                )[0]
                for content in cls.for_content(content).filter(
                    request_type__slug=request_type_slug, state=cls.States.ACTIVE
                ):
                    if content != content_request:
                        for user in content.users.all():
                            content_request.users.add(user)
                        content_request.anonymous_requests += content.anonymous_requests
                        content_request.save()
                        content.delete()
            else:
                content_request = cls.for_content(content).get(
                    request_type__slug=request_type_slug, state=cls.States.ACTIVE
                )

        return content_request

    @classmethod
    def create(cls, content, request_type, user=None):
        if cls.get_active_one(content, request_type.slug):
            content_request = cls.get_active_one(content, request_type.slug)
            if user:
                content_request.users.add(user)
            # else:
            #     content_request.anonymous_requests += 1
            content_request.save()
        else:
            content_request = cls()
            content_request.content = content
            content_request.request_type = request_type
            # if not user:
            #     content_request.anonymous_requests = 1
            content_request.created = datetime.utcnow()
            content_request.save()
            if user:
                content_request.users.add(user)
        return content_request

    def create_inappnotifications(self, user=None, merchant=None):
        if self.request_type.slug == "network-request":
            inappnotification_type = InAppNotificationType.objects.get(
                slug="network-request"
            )
        msg = InAppNotifications(
            content=self.content,
            inappnotification_type=inappnotification_type,
            user=user,
        )
        # msg.body = self.message_body(user=user, merchant=merchant)
        msg.save()

        return msg

    @property
    def total_shop_deal_requests(self):
        content_request = Request.get_active_one(self.content, "shop-offers")
        if content_request:
            offer_count = content_request.total_requests
        else:
            offer_count = 0

        content_request = Request.get_active_one(self.content, "shop-signup")
        if content_request:
            shop_request_count = content_request.total_requests
        else:
            shop_request_count = 0
        return offer_count + shop_request_count

    @property
    def total_requests(self):
        return self.users.count() + self.anonymous_requests


class Welcome(GenericBase, CacheableMixin):
    __supported_types__ = (Network, Member, ContactInformation)
    __detail_view_name__ = "user-likes-detail"

    welcomed_user = models.ForeignKey(
        User, related_name="welcomed_user", on_delete=models.CASCADE
    )
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        related_name="welcome_network",
        on_delete=models.CASCADE,
    )

    class Meta(GenericBase.Meta):
        unique_together = ("user", "content_type", "content_uid", "welcomed_user")

    def __str__(self):
        return "User %s welcomed you to %s" % (self.user.username, str(self.content))

    @property
    def serialized_data(self):
        from generic.serializers import WelcomeSerializer

        return WelcomeSerializer(instance=self).data

    # @property
    # def message_body(self):
    #     'Creates message body for welcome'
    #     return '<b>' + self.get_full_name + '</b> welcomed you to <b>' + encode_html(self.content.name) + '</b>'

    # @property
    # def summarized(self):
    #     summary = super(Welcome, self).summarized
    #     summary.update({'type': 'welcome'})
    #     return summary

    @classmethod
    def summary_count_for_user(cls, content, user=None):
        welcomes = cls.for_content(content).order_by("-created")
        resp = welcomes.count() if welcomes.count() else None
        if not resp:
            return None
        if user:
            if welcomes.filter(user=user).exists():
                if welcomes.count() == 1:
                    return _("You welcomed")
                elif welcomes.count() == 2:
                    return _("You and %(user)s welcomed") % {
                        "user": welcomes.exclude(user=user)
                        .first()
                        .user.profile.get_full_name
                    }
                elif welcomes.count() > 2:
                    return _("You, %(user)s and %(count)s others welcomed") % {
                        "user": welcomes.exclude(user=user)
                        .first()
                        .user.profile.get_full_name,
                        "count": welcomes.count() - 2,
                    }
            else:
                if welcomes.count() == 1:
                    return _("%(user)s welcomed") % {
                        "user": welcomes.first().user.profile.get_full_name
                    }
                else:
                    return _("%(user)s and %(count)s others welcomed") % {
                        "user": welcomes.first().user.profile.get_full_name,
                        "count": welcomes.count() - 1,
                    }
        else:
            if welcomes.count() == 1:
                return _("%(user)s welcomed") % {
                    "user": welcomes.first().user.profile.get_full_name
                }
            else:
                return _("%(user)s and %(count)s others welcomed") % {
                    "user": welcomes.first().user.profile.get_full_name,
                    "count": welcomes.count() - 1,
                }
        return resp


class Invite(models.Model):
    class States(CustomEnum):
        ACTIVE = 0
        ARCHIVED = 2

    class IniviteMethods(CustomEnum):
        SMS = 0
        EMAIL = 1

    class ContextTypes(CustomEnum):
        SIGNUP = 0
        NETWORK = 1
        CHANNEL = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    invited_user = models.ForeignKey(
        User, related_name="invite_user", on_delete=models.CASCADE
    )
    state = models.PositiveSmallIntegerField(
        default=0, choices=States.as_user_friendly()
    )
    method = models.PositiveSmallIntegerField(
        default=0, choices=IniviteMethods.as_user_friendly()
    )
    method_value = models.CharField(max_length=255, null=True, blank=True)
    context = models.PositiveSmallIntegerField(
        default=0, choices=ContextTypes.as_user_friendly()
    )
    context_id = models.CharField(max_length=32, null=True, blank=True)

    @property
    def serialized_data(self):
        from generic.serializers import InviteSerializer

        return InviteSerializer(instance=self).data

    # @property
    # def simplified(self):
    #     return {
    #         'user': self.user.profile.simplified_full() if self.user else None,
    #         'invitedUser': self.invited_user.profile.simplified_full() if self.invited_user else None,
    #         'state': self.state,
    #         'method': self.method,
    #         'methodValue': self.method_value,
    #         'context': self.context,
    #         'contextId': self.context_id
    #     }

    @property
    def network(self):
        if self.context == self.ContextTypes.NETWORK.value:
            return Network.objects.filter(uid=self.context_id).first()
        elif self.context == self.ContextTypes.CHANNEL.value:
            channel = Channel.objects.filter(uid=self.context_id).first()
            return channel.network if channel else None
        return None

    def create_inappnotifications(self, inappnotification_type, user=None):
        """Creates the message for the given messagestype."""
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        msg.save()
        return msg


class Section(models.Model, CacheableMixin):
    class States(CustomEnum):
        ACTIVE = 0
        ARCHIVED = 1
        DELETED = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created = models.DateTimeField(auto_now_add=True)
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, null=True, blank=True)
    project = models.ForeignKey(
        "issues.Project", blank=True, null=True, on_delete=models.CASCADE
    )
    todo = models.ForeignKey(
        "issues.ToDo", blank=True, null=True, on_delete=models.CASCADE
    )
    order = models.SmallIntegerField(null=True, blank=True)

    @property
    def sub_tasks_count(self):
        return SectionAttachments.objects.filter(
            section=self, todo__isnull=False
        ).count()

    @property
    def project_count(self):
        return SectionAttachments.objects.filter(
            section=self, project__isnull=False
        ).count()

    @property
    def todolist_count(self):
        return SectionAttachments.objects.filter(
            section=self, todolist__isnull=False
        ).count()

    @property
    def todos(self):
        todo_uids = SectionAttachments.objects.filter(
            section=self, todo__isnull=False
        ).values_list("todo_id", flat=True)
        return ToDo.all_objects.filter(uid__in=todo_uids)


class SectionAttachments(models.Model):
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    section = models.ForeignKey(Section, on_delete=models.CASCADE)
    order = models.SmallIntegerField()
    project = models.ForeignKey(
        "issues.Project", blank=True, null=True, on_delete=models.CASCADE
    )
    todo = models.ForeignKey(
        "issues.ToDo", blank=True, null=True, on_delete=models.CASCADE
    )
    todolist = models.ForeignKey(
        "folders.Folder", blank=True, null=True, on_delete=models.CASCADE
    )


#
# Utilities
#


# def enum_generics():
#     """Returns a list of classes that implement the 'GenericBase' interface.
#     """
#     import inspect

#     def is_generic(member):
#         return inspect.isclass(member) and \
#             issubclass(member, GenericBase) and member is not GenericBase

#     generics = [obj for name, obj in globals().items() if is_generic(obj)]

#     return generics


# def invalidate_cache_generic_added(sender, **kwargs):
#     instance = kwargs.get('instance', None)
#     created = kwargs.get('created', False)

#     if isinstance(instance, GenericBase):
#         # Log the action
#         logger = logging.getLogger('caching')
#         logger.debug('Invalidating cache because a %s was %s',
#                      instance.__class__.__name__, 'created' if created else 'saved')

#         delete(instance.content, instance.user)


# def invalidate_cache_generic_deleted(sender, **kwargs):
#     from django.core.exceptions import ObjectDoesNotExist

#     instance = kwargs.get('instance', None)

#     if isinstance(instance, GenericBase):
#         # Log the action
#         logger = logging.getLogger('caching')
#         logger.debug('Invalidating cache because a %s was deleted',
#                      instance.__class__.__name__)

#         for obj in (instance.content, instance.user):
#             try:
#                 delete(obj)
#             except ObjectDoesNotExist:
#                 # If the object is gone, there's not much we can do
#                 pass

# models.signals.post_save.connect(invalidate_cache_generic_added,
#                                  dispatch_uid='generic.models.invalidate_cache_generic_added')
# models.signals.post_delete.connect(invalidate_cache_generic_deleted,
#                                    dispatch_uid='generic.models.invalidate_cache_generic_deleted')


# def throw_generic_deleted(sender, **kwargs):
#     instance = kwargs.get('instance', None)

#     if isinstance(instance, GenericBase):
#         # Log signal firing for debugging purposes

#         generic_deleted.send(sender=instance.__class__,
#                              request=None, user=instance.user,
#                              content=instance.content, generic=instance)
# models.signals.post_delete.connect(throw_generic_deleted, dispatch_uid='generic.models.throw_generic_deleted')


@receiver(pre_delete, sender=Like, dispatch_uid="like_delete_signal")
def remove_reward_for_like(sender, instance, using, **kwargs):
    from payments.models import Reward

    Reward.remove_reward(instance.uid, Like)


@receiver(pre_delete, sender=Comment, dispatch_uid="comment_delete_signal")
def remove_reward_for_comment(sender, instance, using, **kwargs):
    from payments.models import Reward

    Reward.remove_reward(instance.uid, Comment)


@receiver(pre_delete, sender=Invite, dispatch_uid="invite_delete_signal")
def remove_reward_for_invite(sender, instance, using, **kwargs):
    from payments.models import Reward

    Reward.remove_reward(instance.uid, Invite)