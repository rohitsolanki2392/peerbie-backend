# import pytz
import calendar
import json
import uuid
from django.db import models
from datetime import datetime, timedelta
# from dateutil.relativedelta import relativedelta
# from django.db.models.signals import post_save, post_delete
from django.contrib.auth.models import User
from django.contrib.postgres.fields import ArrayField, JSONField
from django.dispatch import receiver

from utils.datastructures import SortedDict
from django.contrib.postgres.search import SearchVector, SearchQuery
from django.utils.translation import ugettext as _
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.db.models import QuerySet, Sum
from uploads.models import Upload
from django.contrib.gis.db import models as gismodels
from django.db.models.signals import post_save, post_delete, pre_delete

# from api.interfaces import ISerializable
from networks.models import Channel, Network, UserActivityLog
# from cache.mixins import CacheableMixin
# from utils.models import ListField
from notifications.models import InAppNotifications
from utils.datastructures import CustomEnum
from utils.cache.mixins import CacheableMixin
from utils.cache.utils import cached
# from geo.models import Timezone
from users.models import get_user_full_name
from utils.datastructures import formatted_privacy_settings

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

        # from networks.models import Member
        post_ct = ContentType.objects.get_for_model(Post)
        # member_ct = ContentType.objects.get_for_model(Member)

        return self.extra(select=SortedDict([
                          # ('rel_like', 'select uid from generic_like where \
                          #    generic_like.post_id = posts_post.uid\
                          #    and generic_like.user_id=%s limit 1'),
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
                          # ('rel_vote', 'select "posts_vote"."uid" from "posts_vote" \
                          #    where ("posts_vote"."user_id" = %s and "posts_vote"."choice_id" \
                          #    in (select U0."uid" from "posts_choice" U0 where U0."post_id" = posts_post.uid)) \
                          #    limit 1'),
                          # ('rel_choice', 'select "posts_vote"."choice_id" from "posts_vote" \
                          #    where ("posts_vote"."user_id" = %s and "posts_vote"."choice_id" \
                          #    in (select U0."uid" from "posts_choice" U0 where U0."post_id" = posts_post.uid)) \
                          #    limit 1'),
                          ('rel_muted', 'select uid from notifications_usercontentnotification nu where \
                            nu.content_uid=posts_post.uid \
                            and nu.content_type_id=%s \
                            and nu.user_id=%s limit 1'),
                          # ('rel_welcome', 'select gw.uid from generic_welcome gw inner join \
                          #    posts_postattachment ppt ON gw.content_uid = ppt.member_id \
                          #    and ppt.post_id=posts_post.uid inner join posts_post on ppt.post_id=posts_post.uid \
                          #    and gw.content_type_id=%s \
                          #    and gw.user_id=%s limit 1'),
                          # ('rel_reminder', 'select uid from generic_reminder where \
                          #    generic_reminder.content_uid=posts_post.uid \
                          #    and generic_reminder.content_type_id=%s \
                          #    and generic_reminder.user_id=%s limit 1'),
                          ]),
                          select_params=(post_ct.pk, user.pk,
                                         post_ct.pk, user.pk, post_ct.pk, user.pk,
                                         post_ct.pk, user.pk))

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

    def with_pinned_post(self, network_id):
        return self.extra(select=SortedDict([
            ('pinned', 'select case when networks_network.pinned_post_id is not null and \
                             networks_network.pinned_post_id = posts_post.uid then 1 else 0 end \
                             as pinned from networks_network where networks_network.uid=%s and \
                             networks_network.pinned_post_id is not null limit 1'),
        ]), select_params=(network_id,))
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
        return queryset.exclude(state=Post.States.ARCHIVED.value).order_by('-modified')


