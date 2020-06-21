import pytz
import calendar
import json
import uuid
from django.db import models
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
# from django.db.models.signals import post_save, post_delete
from django.contrib.auth.models import User
from django.contrib.postgres.fields import ArrayField, JSONField
from utils.datastructures import SortedDict, formatted_privacy_settings
from django.contrib.postgres.search import SearchVector, SearchQuery
from django.utils.translation import ugettext as _
from django.db.models import Sum
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.db.models import QuerySet
from uploads.models import Upload
from django.contrib.gis.db import models as gismodels
# from api.interfaces import ISerializable
from networks.models import Channel, Network
# from cache.mixins import CacheableMixin
# from utils.models import ListField
from notifications.models import InAppNotifications
from utils.datastructures import CustomEnum
from utils.cache.mixins import CacheableMixin
from utils.cache.utils import cached
from geo.models import Timezone


# from users.models import ContactInformation
# from search.utils.postgresql import generate_tsquery

from django.db.models import Q


class ConfigurationError(Exception):
    pass


class GeoObject(gismodels.Model):
    point = gismodels.PointField(null=True, blank=True)
    objects = models.Manager()

    class Meta:
        abstract = True


class PostQuerySet(QuerySet):

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        from networks.models import Member
        post_ct = ContentType.objects.get_for_model(Post)
        member_ct = ContentType.objects.get_for_model(Member)

        return self.extra(select=SortedDict([
                         ('rel_like', 'select uid from generic_like where \
                            generic_like.content_uid=posts_post.uid \
                            and generic_like.content_type_id=%s \
                            and generic_like.user_id=%s limit 1'),
                         ('rel_rsvp', 'select uid from generic_rsvp where \
                            generic_rsvp.content_uid=posts_post.uid \
                            and generic_rsvp.content_type_id=%s \
                            and generic_rsvp.user_id=%s limit 1'),
                         ('rel_rsvp_attend', 'select attending from generic_rsvp where \
                            generic_rsvp.content_uid=posts_post.uid \
                            and generic_rsvp.content_type_id=%s \
                            and generic_rsvp.user_id=%s limit 1'),
                         ('rel_flagged', 'select uid from generic_flag where \
                            generic_flag.content_uid=posts_post.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1'),
                         ('posts_last_seen', 'select case when networks_member.posts_last_seen is not null and \
                            networks_member.posts_last_seen < posts_post.modified then 1 else 0 end as posts_last_seen \
                            from networks_member where networks_member.user_id=%s and \
                            networks_member.network_id=posts_post.network_id limit 1'),
                         ('rel_vote', 'select "posts_vote"."uid" from "posts_vote" \
                            where ("posts_vote"."user_id" = %s and "posts_vote"."choice_id" \
                            in (select U0."uid" from "posts_choice" U0 where U0."post_id" = posts_post.uid)) \
                            limit 1'),
                         ('rel_choice', 'select "posts_vote"."choice_id" from "posts_vote" \
                            where ("posts_vote"."user_id" = %s and "posts_vote"."choice_id" \
                            in (select U0."uid" from "posts_choice" U0 where U0."post_id" = posts_post.uid)) \
                            limit 1'),
                         ('rel_muted', 'select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=posts_post.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s and \
                            notifications_usercontentnotification.network_id=posts_post.network_id limit 1'),
                         ('rel_welcome', 'select generic_welcome.uid from generic_welcome inner join \
                            posts_postattachment ON generic_welcome.content_uid = posts_postattachment.member_id \
                            and posts_postattachment.post_id=posts_post.uid\
                            inner join posts_post on posts_postattachment.post_id=posts_post.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1'),
                         ('rel_reminder', 'select uid from generic_reminder where \
                            generic_reminder.content_uid=posts_post.uid \
                            and generic_reminder.content_type_id=%s \
                            and generic_reminder.user_id=%s limit 1'),

        ]),
            select_params=(post_ct.pk, user.pk, post_ct.pk, user.pk,
                           post_ct.pk, user.pk, post_ct.pk, user.pk,
                           user.pk, user.pk, user.pk, post_ct.pk, user.pk,
                           member_ct.pk, user.pk, post_ct.pk, user.pk))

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
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.annotate(search=SearchVector('title', 'body')).filter(
            Q(search=SearchQuery(string)) |
            Q(body__icontains=string) | Q(title__icontains=string) |
            Q(author__username__icontains=string) | Q(author__first_name__icontains=string) |
            Q(author__last_name__icontains=string))

    #     bits = generate_tsquery(string)

    #     string = '%' + string + '%'

    #     queryset = self.extra(

    #         tables=['auth_user'],

    #         where=[

    #             "(((posts_post.title_tsv @@ to_tsquery('simple', %s))\
    #                 OR (posts_post.body_tsv @@ to_tsquery('simple', %s)) \
    #                 OR (posts_post.title ilike %s)\
    #                 OR (posts_post.body ilike %s)\
    #                 OR (auth_user.username ilike %s)\
    #                 OR (auth_user.first_name ilike %s)\
    #                 OR (auth_user.last_name ilike %s)) \
    #             ) AND (posts_post.author_id=auth_user.id)"

    #         ],

    #         params=[bits, bits, string, string, string, string, string]

    #     )
    #     posts = [p.uid for p in queryset]
    #     comments = self.extra(

    #         tables=['generic_comment'],

    #         where=[

    #             "(generic_comment.text ilike %s) AND (posts_post.uid=generic_comment.content_uid)"

    #         ],

    #         params=[string]

    #     )
    #     posts.extend([c.uid for c in comments])
    #     return Post.objects.filter(uid__in=posts)


