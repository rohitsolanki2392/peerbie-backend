from __future__ import unicode_literals
import ast
# import pytz
import json
import uuid
import calendar
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from django.dispatch import receiver

from geo.models import Timezone

from django.db import models
from django.contrib.auth.models import User
from django.db.models.query import QuerySet
from django.db.models.signals import post_save, post_delete

from django.contrib.contenttypes.models import ContentType

from django.contrib.postgres.fields import ArrayField, JSONField
from utils.cache.utils import cached

# from utils.models import ListField
from utils.cache.mixins import CacheableMixin
from utils.datastructures import CustomEnum, SortedDict
# from search.utils.postgresql import generate_tsquery

from networks.models import Channel, Network
from uploads.models import Upload
from notifications.models import InAppNotifications
from hashtags.models import HashTag

from django.contrib.postgres.search import SearchVector, SearchQuery
from django.db.models import Q

from users.models import get_user_full_name


class ConfigurationError(Exception):
    pass


class IssueQuerySet(QuerySet):

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        issue_ct = ContentType.objects.get_for_model(Issue)

        return self.extra(select=SortedDict([
                         ('rel_like', 'select uid from generic_like where \
                            generic_like.content_uid=issues_issue.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1'),
                         ('rel_flagged', 'select uid from generic_flag where \
                            generic_flag.content_uid=issues_issue.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1'),
                         ('rel_muted', 'select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=issues_issue.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1'),
                         ('rel_reminder', 'select uid from generic_reminder where \
                            generic_reminder.content_uid=issues_issue.uid \
                            and generic_reminder.content_type_id=%s \
                            and generic_reminder.user_id=%s limit 1'),

        ]),
            select_params=(issue_ct.pk, user.pk, issue_ct.pk, user.pk,
                           issue_ct.pk, user.pk, issue_ct.pk, user.pk))

    def for_custom_users(self, user_ids):
        """
        Filters the queryset to only return those deals that belong to a merchant.
        """
        uids = []
        for user_id in user_ids:
            if self.filter(custom_privacy__icontains=user_id).exists():
                uids.extend(self.filter(custom_privacy__icontains=user_id).values_list('uid', flat=True))
        uids = set(uids)
        return self.filter(uid__in=uids)

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector('title', 'description')).filter(
            Q(search=SearchQuery(string)) | Q(title__icontains=string) |
            Q(description__icontains=string) | Q(user__username__icontains=string) |
            Q(user__first_name__icontains=string) | Q(user__last_name__icontains=string))

    #     """Add SQL to do a full-text lookup on the tsvector fields"""
    #     # If the string is empty, then do nothing

    #     bits = generate_tsquery(string)

    #     string = '%' + string + '%'

    #     queryset = self.extra(

    #         tables=['auth_user'],
    #         where=[
    #             "(((issues_issue.title_tsv @@ to_tsquery('simple', %s))\
    #                 OR (issues_issue.description_tsv @@ to_tsquery('simple', %s)) \
    #                 OR (issues_issue.title ilike %s)\
    #                 OR (issues_issue.description ilike %s)\
    #                 OR (auth_user.username ilike %s)\
    #                 OR (auth_user.first_name ilike %s)\
    #                 OR (auth_user.last_name ilike %s)) \
    #             ) AND (issues_issue.user_id=auth_user.id)"
    #         ],

    #         params=[bits, bits, string, string, string, string, string]

    #     )
    #     issues = [p.uid for p in queryset]
    #     comments = self.extra(

    #         tables=['generic_comment'],

    #         where=[

    #             "(generic_comment.text ilike %s) AND (issues_issue.uid=generic_comment.content_uid)"

    #         ],

    #         params=[string]

    #     )
    #     issues.extend([c.uid for c in comments])
    #     return Issue.objects.filter(uid__in=issues)


class ToDoManager(models.Manager):
    """Filter objects that are Promotions"""
    def get_queryset(self):
        return super(ToDoManager, self).get_queryset().filter(type=Issue.Types.TODO.value)


class CustomerManager(models.Manager):
    """Filter objects that are Promotions"""
    def get_queryset(self):
        return super(CustomerManager, self).get_queryset().filter(type=Issue.Types.CUSTOMER.value)


class ToDoQueryset(IssueQuerySet):
    pass


class CustomerQueryset(IssueQuerySet):
    pass