class Post(GeoObject, CacheableMixin):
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
        MEETING = 6

    class MeetingStatus(CustomEnum):
        SCHEDULED = 1
        STARTED = 2
        ENDED = 3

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
    meeting_status = models.IntegerField(default=1, choices=MeetingStatus.as_user_friendly())

    folder = models.ForeignKey('folders.Folder', null=True, blank=True, on_delete=models.CASCADE)
    last_comment = models.ForeignKey(
        'generic.Comment',
        related_name="last_comment", null=True, blank=True, on_delete=models.SET_NULL)
    summarized = JSONField(null=True, blank=True)
    member = models.ForeignKey('networks.Member', null=True, blank=True, on_delete=models.SET_NULL)
    visible_users = models.ManyToManyField(User, blank=True)
    visited_users = models.ManyToManyField(User, blank=True, related_name='post_seen_users')

    project_post = models.BooleanField(default=False, null=True, blank=True)
    project = models.ForeignKey('issues.Project', null=True, blank=True, on_delete=models.CASCADE)
    section = models.ForeignKey('generic.Section', null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        indexes = [models.Index(fields=['network'])]

    @property
    @cached
    def url(self):
        return "bulaapp://%ss/%s" % (self.content_type.model, self.content_uid)

    @property
    @cached
    def user(self):
        return self.author

    @classmethod
    def create_welcome_post(cls, member):
        network = member.network
        if member.member_role.role.slug == 'external':
            return None
        if not network or network.welcome is False:
            return None
        if not PostAttachment.objects.filter(member=member,
                                             type=PostAttachment.AttachmentTypes.MEMBER.value,
                                             post__type=cls.Types.RECOMMENDATION.value,
                                             post__author=member.user,
                                             post__network=member.network,
                                             post__state=cls.States.ACTIVE.value,
                                             post__welcome_post=True,
                                             post__category=Category.objects.get(slug='recommendations')
                                             ).exists():

            post = cls(type=cls.Types.RECOMMENDATION.value,
                       author=member.user,
                       network=member.network,
                       commentable=True,
                       shareable=True,
                       state=cls.States.ACTIVE.value,
                       welcome_post=True,
                       title=_('%(fullname)s  just joined! Welcome him.') % {
                           'fullname': get_user_full_name(member.user)},
                       category=Category.objects.get(slug='recommendations'))
            try:
                if member.role.slug == 'external':
                    post.content_privacy = {"role": "external"}
                else:
                    if member.member_role.role.default_content_privacy:
                        resp = member.role_details
                        post.content_privacy = {member.member_role.role.default_content_privacy: resp[
                            member.member_role.role.default_content_privacy]}
            except:
                pass
            # if member.member.all().count() == 1:
            #     post.channel = member.member.first().channel
            post.save()
            post.summarized = post.get_serialized_data
            post.update_related_counts
            post.save()
            attachment = PostAttachment(post=post)
            attachment.member = member
            attachment.type = PostAttachment.AttachmentTypes.MEMBER.value
            attachment.save()
            return post
        return None

    @classmethod
    def create_channel_post(cls, channel):
        post = cls(type=cls.Types.POST.value,
                   author=channel.moderator,
                   network=channel.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE.value,
                   title=_('You can join %(name)s that is created on %(date)s') % {  # 'Thursday, November 26'
                       'name': channel.name, 'date': "{0} {1} {2}".format(_(channel.created.strftime("%A")),
                                                                          _(channel.created.strftime("%B")),
                                                                          _(channel.created.strftime("%d")))},

                   channel=channel,
                   body=channel.description,
                   content_privacy=channel.content_privacy,
                   custom_privacy=channel.custom_privacy,
                   category=Category.objects.get(slug='announcements'))
        post.save()
        post.summarized = post.get_serialized_data
        post.update_related_counts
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
        post = cls(type=cls.Types.POST.value,
                   author=folder.user,
                   network=folder.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE.value,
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
        post.summarized = post.get_serialized_data
        post.update_related_counts
        post.save()
        attachment = FolderContents(folder=folder, content=post, user=folder.user)
        attachment.content_privacy = post.content_privacy
        attachment.custom_privacy = post.custom_privacy
        attachment.channel = post.channel
        attachment.save()
        return post

    def next_weekday(self, d, weekday):
        days_ahead = weekday - d.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        return d + timedelta(days_ahead)

    @classmethod
    def create_todolist_post(cls, folder):
        from folders.models import FolderContents, Folder
        # from issues.models import Issue, ToDo
        if not folder.status_post:
            return None
        # title = '%s ' % folder.name
        # body = ''
        post = cls(type=cls.Types.POST.value,
                   author=folder.user,
                   network=folder.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE.value,
                   channel=folder.channel,
                   body=_('Click below to see task lists.'),
                   content_privacy=folder.content_privacy,
                   custom_privacy=folder.custom_privacy,
                   collection_post=False,
                   folder=folder,
                   category=Category.objects.get(slug='status'))
        if not folder.visible:
            post.custom_privacy = [folder.user_id]
        d = datetime.now()
        # start = d - timedelta(days=d.weekday())
        # end = start + timedelta(days=6)
        if folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
            post.starts = d
            # title = _('%(title)s dashboard for %(day)s') % {
            #     "title": title, "day": "{0} {1} {2}".format(
            #         d.strftime("%d"),
            #         _(calendar.month_name[d.month]), _(d.strftime("%A")))}
        elif folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
            start = d - timedelta(days=d.weekday())
            # title += _('dashboard for this week %(month)s %(start_day)s-%(end_day)s') % {
            #     "month": _(calendar.month_name[d.month]),
            #     "start_day": start.day, "end_day": end.day}
            post.starts = start
        elif folder.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
            post.starts = d.replace(day=1)
            # title += _('dashboard for this month %(month)s') % {"month": calendar.month_name[d.month]}
        elif folder.repeat_cycle == Folder.RepeatCycles.ONE_OFF.value and folder.one_off:
            # title += _('dashboard for %(one_off)s') % {
            #     "one_off": "{0} {1}. {2} {3}".format(
            #         _(folder.one_off.strftime("%A")),
            #         _(folder.one_off.strftime("%d")),
            #         _(folder.one_off.strftime("%B")),
            #         _(folder.one_off.strftime("%Y")))}
            post.created = post.modified = folder.one_off
        post.title = _("Collaboration Post")
        post.body = _("Team check in/out, task status and discussions")
        # if FolderContents.objects.filter(
        #          folder=folder, content_type=ContentType.objects.get_for_model(Issue)).exists():
        #     todo_uids = FolderContents.objects.filter(
        #         folder=folder,
        #         content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
        #     todos = ToDo.objects.filter(uid__in=todo_uids)
        #     today_item_count = todos.filter(
        #         status=Issue.Status.OPEN.value, repeat_cycle=ToDo.RepeatCycles.DAILY.value).count()
        #     this_week_item_count = todos.filter(
        #         status=Issue.Status.OPEN.value, repeat_cycle=ToDo.RepeatCycles.WEEKLY.value).count()
        #     this_month_item_count = todos.filter(
        #         status=Issue.Status.OPEN.value, repeat_cycle=ToDo.RepeatCycles.MONTHLY.value).count()
        #     if folder.channel:
        #         body = folder.channel.name + ' has'
        #     else:
        #         body = 'Team has'kk

        #     if today_item_count > 0:
        #         body += '%s items to complete today,' % today_item_count
        #     if this_week_item_count > 0:
        #         body += '%s items to complete this week,' % this_week_item_count
        #     if this_month_item_count > 0:
        #         body += '%s items to complete this month.' % this_month_item_count
        #     if body.strip() != 'Team  has':
        #         post.body = body

        if folder.archived:
            post.state = post.States.ARCHIVED.value
        post.save()
        post.summarized = post.get_serialized_data
        post.update_related_counts
        post.save()
        attachment = FolderContents(folder=folder, content=post, user=folder.user)
        attachment.content_privacy = post.content_privacy
        attachment.custom_privacy = post.custom_privacy
        attachment.channel = post.channel
        attachment.save()
        folder.delete_from_cache()

        # if folder.network and folder.network.reminder_settings:
        #     settings = folder.network.reminder_settings
        #     if 'time_zone' in settings and Timezone.objects.filter(name=settings['time_zone']).first():
        #         tz_info = Timezone.objects.filter(name=settings['time_zone']).first()
        #         one_off = datetime.now(tz_info.as_pytz_timezone)
        #     else:
        #         one_off = datetime.now()
        #     hour = int(settings['work_day_starts']) if 'work_day_starts' in settings else 0
        #     if folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
        #         one_off = one_off = one_off.replace(hour=hour, minute=0, second=0) + timedelta(days=1)
        #     elif folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
        #         if settings.get('week_start'):
        #             week_day = list(calendar.day_name).index(settings['week_start'].capitalize())
        #             one_off = cls.next_weekday(cls(), one_off, week_day).replace(hour=hour, minute=0, second=0)
        #     elif folder.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
        #         if settings.get('month_start'):
        #             one_off = one_off.replace(
        #                 day=int(settings['month_start']), hour=hour, minute=0, second=0) + relativedelta(months=1)
        #     # if folder.repeat_cycle != Folder.RepeatCycles.ONE_OFF.value:
        #     #     folder.one_off = one_off.astimezone(pytz.utc)
        #     #     folder.save()
        return post

    @classmethod
    def create_project_post(cls, project, section, todo_count=0):
        post = cls(type=cls.Types.POST.value,
                   author=project.user,
                   network=project.network,
                   commentable=True,
                   shareable=True,
                   state=cls.States.ACTIVE.value,
                   title=_('🎉 Congrats! A milestone is reached! '),

                   channel=project.channel,
                   body=_("Congratulations team 🎉 %(section)s in %(project)s is reached.")  % {
                       "section": section.name, "project": project.name},
                   content_privacy=project.content_privacy,
                   custom_privacy=project.custom_privacy,
                   category=Category.objects.get(slug='announcements'),
                   section=section,
                   )
        post.save()
        post.summarized = post.get_serialized_data
        # post.summarized["section"] = {"name": section.name, "uid": str(section.uid), "total_tasks": todo_count}
        post.update_related_counts
        post.project_post = True
        post.project = project
        post.save()
        return post

    # @property
    # @cached
    # def attachment_type(self):
    #     if self.attachments.all().first():
    #         return PostAttachment.AttachmentTypes.to_slug(self.attachments.all().first().type)
    #     return None

    @property
    @cached
    def post_uid(self):
        return str(self.uid)

    @property
    # @cached
    def author_basic(self):
        from users.serializers import UserSerializer
        return UserSerializer(self.author, network=self.network, user=self.author, property='simplified').data

    @property
    # @cached
    def get_author(self):
        from users.serializers import UserSerializer
        return UserSerializer(self.author, network=self.network, user=self.author).data

    # @property
    # @cached
    # def member_id(self):
    #     return self.attachments.filter(
    #         type=PostAttachment.AttachmentTypes.MEMBER.value).values('member_id').first()['member_id'] \
    #         if self.attachments.filter(
    #         type=PostAttachment.AttachmentTypes.MEMBER.value).exists() else None

    @property
    # @cached
    def title_with_category(self):
        if self.network and self.network.post_category_title:
            return '(%(category)s) %(title)s' % {'category': self.category.name,
                                                 'title': self.title if self.title else ''}
        return self.title

    @property
    @cached
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': get_user_full_name(user)} for user in
                    User.objects.filter(id__in=self.custom_privacy).only('id', 'username', 'first_name', 'last_name')]
        return None

    @property
    @cached
    def attachments(self):
        return PostAttachment.objects.filter(post=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(id__in=self.attachments.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False).values_list('upload', flat=True))

    @property
    @cached
    def photo_attachments(self):
        return [{'image': photo.upload.serialized_data} for photo in self.attachments.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False).only('uid', 'upload')] \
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
        return [{'url': i['url'], 'preview': i['preview']} for i in self.attachments.filter(
            type=PostAttachment.AttachmentTypes.URL.value, url__isnull=False).values('url', 'preview')]

    @property
    @cached
    def member_attachments(self):
        return self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER.value).select_related(
                'member').only('member').first().member.serialized_data if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER.value).exists() and self.attachments.filter(
            type=PostAttachment.AttachmentTypes.MEMBER.value).select_related(
                'member').only('member').first().member else None

    @property
    @cached
    def location_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.LOCATION.value).select_related(
            'location').first().location.serialized_data] \
            if self.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value).exists() \
            else None

    @property
    @cached
    def doc_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.DOC.value).select_related(
            'upload').first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.DOC.value).exists() \
            else None

    @property
    @cached
    def audio_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.AUDIO.value).select_related(
            'upload').first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.AUDIO.value).exists() \
            else None

    @property
    @cached
    def video_attachments(self):
        return [self.attachments.filter(
            type=PostAttachment.AttachmentTypes.VIDEO.value).select_related(
            'upload').first().upload.serialized_data] if self.attachments.filter(
            type=PostAttachment.AttachmentTypes.VIDEO.value).exists() \
            else None

    @property
    @cached
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response
        # if self.upload_id:
        #     response['image'] = self.upload.serialized_data
        # el
        if self.photo_attachments:
            response['gallery'] = self.photo_attachments
        elif self.url_attachments:
            response['url'] = self.url_attachments
        elif self.member_attachments:
            response['member'] = self.member_attachments
        elif self.location_attachments:
            response['location'] = self.location_attachments
        elif self.doc_attachments:
            response['doc'] = self.doc_attachments
        elif self.audio_attachments:
            response['audio'] = self.audio_attachments
        elif self.video_attachments:
            response['video'] = self.video_attachments
        return response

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

    @property
    def get_pinned_post(self):
        return True if self.network and self.network.pinned_post_id == self.uid else False

    # def get_cache_associated_values(self):
    #     return [self.state, self.category, self.title, self.body]

    def save(self, *args, **kwargs):
        from folders.models import FolderContents
        super(Post, self).save(*args, **kwargs)
        self.save_visible_users()
        self.delete_from_cache()
        FolderContents.objects.filter(
            content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).update(
            modified=self.modified, content_privacy=self.content_privacy, custom_privacy=self.custom_privacy,
            channel=self.channel)
        # self.delete_from_cache()

    # #
    # # Generic models and counts

    @property
    @cached
    def comments(self):
        from generic.models import Comment
        if self.network:
            return Comment.objects.filter(post=self, network=self.network).order_by('-created')
        return Comment.objects.filter(post=self).order_by('-created')

    @property
    @cached
    def likes(self):
        from generic.models import Like
        if self.network:
            return Like.objects.filter(content_uid=self.uid, network=self.network).order_by('-created')
        return Like.objects.filter(content_uid=self.uid).order_by('-created')

    @property
    @cached
    def flags(self):
        from generic.models import Flag
        return Flag.for_content(self)

    @property
    # @cached
    def rsvps(self):
        from generic.models import RSVP
        return RSVP.for_content(self)

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
        msg.save()

    def delete(self, *args, **kwargs):
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(self), content_uid=self.pk).delete()
        super(Post, self).delete(*args, **kwargs)

    @property
    def get_hashtags(self):
        return [{'uid': str(tag.uid), 'name': tag.name, 'network': str(tag.network_id)} for tag in self.tags.all()]

    @property
    def get_todolist(self):
        if self.folder_id:
            summarized = {
                'archived': self.folder.archived,
                'repeat_cycle': self.folder.RepeatCycles.to_slug(self.folder.repeat_cycle)
                if self.folder.repeat_cycle else None,
                'name': self.folder.name,
                'uid': str(self.folder_id),
                'one_off': str(self.folder.one_off) \
                if self.folder.repeat_cycle == self.folder.RepeatCycles.ONE_OFF.value else None
            }

            return summarized
        return {}

    @property
    def get_location_name(self):
        if self.city_id:
            return self.city.name
        if self.venue_name:
            return self.venue_name
        if self.attachments.filter(type=PostAttachment.AttachmentTypes.LOCATION.value, location__isnull=False).exists():
            return self.attachments.filter(
                type=PostAttachment.AttachmentTypes.LOCATION.value,
                location__isnull=False).values('location__name').first()['location__name']
        return None

    @property
    @cached
    def get_active_members(self):
        if not UserActivityLog.objects.filter(post=self).exists():
            return 0
        return UserActivityLog.objects.filter(
            post=self, start_time__date=self.created.date(),
            network=self.network, end_time__isnull=True).count()

    @property
    @cached
    def get_total_members(self):
        if not UserActivityLog.objects.filter(post=self).exists():
            return 0
        return UserActivityLog.objects.filter(
            post=self, start_time__date=self.created.date(), network=self.network).count()

    @property
    @cached(timeout=1800)
    def get_serialized_data(self):
        from users.serializers import UserSerializer
        from generic.serializers import CommentSerializer
        from posts.serializers import ChoiceSerializer
        from issues.serializers import ProjectSerializer
        data = {
            'uid': str(self.uid),
            'author': self.get_author,
            'network': str(self.network_id),
            'body': self.body,
            'commentable': self.commentable,
            'condition': Post.ConditionType.to_slug(self.condition),
            'created': str(self.created),
            'custom_privacy': self.formatted_custom_privacy,
            'duration': str(self.duration),
            'ends': str(self.ends),
            'join_url': self.join_url,
            'meeting_id': self.meeting_id,
            'meeting_password': self.meeting_password,
            'meeting_status': self.meeting_status,
            'mentioned_users': UserSerializer(
                self.mentioned_users.select_related('profile').prefetch_related(
                    'profile__images').all(), many=True, property='_summarized', network=self.network).data,
            'pinned_post': self.get_pinned_post,
            'rating': self.rating,
            'share_url': self.share_url,
            'shareable': self.shareable,
            'show_results': self.show_results,
            'start_url': self.start_url,
            'starts': str(self.starts),
            'state': self.States.to_slug(self.state),
            'title': self.title,
            'hashtags': self.get_hashtags,
            'price': {
                'sellPrice': float(self.price_high) if self.price_high else 0,
                'fixed': self.fixed_price},
            'channel': self.channel.simplified if self.channel_id else None,
            'privacy': formatted_privacy_settings(self),
            'attachment_details': self.attachment_details,
            'content_privacy': self.content_privacy,
            'type': self.category.slug,
            'post_type': self.Types.to_slug(self.type),
            'todolist': self.get_todolist,
            'location_name': self.get_location_name,
            'last_comments': CommentSerializer(instance=self.last_comment).data if self.last_comment else None,
            'comment_count': self.comments.count(),
            'active_members': self.get_active_members,
            'total_members': self.get_total_members,
            'total_vote_count': self.choices.aggregate(sum_votes=Sum('votes'))['sum_votes'],
            'choices': ChoiceSerializer(self.choices.all(), many=True).data,
            'rsvp_count': self.rsvps.count(),
            'rsvp_maybe_count': self.rsvps.filter(attending=2).count(),
            'rsvp_no_count': self.rsvps.filter(attending=0).count(),
            'rsvp_yes_count': self.rsvps.filter(attending=1).count(),
            'section': {}

        }
        if self.project:
            data['project'] = ProjectSerializer(self.project).data
        return data

    @property
    def update_related_counts(self):
        from issues.models import ToDo
        from generic.models import Section, SectionAttachments
        counts = {'todolist': {}, 'project': {}}
        # self.modified = self.created
        if self.folder:
            todos = self.folder.todos
            open_todos = todos.filter(status=ToDo.Status.OPEN.value).count()

            if self.folder.repeat_cycle == self.folder.RepeatCycles.DAILY.value:
                closed_todos = todos.filter(
                    status=ToDo.Status.CLOSED.value, closed_date__date=self.created.date()).count()
            elif self.folder.repeat_cycle == self.folder.RepeatCycles.WEEKLY.value:
                end = self.created + timedelta(days=5)
                closed_todos = todos.filter(
                    status=ToDo.Status.CLOSED.value,
                    closed_date__date__range=[self.created.date(), end.date()]).count()
            elif self.folder.repeat_cycle == self.folder.RepeatCycles.MONTHLY.value:
                end = self.created + timedelta(days=30)
                closed_todos = todos.filter(
                    status=ToDo.Status.CLOSED.value,
                    closed_date__date__range=[self.created.date(), end.date()]).count()
            else:
                closed_todos = todos.filter(status=ToDo.Status.CLOSED.value).count()
            counts['todolist']['open_todos'] = open_todos
            counts['todolist']['closed_todos'] = closed_todos
            counts['todolist']['total_count'] =  closed_todos + open_todos
        else:
            counts['todolist']['open_todos'] = 0
            counts['todolist']['closed_todos'] = 0
            counts['todolist']['total_count'] = 0
        if self.project:
            counts['project']['total_count'] = self.project.total_count
            counts['project']['section_count'] = self.project.section_count
            counts['project']['total_estimate_time'] = self.project.total_elapsed_time
            counts['project']['total_elapsed_time'] = self.project.total_elapsed_time
            counts['project']['outcome_counts'] = self.project.outcome_counts
            section_projects = Section.objects.filter(network=self.network, project=self.project)
            count = 0
            for section in section_projects:
                if section.todos.count() == section.todos.filter(status=ToDo.Status.CLOSED.value).count():
                    count += 1
            counts['project']['section'] = {"total": section_projects.count(), "closed": count}
        else:
            counts['project']['total_count'] = 0
            counts['project']['section_count'] = 0
            counts['project']['total_estimate_time'] = 0
            counts['project']['total_elapsed_time'] = 0
            counts['project']['section'] = {"total": 0, "closed": 0}
            counts['project']['outcome_counts'] = {
                "happy": 0,
                "sad": 0,
                "neutral": 0,
            }
        counts['comment_count'] = self.comments.count()
        counts['active_members'] = UserActivityLog.objects.filter(
            post=self, start_time__date=self.created.date(),
            network=self.network, end_time__isnull=True).count()
        counts['total_members'] = UserActivityLog.objects.filter(
            post=self, start_time__date=self.created.date(), network=self.network).count()
        counts['total_vote_count'] = self.choices.aggregate(sum_votes=Sum('votes'))['sum_votes']
        counts['rsvp_count'] = self.rsvps.count()
        counts['rsvp_maybe_count'] = self.rsvps.filter(attending=2).count()
        counts['rsvp_no_count'] = self.rsvps.filter(attending=0).count()
        counts['rsvp_yes_count'] = self.rsvps.filter(attending=1).count()
        if self.summarized:
            self.summarized['counts'] = counts
        else:
            self.summarized = {}
            self.summarized['counts'] = counts
        return self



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
        PDF = 7

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    type = models.IntegerField(default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly())
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    url = models.URLField(null=True, blank=True, max_length=500)
    # pdf = models.FileField(null=True, blank=True)
    preview = JSONField(null=True, blank=True)
    location = models.ForeignKey('network_settings.Location', null=True, blank=True, on_delete=models.CASCADE)
    member = models.ForeignKey('networks.Member', null=True, blank=True, on_delete=models.SET_NULL)

    def __str__(self):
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

    def __str__(self):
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