class CurrentPostQuerySet(PostQuerySet):
    """Only returns those questions that are currently active."""

    def get_query_set(self):
        queryset = super(PostQuerySet, self).get_query_set()
        return queryset.exclude(state=Post.States.ARCHIVED).order_by('-modified')


class Post(CacheableMixin, GeoObject):
    # __supported_types__ = [Circle, ContactInformation]

    class States(CustomEnum):
        DRAFT = 0
        ACTIVE = 1
        ARCHIVED = 2
        DELETED_BY_SYSTEM = 3
        DELETED_BY_USER = 4
        DELETED_ON_CASCADE = 5
        DELETED_BY_STAFF = 6
        PENDING_ACTIVATION = 7
        SOLD = 8

    class ConditionType(CustomEnum):
        NONE = -1
        NEW = 0
        USED = 1
        NEEDS_FIXING = 2
        OPEN_BOX = 3
        REFURBISHED = 4

    class Types(CustomEnum):
        EVENT = 0
        POST = 1
        OFFER = 2
        QUESTION = 3
        RECOMMENDATION = 4
        ISSUE = 5

    objects = models.Manager.from_queryset(PostQuerySet)()
    current_posts = models.Manager.from_queryset(CurrentPostQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    author = models.ForeignKey(User, related_name='posts', on_delete=models.CASCADE)
    state = models.IntegerField(default=States.DRAFT, choices=States.as_user_friendly())
    category = models.ForeignKey('Category', blank=True, null=True, related_name='category', on_delete=models.CASCADE)
    title = models.TextField(blank=True, null=True)
    body = models.TextField(blank=True, null=True)
    content_type = models.ForeignKey(ContentType, blank=True, null=True, on_delete=models.SET_NULL)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey('content_type', 'content_uid')
    upload = models.ForeignKey(Upload, related_name='images', blank=True, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    rating = models.IntegerField(default=0, blank=True, null=True)
    attachments = models.ManyToManyField("PostAttachment", related_name='attachments')
    channel = models.ForeignKey(Channel, related_name='posts_channel', null=True, blank=True, on_delete=models.CASCADE)
    network = models.ForeignKey(Network, related_name='posts_network', null=True, blank=True, on_delete=models.CASCADE)

    role_details = JSONField(null=True, blank=True)
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)

    related_id = models.CharField(max_length=32, null=True, blank=True)
    shareable = models.BooleanField(default=True)
    commentable = models.BooleanField(default=True)
    contact_tags = models.ManyToManyField('users.Tag', related_name='post_tags', blank=True)
    tags = models.ManyToManyField('hashtags.HashTag', related_name='tags_posts', blank=True)
    mentioned_users = models.ManyToManyField(User, related_name='mentioned_users', blank=True)
    type = models.IntegerField(default=1, choices=Types.as_user_friendly())

    # For events
    cost = models.CharField(max_length=20, null=True, blank=True)
    link = models.URLField(max_length=255, blank=True, null=True)
    starts = models.DateTimeField(null=True, blank=True)
    ends = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(null=True, blank=True, max_length=20)
    email = models.CharField(null=True, blank=True, max_length=100)
    venue_name = models.CharField(null=True, blank=True, max_length=200)

    # For Offers
    price_high = models.DecimalField(max_digits=10, decimal_places=2, default=0, null=True, blank=True)
    public = models.BooleanField(default=False, null=True, blank=True)
    condition = models.IntegerField(default=-1, choices=ConditionType.as_user_friendly(), null=True, blank=True)
    fixed_price = models.BooleanField(default=True, null=True, blank=True)

    # For Questions
    show_results = models.BooleanField(default=False, null=True, blank=True)
    city = models.ForeignKey('geo.City', related_name='post_city', null=True, blank=True, on_delete=models.SET_NULL)
    collection_post = models.BooleanField(default=False, null=True, blank=True)
    welcome_post = models.BooleanField(default=False, null=True, blank=True)
    share_url = models.URLField(max_length=255, blank=True, null=True)

    start_url = models.URLField(max_length=1000, null=True, blank=True)
    join_url = models.URLField(max_length=500, null=True, blank=True)
    duration = models.CharField(max_length=20, null=True, blank=True)
    meeting_id = models.CharField(null=True, blank=True, max_length=200)
    recurrence = models.TextField(blank=True, null=True)
    meeting_password = models.CharField(null=True, blank=True, max_length=100)
    folder = models.ForeignKey('folders.Folder', null=True, blank=True, on_delete=models.CASCADE)
    last_comment = models.ForeignKey('generic.Comment', null=True, blank=True, on_delete=models.SET_NULL)

    @property
    def url(self):
        return "bulaapp://%ss/%s" % (self.content_type.model, self.content_uid)

    @property
    @cached
    def privacy(self):
        return formatted_privacy_settings(self)

    @classmethod
    def create_welcome_post(cls, member):
        network = member.network
        if not network or network.welcome is False:
            return None
        if not PostAttachment.objects.filter(member=member,
                                             type=PostAttachment.AttachmentTypes.MEMBER,
                                             post__type=cls.Types.RECOMMENDATION,
                                             post__author=member.user,
                                             post__network=member.network,
                                             post__state=cls.States.ACTIVE,
                                             post__welcome_post=True,
                                             post__category=Category.objects.get(slug='recommendations')
                                             ).exists():
            post = cls(type=cls.Types.RECOMMENDATION,
                       author=member.user,
                       network=member.network,
                       commentable=True,
                       shareable=True,
                       state=cls.States.ACTIVE,
                       welcome_post=True,
                       title=_('%(fullname)s  just joined! Welcome him.') % {
                           'fullname': member.user.profile.get_full_name},
                       category=Category.objects.get(slug='recommendations'))
            try:
                if member.member_role.role.default_content_privacy:
                    resp = json.loads(member.role_details)
                    post.content_privacy = json.dumps(
                        {member.member_role.role.default_content_privacy: resp[
                            member.member_role.role.default_content_privacy]})
            except:
                pass
            post.save()
            attachment = PostAttachment(post=post)
            attachment.member = member
            attachment.type = PostAttachment.AttachmentTypes.MEMBER
            attachment.save()
            return post
        return None

    @classmethod
    def create_channel_post(cls, channel):
        post = cls(type=cls.Types.POST,
                   author=channel.moderator,
                   network=channel.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE,
                   title=_('%(name)s  created on %(date)s') % {
                       'name': channel.name, 'date': channel.created.date()},
                   channel=channel,
                   body=channel.description,
                   content_privacy=channel.content_privacy,
                   custom_privacy=channel.custom_privacy,
                   category=Category.objects.get(slug='announcements'))
        post.save()
        if channel.logo:
            attachment = PostAttachment(post=post,
                                        upload=channel.logo,
                                        type=PostAttachment.AttachmentTypes.PHOTO.value)
            attachment.save()
        return post

    @classmethod
    def create_folder_post(cls, folder):
        from folders.models import FolderContents
        post = cls(type=cls.Types.POST,
                   author=folder.user,
                   network=folder.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE,
                   channel=folder.channel,
                   body=folder.description or '',
                   content_privacy=folder.content_privacy,
                   custom_privacy=folder.custom_privacy,
                   collection_post=True,
                   category=Category.objects.get(slug='announcements'))
        if folder.collaboration:
            title = _('%(user)s wants to collaborate with you for %(folder)s') % {
                'user': folder.user.profile.get_full_name, 'folder': folder.name}
        else:
            title = _('%(user)s wants to share collection %(folder)s') % {
                'user': folder.user.profile.get_full_name, 'folder': folder.name}
        post.title = title
        post.save()
        attachment = FolderContents(folder=folder, content=post, user=folder.user)
        attachment.content_privacy = post.content_privacy
        attachment.custom_privacy = post.custom_privacy
        attachment.channel = post.channel
        attachment.save()
        return post

    @classmethod
    def create_todolist_post(cls, folder):
        from folders.models import FolderContents, Folder
        from issues.models import Issue, ToDo
        title = ''
        body = ''
        post = cls(type=cls.Types.POST,
                   author=folder.user,
                   network=folder.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE,
                   channel=folder.channel,
                   body=folder.description or '',
                   content_privacy=folder.content_privacy,
                   custom_privacy=folder.custom_privacy,
                   collection_post=False,
                   folder=folder,
                   category=Category.objects.get(slug='status'))
        if not folder.visible:
            post.custom_privacy = [folder.user_id]
        d = datetime.now()
        start = d - timedelta(days=d.weekday())
        end = start + timedelta(days=6)
        if folder.repeat_cycle == Folder.RepeatCycles.DAILY:
            title += 'Tasks for %s' % d.strftime("%A %d. %B %Y")
        elif folder.repeat_cycle == Folder.RepeatCycles.WEEKLY:
            title += 'Tasks for this week ' + '%s %s-%s' % (calendar.month_name[d.month], start.day, end.day)
        elif folder.repeat_cycle == Folder.RepeatCycles.MONTHLY:
            title += 'Tasks for this month %s' % calendar.month_name[d.month]
        elif folder.repeat_cycle == Folder.RepeatCycles.ONE_OFF:
            title += 'Tasks for %s' % folder.one_off.strftime("%A %d. %B %Y")
        if not title:
            title = folder.name
        post.title = title
        if FolderContents.objects.filter(folder=folder, content_type=ContentType.objects.get_for_model(Issue)).exists():
            todo_uids = FolderContents.objects.filter(
                folder=folder,
                content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
            todos = ToDo.objects.filter(uid__in=todo_uids)
            today_item_count = todos.filter(status=Issue.Status.OPEN, closed_date__date=datetime.now().date()).count()
            this_week_item_count = todos.filter(status=Issue.Status.OPEN, closed_date__date=end.date()).count()
            month_end_date = datetime(d.year, d.month, calendar.monthrange(d.year, d.month)[-1]).date()
            this_month_item_count = todos.filter(status=Issue.Status.OPEN, closed_date__date=month_end_date).count()
            if folder.channel:
                body = folder.channel.name + ' has'
            else:
                body = 'Team has'

            if today_item_count > 0:
                body += '%s items to complete today,' % today_item_count
            if this_week_item_count > 0:
                body += '%s items to complete this week,' % this_week_item_count
            if this_month_item_count > 0:
                body += '%s items to complete this month.' % this_month_item_count
            if body.strip() != 'Team  has':
                post.body = body

        post.save()
        attachment = FolderContents(folder=folder, content=post, user=folder.user)
        attachment.content_privacy = post.content_privacy
        attachment.custom_privacy = post.custom_privacy
        attachment.channel = post.channel
        attachment.save()

        if folder.network and folder.network.reminder_settings:
            settings = json.loads(folder.network.reminder_settings)
            if 'time_zone' in settings and Timezone.objects.filter(name=settings['time_zone']).first():
                tz_info = Timezone.objects.filter(name=settings['time_zone']).first()
                one_off = datetime.now(tz_info.as_pytz_timezone)
            else:
                one_off = datetime.now()
            hour = int(settings['work_day_starts']) if 'work_day_starts' in settings else 0
            if folder.repeat_cycle == Folder.RepeatCycles.DAILY:
                one_off = one_off = one_off.replace(hour=hour, minute=0, second=0) + timedelta(days=1)
            elif folder.repeat_cycle == Folder.RepeatCycles.WEEKLY:
                if settings.get('week_start'):
                    week_day = list(calendar.day_name).index(settings['week_start'].capitalize())
                    one_off = cls.next_weekday(cls(), one_off, week_day).replace(hour=hour, minute=0, second=0)
            elif folder.repeat_cycle == Folder.RepeatCycles.MONTHLY:
                if settings.get('month_start'):
                    one_off = one_off.replace(
                        day=int(settings['month_start']), hour=hour, minute=0, second=0) + relativedelta(months=1)
            if folder.repeat_cycle != Folder.RepeatCycles.ONE_OFF:
                folder.one_off = one_off.astimezone(pytz.utc)
                folder.save()
        return post

    @property
    @cached
    def attachment_type(self):
        if self.attachments.all().first():
            return PostAttachment.AttachmentTypes.to_camel_case(self.attachments.all().first().type)
        return None

    @property
    @cached
    def post_uid(self):
        return str(self.uid)

    @property
    @cached
    def member_id(self):
        return self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER).first().member.uid if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER).exists() else None

    @property
    @cached
    def title_with_category(self):
        if self.network and self.network.post_category_title:
            return '(%(category)s) %(title)s' % {'category': self.category.name,
                                                 'title': self.title if self.title else ''}
        return self.title

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': user.profile.get_full_name} for user in
                    User.objects.filter(id__in=self.custom_privacy)]
        return None

    @property
    @cached
    def attachments(self):
        return PostAttachment.objects.filter(post=self)

    @property
    def photos(self):
        return Upload.objects.filter(id__in=self.attachments.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False).values_list('upload', flat=True))

    @property
    @cached
    def photo_attachments(self):
        return [{'image': photo.upload.serialized_data} for photo in self.attachments.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False)] \
            if self.attachments.filter(type=PostAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False).exists() \
            else None

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data['thumbnails']['112']
        elif self.upload:
            return self.upload.serialized_data['thumbnails']['112']
        return None

    @property
    @cached
    def url_attachments(self):
        return [{'url': i.url, 'preview': i.preview} for i in self.attachments.filter(
            type=PostAttachment.AttachmentTypes.URL.value, url__isnull=False)]

    @property
    def member_attachments(self):
        return self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER.value).first().member.serialized_data if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER.value).exists() else None

    @property
    @cached
    def location_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.LOCATION.value).first().location.serialized_data] \
            if self.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value).exists() \
            else None

    @property
    @cached
    def doc_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.DOC.value).first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.DOC.value).exists() \
            else None

    @property
    @cached
    def audio_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.AUDIO.value).first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.AUDIO.value).exists() \
            else None

    @property
    @cached
    def video_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.VIDEO.value).first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.VIDEO.value).exists() \
            else None

    @property
    @cached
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

    @property
    @cached
    def vote_count(self):
        if self.choices.exists():
            return self.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
        return 0

    @property
    @cached
    def votes_formatted(self):
        from network_settings.models import Role, Department
        from geo.models import City
        votes = self.vote_count
        if votes == 1:
            formatted_value = _('%s Vote') % votes
        else:
            formatted_value = _('%s Votes') % votes
        if self.content_privacy:
            content_privacy = self.content_privacy
            if not isinstance(content_privacy, dict):
                content_privacy = json.loads(content_privacy)
            if content_privacy.get('role'):
                role = content_privacy.get('role')
                if Role.objects.filter(slug=role).exists():
                    role = Role.objects.filter(slug=role).first().name
                else:
                    role = role.title()
                formatted_value += _(' - Open to %s') % role
            elif content_privacy.get('department'):
                department = Department.objects.filter(
                    uid=content_privacy.get('department')).first().name if Department.objects.filter(
                    uid=content_privacy.get('department')).exists() else None
                formatted_value += _(' - Open to %s') % department
            elif content_privacy.get('classmates'):
                year, department = content_privacy.get('classmates').split('-')
                department = Department.objects.filter(
                    uid=department).first().name if Department.objects.filter(
                    uid=department).exists() else None
                year_department = '%s-%s' % (year, department)
                formatted_value += _(' - Open to %s') % year_department
            elif content_privacy.get('location'):
                location_uid = content_privacy.get('location')
                location = City.objects.filter(
                    uid=location_uid).first().name if City.objects.filter(
                    uid=location_uid).exists() else None
                formatted_value += _(' - Open to %s') % location
        elif self.channel:
            formatted_value = _('%(vote)s Votes - Open to %(channel)s') % {
                'vote': votes, 'channel': self.channel.name}
        else:
            if self.custom_privacy:
                formatted_value = _('%s Votes - Open to you') % votes
            else:
                formatted_value = _('%s Votes - Open to everyone') % votes
        return formatted_value

    def welcome_count(self, user):
        if self.welcome_post:
            from generic.models import Welcome
            if self.attachments.filter(type=PostAttachment.AttachmentTypes.MEMBER.value).first():
                content = self.attachments.filter(type=PostAttachment.AttachmentTypes.MEMBER.value).first().member
                return Welcome.summary_count_for_user(content, user)
        return None

    @property
    def location_name(self):
        name = None
        if self.city:
            name = self.city.name
        if self.venue_name:
            name = self.venue_name
        if self.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).exists():
            name = self.attachments.filter(
                type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).first().location.name
        return name

    @property
    def translated_condition(self):
        if self.condition == -1:
            return _('None')
        elif self.condition == 0:
            return _('New')
        elif self.condition == 1:
            return _('Used')
        elif self.condition == 2:
            return _('Needs Fixing')
        elif self.condition == 3:
            return _('Open Box')
        elif self.condition == 4:
            return _('Refurbished')

        return None

    # def get_cache_associated_values(self):
    #     return [self.state, self.category, self.title, self.body]

    def save(self, *args, **kwargs):
        from folders.models import FolderContents
        super(Post, self).save(*args, **kwargs)
        FolderContents.objects.filter(
            content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).update(
            modified=self.modified, content_privacy=self.content_privacy, custom_privacy=self.custom_privacy,
            channel=self.channel)
        self.delete_from_cache()

    # #
    # # Generic models and counts

    @property
    def comments(self):
        from generic.models import Comment
        return Comment.for_content(self).order_by('-created')

    @property
    def likes(self):
        from generic.models import Like
        return Like.for_content(self).order_by('-created')
    #
    # @property
    # def bookmarks(self):
    #     from generic.models import Bookmark
    #     return Bookmark.for_content(self)

    @property
    def flags(self):
        from generic.models import Flag
        return Flag.for_content(self)

    @property
    def rsvps(self):
        from generic.models import RSVP
        return RSVP.for_content(self)

    @property
    def rsvp_count(self):
        return self.rsvps.count()

    @property
    def rsvp_yes_count(self):
        return self.rsvps.filter(attending=1).count()

    @property
    def rsvp_no_count(self):
        return self.rsvps.filter(attending=0).count()

    @property
    def rsvp_maybe_count(self):
        return self.rsvps.filter(attending=2).count()

    # def get_gallery(self, user=None):
    #     """Returns all galley items linked to the post"""

    #     from uploads.models import Gallery, GalleryItem
    #     galley = Gallery.objects.filter(
    #         content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).first()
    #     if self.photos and galley:
    #         uploads = self.photos
    #         images = GalleryItem.objects.filter(gallery=galley, image__in=uploads).order_by('image__created')
    #         if user:
    #             images = images.annotate_for_user(user).order_by('image__created')
    #             return [image.simplified_for_user(user) for image in images]
    #         else:
    #             return [image.simplified for image in images]
    #     return [{'image': i.simplified} for i in self.photos] if self.photos else None

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
        msg.save()

    def delete(self, *args, **kwargs):
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
        super(Post, self).delete(*args, **kwargs)