class Issue(models.Model, CacheableMixin):

    class Types(CustomEnum):
        ISSUE = 0
        TODO = 1
        CUSTOMER = 2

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

    objects = models.Manager.from_queryset(IssueQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='user_issue', on_delete=models.CASCADE)
    assignee = models.ForeignKey(
        User, null=True, blank=True, related_name='user_assigned_issue',
        on_delete=models.SET_NULL)
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    attachments = models.ManyToManyField("Attachment", related_name="attachments")
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)
    network = models.ForeignKey(Network, related_name='network_issue', null=True, blank=True, on_delete=models.CASCADE)
    # role_details = JSONField()
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    tags = models.ManyToManyField(HashTag, blank=True)
    mentioned_users = models.ManyToManyField(User, related_name='mentioned_issue_users', blank=True)
    type = models.IntegerField(default=Types.ISSUE.value, choices=Types.as_user_friendly())

    # For issue
    product = models.ForeignKey('Product', on_delete=models.CASCADE, null=True, blank=True)
    project = models.ForeignKey('Project', on_delete=models.CASCADE, null=True, blank=True)

    status = models.IntegerField(choices=Status.as_user_friendly())
    priority = models.IntegerField(choices=PriorityType.as_user_friendly())
    estimate = models.IntegerField(default=0, blank=True, null=True)
    elapsed_time = models.FloatField(default=0, blank=True, null=True)
    development_time = models.FloatField(default=0, blank=True, null=True)
    number_of_opens = models.IntegerField(default=0, blank=True, null=True)
    open_date = models.DateTimeField(blank=True, null=True)
    in_progress_date = models.DateTimeField(blank=True, null=True)
    fix_date = models.DateTimeField(blank=True, null=True)
    closed_date = models.DateTimeField(blank=True, null=True)
    version_number = models.FloatField(default=0)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    one_off = models.DateTimeField(null=True, blank=True)
    repeat_cycle = models.IntegerField(
        choices=RepeatCycles.as_user_friendly(), blank=True, null=True)

    linked_issue = models.ForeignKey('Issue', null=True, blank=True, on_delete=models.CASCADE)
    linked_post = models.ForeignKey('posts.Post', null=True, blank=True, on_delete=models.CASCADE)
    due_time = models.CharField(max_length=10, null=True, blank=True)
    folder = models.ForeignKey('folders.Folder', null=True, blank=True, on_delete=models.CASCADE)
    estimated_time = models.DateTimeField(null=True, blank=True)
    repeat_freequency = models.IntegerField(
        choices=RepeatFreequency.as_user_friendly(), blank=True, null=True)
    repeat_time = models.DateTimeField(null=True, blank=True)
    parent = models.ForeignKey('Issue', null=True, blank=True, related_name='parent_issue', on_delete=models.CASCADE)
    already_repeated = models.BooleanField(default=True)

    def __str__(self):
        return self.title or self.description or '--'

    @property
    def my_relations(self):
        return {
            'rsvp': getattr(self, 'rel_rsvp', None),
            'like': getattr(self, 'rel_like', None),
            'flagged': getattr(self, 'rel_flagged', None),
            'muted': getattr(self, 'rel_muted', None),
            'reminder': getattr(self, 'rel_reminder', None)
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
    @cached
    def assigned_user(self):
        from users.serializers import UserSerializer
        if self.assignee:
            return UserSerializer(instance=self.assignee, network=self.network).data
        return None

    @property
    @cached
    def author(self):
        from users.serializers import UserSerializer
        return UserSerializer(instance=self.user, network=self.network).data

    @property
    def get_channel(self):
        return {'uid': self.channel_id, 'name': self.channel.name} if self.channel_id else None

    @property
    def attachment_type(self):
        if self.attachments.exists():
            return Attachment.AttachmentTypes.to_slug(self.attachments.values('type').first()['type'])
        return None

    @property
    def member_id(self):
        return self.attachments.filter(
            type=Attachment.AttachmentTypes.MEMBER.value).values('member__uid')['member__uid'] \
            if self.attachments.filter(
            type=Attachment.AttachmentTypes.MEMBER.value).exists() else None

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': get_user_full_name(user)} for user in
                    User.objects.filter(id__in=self.custom_privacy).only('id', 'username', 'first_name', 'last_name')]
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
            if 'time_zone' in settings and Timezone.objects.filter(name=settings['time_zone']).first():
                tz_info = Timezone.objects.filter(name=settings['time_zone']).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            else:
                one_off = datetime.now()
            hour = int(settings['work_day_starts']) if 'work_day_starts' in settings else 0
            if self.repeat_freequency == self.RepeatFreequency.DAILY.value:
                one_off = one_off.replace(hour=hour, minute=0, second=0) + timedelta(days=1)
            elif self.repeat_freequency == self.RepeatFreequency.WEEKLY.value:
                start_week = settings.get('week_start', 'Monday')
                week_day = list(calendar.day_name).index(start_week.capitalize())
                one_off = self.next_weekday(one_off, week_day).replace(hour=hour, minute=0, second=0)
            elif self.repeat_freequency == self.RepeatFreequency.MONTHLY.value:
                month_start = settings.get('month_start', '1')
                one_off = one_off.replace(
                    day=int(month_start), hour=hour, minute=0, second=0) + relativedelta(months=1)
            elif self.repeat_freequency == self.RepeatFreequency.YEARLY.value:
                one_off = one_off.replace(
                    day=int(1), hour=hour, minute=0, second=0) + relativedelta(years=1, month=1)
            self.repeat_time = one_off
            self.already_repeated = False
        return self

    # @property
    # def safe_role_details(self):
    #     if self.role_details:
    #         try:
    #             return ast.literal_eval(self.role_details)
    #         except:
    #             return None
    #     return None

    # @property
    # def safe_content_privacy(self):
    #     from network_settings.models import Role
    #     if self.content_privacy:
    #         try:
    #             resp = ast.literal_eval(self.content_privacy)
    #             if 'role' in resp and Role.objects.filter(slug=resp['role']).exists():
    #                 resp['role'] = Role.objects.get(slug=resp['role']).name
    #             return resp

    #         except:
    #             return None
    #     return None

    @property
    @cached
    def attachments(self):
        return Attachment.objects.filter(issue=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(id__in=self.attachments.filter(
            type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False).values_list('upload', flat=True))

    @property
    @cached
    def photo_attachments(self):
        return [{'image': photo.upload.serialized_data} for photo in self.attachments.filter(
            type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False).select_related('upload')] \
            if self.attachments.filter(type=Attachment.AttachmentTypes.PHOTO.value, upload__isnull=False).exists() \
            else None

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data['thumbnails']['112']
        elif self.upload_id:
            return self.upload.serialized_data['thumbnails']['112']
        return None

    @property
    @cached
    def url_attachments(self):
        return [{'url': i['url'], 'preview': i['preview']} for i in self.attachments.filter(
            type=Attachment.AttachmentTypes.URL.value, url__isnull=False).values('url', 'preview')]

    @property
    @cached
    def member_attachments(self):
        return self.attachments.filter(
            type=Attachment.AttachmentTypes.MEMBER.value).select_related('member').first().member.serialized_data \
            if self.attachments.filter(
            type=Attachment.AttachmentTypes.MEMBER.value).exists() else None

    @property
    @cached
    def location_attachments(self):
        return [self.attachments.filter(
            type=Attachment.AttachmentTypes.LOCATION.value).select_related(
            'location').first().location.serialized_data] \
            if self.attachments.filter(type=Attachment.AttachmentTypes.LOCATION.value).exists() \
            else None

    @property
    @cached
    def doc_attachments(self):
        return [self.attachments.filter(
            type=Attachment.AttachmentTypes.DOC.value).select_related('upload').first().upload.serialized_data] \
            if self.attachments.filter(
            type=Attachment.AttachmentTypes.DOC.value).exists() \
            else None

    @property
    @cached
    def audio_attachments(self):
        return [self.attachments.filter(
            type=Attachment.AttachmentTypes.AUDIO.value).select_related('upload').first().upload.serialized_data] \
            if self.attachments.filter(
            type=Attachment.AttachmentTypes.AUDIO.value).exists() \
            else None

    @property
    @cached
    def video_attachments(self):
        return [self.attachments.filter(
            type=Attachment.AttachmentTypes.VIDEO.value).first().select_related('upload').upload.serialized_data] \
            if self.attachments.filter(
            type=Attachment.AttachmentTypes.VIDEO.value).exists() \
            else None

    @property
    def attachment_details(self):
        response = {}
        if self.photo_attachments:
            response['gallery'] = self.photo_attachments
        if self.url_attachments:
            response['url'] = self.url_attachments
        if self.member_attachments:
            response['member'] = self.member_attachments
        if self.location_attachments:
            response['location'] = self.location_attachments
        if self.doc_attachments:
            response['doc'] = self.doc_attachments
        if self.audio_attachments:
            response['audio'] = self.audio_attachments
        if self.video_attachments:
            response['video'] = self.video_attachments
        return response

    # @property
    # @cached
    # def summarized(self):
    #     from networks.models import Member
    #     summary = {
    #         'uid': str(self.uid),
    #         'description': self.description if self.description != self.title else None,
    #         'title': self.title,
    #         'created': self.created,
    #         'commentCount': self.comments.count(),
    #         'customPrivacy': self.formatted_custom_privacy,
    #         'privacy': formatted_privacy_settings(self),
    #         'mentioned_users': self.get_mentioned_users,
    #         'lastComments': None,
    #         'lastLikes': None,
    #         'hashtags': self.get_tags,
    #         'Type': self.Types.to_slug(self.type),
    #         # Timestamps
    #         'created': self.created,
    #         'attachmentDetails': self.attachment_details,
    #         'status': self.Status.to_slug(self.status) if self.status else None,
    #         'developmentTime': self.development_time,
    #         'elapsedTime': self.elapsed_time,
    #         'numberOfOpens': self.number_of_opens,
    #         'estimate': self.estimate,
    #         'openDate': self.open_date,
    #         'inProgressDate': self.in_progress_date,
    #         'fixDate': self.fix_date,
    #         'closedDate': self.closed_date,
    #         'versionNumber': self.version_number,
    #         'shareUrl': self.share_url,
    #         'assignedUser': self.assignee.profile.summarized_with_image_list_view if self.assignee else None
    #     }

    #     try:
    #         profile = self.user.profile
    #         author_info = profile.summarized_with_image_list_view
    #     except:
    #         author_info = self.serialize_user(self.user)

    #     network = self.network
    #     if network:
    #         member = Member.objects.filter(user=self.user, network=network).values(
    #             'uid', 'primary_role', 'formatted_role')
    #         if member:
    #             author_info['formattedRole'] = member[0]['formatted_role']
    #             author_info['memberId'] = member[0]['uid']
    #             author_info['primaryRole'] = member[0]['primary_role']
    #     summary['author'] = author_info
    #     if self.channel:
    #         summary['channel'] = {'uid': self.channel_id, 'name': self.channel.name}
    #     if self.type == self.Types.ISSUE:
    #         summary['product'] = self.product.name
    #         summary['priority'] = self.PriorityType.to_slug(self.priority) if self.priority else None
    #     return summary

    # def summarized_for_user_list_view(self, user):
    #     from generic.models import Like
    #     summarized = self.summarized
    #     summarized['likesCount'] = Like.summary_count_for_user(self, user)
    #     summarized['myRelations'] = {
    #         'rsvp': getattr(self, 'rel_rsvp', None),
    #         'like': getattr(self, 'rel_like', None),
    #         'flagged': getattr(self, 'rel_flagged', None),
    #         'muted': getattr(self, 'rel_muted', None)
    #     }
    #     if self.comments.first():
    #         comment = self.comments.first()  # Comment.summary_for_user(self, user)
    #         last_comment = comment.summarized_with_simplified_user(content=False, network=self.network)
    #         summarized['lastComments'] = [last_comment]
    #         # last_comment_uid = comment.uid
    #     like = self.likes.first()
    #     if like:
    #         summarized['lastLikes'] = [like.summarized_with_simplified_user(content=False, network=self.network)]
    #     return summarized

    # def summarized_for_user_detailview(self, user):
    #     from networks.models import Member
    #     summarized = self.summarized_for_user_list_view(user)
    #     try:
    #         profile = self.user.profile
    #         author_info = profile.summarized_with_image_list_view
    #     except:
    #         author_info = self.serialize_user(self.user)
    #     network = self.network
    #     if network:
    #         member = Member.objects.filter(user=self.user, network=network).values('uid', 'primary_role')
    #         if member:
    #             # author_info['formattedRole'] = member.formatted_role
    #             author_info['memberId'] = member[0]['uid']
    #             author_info['primaryRole'] = member[0]['primary_role']
    #         summarized['networkId'] = network.uid
    #     summarized['author'] = author_info
    #     if self.channel:
    #         summarized['channel'] = {'uid': self.channel_id, 'name': self.channel.name}

    #     return summarized

    # def get_cache_associated_values(self):
    #     return [self.title, self.description]

    # def save(self, *args, **kwargs):
    #     from folders.models import FolderContents
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and getattr(
    #             self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Issue, self).save(*args, **kwargs)
    #     FolderContents.objects.filter(
    #         content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).update(
    #         modified=self.modified, content_privacy=self.content_privacy, custom_privacy=self.custom_privacy,
    #         channel=self.channel)
    #     self.delete_from_cache()

    # def serialize_user(self, user):
    #     """Utility method to serialized broken users"""
    #     from django.core.urlresolvers import reverse
    #     return {
    #         'username': user.username,
    #         'name': user.profile.get_full_name,
    #         'resourceUri': reverse('users-detail', args=(), kwargs={'username': user.username})
    #     }

    # #
    # # Generic models and counts
    # #
    @property
    def comments(self):
        from generic.models import Comment
        return Comment.for_content(self).order_by('-created')

    @property
    def likes(self):
        from generic.models import Like
        return Like.for_content(self).order_by('-created')

    # @property
    # def bookmarks(self):
    #     from generic.models import Bookmark
    #     return Bookmark.for_content(self)

    @property
    def flags(self):
        from generic.models import Flag
        return Flag.for_content(self)

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
        msg.save()

    def save(self, *args, **kwargs):
        if self.product:
            if not self.content_privacy:
                self.content_privacy = self.product.content_privacy
            if not self.channel:
                self.channel = self.product.channel
            if not self.custom_privacy:
                self.custom_privacy = self.product.custom_privacy
        super().save(*args, **kwargs)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(
    #         content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
    #     super(Issue, self).delete(*args, **kwargs)


class Product(models.Model):
    """
    Categories to sort the posts.
    """
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    created = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, related_name='user_product', on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50)
    network = models.ForeignKey(
        Network, related_name='network_products', null=True, blank=True,
        on_delete=models.CASCADE)

    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['-created']

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': get_user_full_name(user)} for user in
                    User.objects.filter(id__in=self.custom_privacy).only('id', 'username', 'first_name', 'last_name')]
        return None


class Project(models.Model):
    """
    Projects to sort the issues.
    """
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    created = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(User, related_name='user_project', on_delete=models.CASCADE, null=True, blank=True)

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50)
    network = models.ForeignKey(
        Network, related_name='network_project', null=True, blank=True, on_delete=models.CASCADE)

    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ['-created']

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': get_user_full_name(user)} for user in
                    User.objects.filter(id__in=self.custom_privacy).only('id', 'username', 'first_name', 'last_name')]
        return None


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

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    issue = models.ForeignKey(Issue, on_delete=models.CASCADE)
    type = models.IntegerField(default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly())
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    url = models.URLField(null=True, blank=True)
    # pdf = models.FileField(null=True, blank=True)
    preview = JSONField(null=True, blank=True)
    location = models.ForeignKey('network_settings.Location', null=True, blank=True, on_delete=models.CASCADE)
    member = models.ForeignKey('networks.Member', null=True, blank=True, on_delete=models.CASCADE)

    def __str__(self):
        return self.issue.title if self.issue.title else self.issue.description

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