def update_socket(sender, instance, created, raw, **kwargs):
        """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

        import pika
        from django.conf import settings
        from posts import feed_generator
        from networks.models import Member

        # Start the connection
        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()

        body = json.dumps({"type": "create", "postId": str(instance.uid), "networkId": str(instance.network_id)})
        # channel.exchange_declare(exchange=uri, exchange_type='direct')
        channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
        channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)

        connection.close()

        # Update post cache
        update_post_cache(None, instance)


def update_socket_post_delete(sender, instance, **kwargs):
        """https://danidee10.github.io/2018/01/13/realtime-django-5.html"""

        # if created:
        import pika
        from django.conf import settings
        from folders.models import FolderContents
        from generic.models import Comment

        InAppNotifications.objects.filter(content_uid=instance.uid).delete()
        comment_uids = Comment.objects.filter(content_uid=instance.uid).values_list('uid', flat=True)
        InAppNotifications.objects.filter(content_uid__in=[str(i) for i in comment_uids]).delete()
        Comment.objects.filter(content_uid=instance.uid).delete()
        FolderContents.objects.filter(content_uid=instance.uid).delete()

        # Start the connection
        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()

        body = json.dumps({"type": "delete", "postId": str(instance.uid), "networkId": str(instance.network_id)})
        # channel.exchange_declare(exchange=uri, exchange_type='direct')
        channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
        channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)

        connection.close()

        # Update post cache
        update_post_cache(None, instance)