class PostAttachment(models.Model):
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
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    type = models.IntegerField(default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly())
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    url = models.URLField(null=True, blank=True, max_length=500)
    # pdf = models.FileField(null=True, blank=True)
    preview = JSONField(null=True, blank=True)
    location = models.ForeignKey('network_settings.Location', null=True, blank=True, on_delete=models.CASCADE)
    member = models.ForeignKey('networks.Member', null=True, blank=True, on_delete=models.CASCADE)

    def __unicode__(self):
        return self.post.title if self.post.title else self.post.body

    # class Meta:
    #     db_table = 'posts_post_attachments'

    # @property
    # def simplified(self):
    #     # Make sure not to fail if there's an error
    #     simple = {
    #         "uid": str(self.uid),
    #         "image": self.upload.simplified
    #     }
    #     return simple

    # @property
    # def summarized(self):
    #     summary = self.simplified
    #     return summary


class Category(models.Model):
    """
    Categories to sort the posts.
    """
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50)
    service_category = models.BooleanField(default=False)
    type = models.IntegerField(default=1, choices=Post.Types.as_user_friendly())

    def __unicode__(self):
        return '%s - %s' % (self.name, Post.Types.to_slug(self.type))

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ('type',)
        # db_table = 'posts_category'

    @property
    def serialized_data(self):
        from posts.serializers import CategorySerializer
        return CategorySerializer(instance=self).data

    # @property
    # def simplified(self):
    #     return {
    #         'name': self.name,
    #         'slug': self.slug,
    #         'serviceCategory': self.service_category
    #     }

    # @property
    # def summarized(self):
    #     return self.simplified