class ToDo(Issue):

    objects = ToDoManager.from_queryset(ToDoQueryset)()

    class Meta:
        proxy = True


class Customer(Issue):
    objects = CustomerManager.from_queryset(CustomerQueryset)()

    class Meta:
        proxy = True


def update_todo_report(sender, instance, **kwargs):
    """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

    import pika
    from django.conf import settings

    if 'created' not in kwargs and instance.created.date() < datetime.now().date():
        return

    # Start the connection
    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
    connection = pika.BlockingConnection(parameters)

    channel = connection.channel()

    body = json.dumps({
        "folder_uid": str(instance.folder_id),
        'user_id': instance.assignee_id, 'date': str(datetime.now().date())})

    channel.queue_declare(queue="todo-reports", durable=True, exclusive=False, auto_delete=False)
    channel.basic_publish(exchange='', routing_key='todo-reports', body=body)

    connection.close()


post_save.connect(update_todo_report, sender=ToDo, dispatch_uid='update_todo_report')

post_delete.connect(update_todo_report, sender=ToDo, dispatch_uid='update_todo_report_on_delete')


@receiver(post_delete, sender=ToDo, dispatch_uid='todo_delete_signal')
def remove_reward_for_todo(sender, instance, using, **kwargs):
    from payments.models import Reward
    Reward.remove_reward(instance.uid, ToDo)