def update_post_cache(sender, instance, **kwargs):
        from posts import feed_generator
        from networks.models import Member
        # Update post cache
        members = Member.objects.filter(user__in=instance.visible_users.all())

        fg = feed_generator.FeedGenerator(instance.network, members=members)
        fg.generate()


post_save.connect(update_socket, sender=Post, dispatch_uid='update_socket_io')

post_delete.connect(update_socket_post_delete, sender=Post, dispatch_uid='update_socket_io_post_delete')

pre_delete.connect(update_post_cache, sender=Post, dispatch_uid='update_cache_post_pre_delete')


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

    def __str__(self):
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

    def __str__(self):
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
    # context=RewardTrigger.Contexts.NETWORK).exists():
    #             reward_trigger = RewardTrigger.objects.filter(context_uid=str(self.network.uid), trigger='vote',
    #                                                           context=RewardTrigger.Contexts.NETWORK).first()
    #             member = Member.objects.filter(network=self.network, user=self.user).first()
    #     if reward_trigger:
    #         Reward.assign_to_user(user=self.user, reward_trigger=reward_trigger,
    #                               context=reward_trigger.context, condition_table=self, member=member)


def increment_vote(sender, instance, created, raw, **kwargs):
    if created and not raw and instance.choice:
        instance.choice.votes = instance.choice.votes + 1
        instance.choice.save()
        post = instance.choice.post
        post.summarized['total_vote_count'] = post.choices.aggregate(
            sum_votes=Sum('votes'))['sum_votes']
        from posts.serializers import ChoiceSerializer
        post.summarized['choices'] = ChoiceSerializer(post.choices.all(), many=True).data
        post.save()


def decrement_vote(sender, instance, using, **kwargs):
    if instance.choice and instance.choice.votes:
        instance.choice.votes = instance.choice.votes - 1
        instance.choice.save()
        post = instance.choice.post
        post.summarized['total_vote_count'] = post.choices.aggregate(
            sum_votes=Sum('votes'))['sum_votes']
        from posts.serializers import ChoiceSerializer
        post.summarized['choices'] = ChoiceSerializer(post.choices.all(), many=True).data
        post.save()

post_save.connect(increment_vote, sender=Vote, dispatch_uid='increment_vote')
post_delete.connect(decrement_vote, sender=Vote, dispatch_uid="decrement_vote_signal")


@receiver(post_delete, sender=Post, dispatch_uid='post_delete_signal')
def remove_reward_for_post(sender, instance, using, **kwargs):
    from payments.models import Reward
    Reward.remove_reward(instance.uid, Post)