# def update_socket(sender, instance, created, raw, **kwargs):
#         """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

#         import pika
#         from django.conf import settings

#         # Start the connection
#         parameters = pika.URLParameters(settings.BROKER_URL)
#         connection = pika.BlockingConnection(parameters)

#         channel = connection.channel()

#         body = json.dumps({"type": "create", "postId": str(instance.uid), "networkId": str(instance.network_id)})
#         # channel.exchange_declare(exchange=uri, exchange_type='direct')
#         channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
#         channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)

#         connection.close()


# def update_socket_post_delete(sender, instance, **kwargs):
#         """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

#         # if created:
#         import pika
#         from django.conf import settings
#         from folders.models import FolderContents
#         from generic.models import Comment

#         InAppNotifications.objects.filter(content_uid=instance.uid).delete()
#         comment_uids = Comment.objects.filter(content_uid=instance.uid).values_list('uid', flat=True)
#         InAppNotifications.objects.filter(content_uid__in=[str(i) for i in comment_uids]).delete()
#         Comment.objects.filter(content_uid=instance.uid).delete()
#         FolderContents.objects.filter(content_uid=instance.uid).delete()

#         # Start the connection
#         parameters = pika.URLParameters(settings.BROKER_URL)
#         connection = pika.BlockingConnection(parameters)

#         channel = connection.channel()

#         body = json.dumps({"type": "delete", "postId": str(instance.uid), "networkId": str(instance.network_id)})
#         # channel.exchange_declare(exchange=uri, exchange_type='direct')
#         channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
#         channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)

#         connection.close()

# post_save.connect(update_socket, sender=Post, dispatch_uid='update_socket_io')

# post_delete.connect(update_socket_post_delete, sender=Post, dispatch_uid='update_socket_io_post_delete')


class Choice(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    # question = models.ForeignKey(Question, related_name='question_choices')
    post = models.ForeignKey(Post, related_name='choices', on_delete=models.CASCADE)
    choice = models.CharField(max_length=250)
    votes = models.IntegerField(default=0)
    order = models.SmallIntegerField(default=0)

    class Meta:
        ordering = ('order',)

    def __unicode__(self):
        return self.choice

    # @property
    # # @cached
    # def simplified(self):
    #     summary = {
    #         'uid': self.uid,
    #         'choice': self.choice
    #     }
    #     return summary

    # @property
    # def summarized(self):
    #     summarized = self.simplified
    #     summarized['votes'] = self.votes
    #     summarized['order'] = self.order
    #     summarized['percentage'] = self.vote_percentage
    #     return summarized

    # @property
    # def vote_percentage(self):
    #     if self.votes:
    #         sum_of_votes = self.post.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
    #         return (float(self.votes) / float(sum_of_votes)) * 100
    #     return 0

    # def get_cache_associated_values(self):
    #     return [self.votes, self.order, self.choice]

    # def save(self, *args, **kwargs):
    #     super(Choice, self).save(*args, **kwargs)
    #     self.delete_from_cache()


class Vote(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='votes', on_delete=models.CASCADE)
    choice = models.ForeignKey(Choice, related_name='choices', on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('created',)
        unique_together = ('user', 'choice')

    def __unicode__(self):
        return self.choice.choice

    # @property
    # # @cached
    # def simplified(self):
    #     summary = {
    #         'uid': self.uid,
    #         'choice': self.choice.summarized,
    #         'created': self.created
    #     }

    #     try:
    #         profile = Profile.objects.get(user=self.user)
    #         author_info = profile.summarized
    #     except:
    #         author_info = self.serialize_user(self.user)
    #     summary['user'] = author_info

        # return summary

    # @property
    # def summarized(self):
    #     return self.simplified

    # def serialize_user(self, user):
    #     """Utility method to serialized broken users"""
    #     from django.core.urlresolvers import reverse
    #     return {
    #         'username': user.username,
    #         'name': user.profile.get_full_name,
    #         'resourceUri': reverse('users-detail', args=(),
    #                                kwargs={'username': user.username})
    #     }

    # @property
    # def network(self):
    #     try:
    #         return self.choice.question.network
    #     except:
    #         return None

    # @property
    # def create_rewards(self):
    #     from payments.models import Reward, RewardTrigger
    #     from networks.models import Member
    #     reward_trigger = RewardTrigger.objects.filter(trigger='vote').first()
    #     member = None
    #     if self.network:
    #         if RewardTrigger.objects.filter(context_uid=str(self.network.uid), trigger='vote',
    # context=RewardTrigger.Contexts.CIRCLE).exists():
    #             reward_trigger = RewardTrigger.objects.filter(context_uid=str(self.network.uid), trigger='vote',
    #                                                           context=RewardTrigger.Contexts.CIRCLE).first()
    #             member = Member.objects.filter(network=self.network, user=self.user).first()
    #     if reward_trigger:
    #         Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
    #                               context=reward_trigger.context, condition_table=self, member=member)


# def increment_vote(sender, instance, created, raw, **kwargs):
#     if created and not raw and instance.choice:
#         instance.choice.votes = instance.choice.votes + 1
#         instance.choice.save()


# def decrement_vote(sender, instance, using, **kwargs):
#     if instance.choice and instance.choice.votes:
#         instance.choice.votes = instance.choice.votes - 1
#         instance.choice.save()

# post_save.connect(increment_vote, sender=Vote, dispatch_uid='questions.models.increment_vote')
# post_delete.connect(decrement_vote, sender=Vote, dispatch_uid="decrement_vote_signal")
