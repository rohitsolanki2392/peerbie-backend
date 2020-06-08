import uuid
# import ast
from django.contrib.postgres.fields import ArrayField, JSONField
from django.db import models
from django.db.models import QuerySet
# from cache.utils import cached
from django.contrib.auth.models import User
# from django.template.defaultfilters import slugify
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

# from cache.mixins import CacheableMixin
# from utils.models import ListField
# from users.models import Profile
from posts.models import Post
from issues.models import Issue, ToDo
# from issues.models import Issue
# from notifications.models import InAppNotifications, UserContentNotification
from utils.datastructures import CustomEnum


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class ToDoListQueryset(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return super(ToDoListQueryset, self).get_queryset().filter(
            issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)


class Folder(models.Model):

    class RepeatCycles(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        ONE_OFF = 4

    class CollectionTypes(CustomEnum):
        NONE = 0
        ISSUE = 1
        TODOLIST = 2

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=50, null=True, blank=True)
    issue_collection = models.BooleanField(
        default=False, null=True, blank=True)
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    network = models.ForeignKey(
        'networks.Network', related_name='folders', null=True, blank=True, on_delete=models.CASCADE)
    user = models.ForeignKey(
        User, related_name='user_folder', on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    collaboration = models.BooleanField(default=False, null=True, blank=True)
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    following_users = models.ManyToManyField(
        User, related_name='following_users')
    description = models.TextField(null=True, blank=True)
    visible = models.BooleanField(default=True)
    channel = models.ForeignKey('networks.Channel', related_name='folder_channel',
                                null=True, blank=True, on_delete=models.CASCADE)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    repeat_cycle = models.IntegerField(
        choices=RepeatCycles.as_user_friendly(), blank=True, null=True)
    collection_type = models.IntegerField(
        choices=CollectionTypes.as_user_friendly(), blank=True, null=True)
    one_off = models.DateTimeField(null=True, blank=True)

    def __unicode__(self):
        return "%s - %s" % (self.user.get_username(), self.name)

    @property
    def attachments(self):
        return FolderContents.objects.filter(folder=self).order_by('-modified')

    @property
    def issues(self):
        todo_uids = self.attachments.filter(content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
        return ToDo.objects.filter(uid__in=todo_uids)

    def get_issue_with_status(self, status_type=None):

        if status_type:
            if status_type == Issue.Status.OPEN:
                return self.issues.filter(status=Issue.Status.OPEN.value)
            if status_type == Issue.Status.CLOSED:
                return self.issues.filter(status=Issue.Status.CLOSED.value)
        return self.issues

    @property
    def post_uid(self):
        return Post.objects.filter(folder=self).first().uid \
            if Post.objects.filter(folder=self).exists() else None

    @property
    def issue_status(self):
        return self.slug.split('-')[1] if self.slug and len(self.slug.split('-')) > 1 else None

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
    def last_content_image(self):
        from posts.models import Post, PostAttachment
        post_uids = self.attachments.filter(
            content_type=ContentType.objects.get_for_model(Post)).values_list('content_uid', flat=True)
        last_post_attachment = PostAttachment.objects.filter(
            type=PostAttachment.AttachmentTypes.PHOTO.value, post_id__in=post_uids).first()
        if last_post_attachment:
            return last_post_attachment.post.attachment_details
        return None

    # @property
    # def summarized(self):
    #     profile = Profile.objects.get(user=self.user)
    #     author_info = profile.summarized_with_image_list_view
    #     return {'uid': self.uid,
    #             'name': self.name,
    #             'network': self.network.summarized if self.network else None,
    #             'user': author_info,
    #             'collaboration': self.collaboration,
    #             'privacy': formatted_privacy_settings(self),
    #             'contentPrivacy': self.safe_content_privacy,
    #             'customPrivacy': self.formatted_custom_privacy,
    #             'visible': self.visible,
    #             'description': self.description,
    #             'lastImage': self.last_content_image,
    #             'postCount': self.attachments.count(),
    #             'shareUrl': self.share_url,
    #             'channel': self.channel.summarized if self.channel else {},
    #             'issueStatus': self.slug.split('-')[1] if self.slug and len(self.slug.split('-')) > 1 else None
    #             }

    # def summarized_for_user(self, user=None):
    #     summarized = self.summarized
    #     summarized['follow'] = True if user and user in self.following_users.all() else False

    #     if user and UserContentNotification.objects.filter(
    #             user=user, content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).exists():
    #         summarized['muted'] = UserContentNotification.objects.filter(
    #             user=user, content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).first().uid
    #     return summarized

    # @classmethod
    # def fetch_and_assign_issue(cls, issue):
    #     product = issue.product
    #     name = '%s %s issues' % (product.slug,
    #                              Issue.Status.to_slug(issue.status))
    #     name = name.capitalize()
    #     slug = slugify(name)
    #     if cls.objects.filter(slug=slug, network=issue.network, issue_collection=True).exists():
    #         folder = cls.objects.filter(slug=slug, network=issue.network, issue_collection=True).first()
    #     else:
    #         folder = cls(slug=slug, user=issue.network.admin,
    #                      name=name, issue_collection=True, collaboration=False, network=issue.network)
    #         folder.save()

    #     FolderContents.objects.filter(
    #         folder__issue_collection=True,
    #         content_type=ContentType.objects.get_for_model(Issue),
    #         content_uid=issue.pk).delete()
    #     attachment = FolderContents(folder=folder, content=issue, user=issue.user)
    #     attachment.content_privacy = issue.content_privacy
    #     attachment.custom_privacy = issue.custom_privacy
    #     attachment.channel = issue.channel
    #     attachment.save()

    # @property
    # def formatted_custom_privacy(self):
    #     if self.custom_privacy and self.custom_privacy != []:
    #         return [{'id': user.id, 'username': user.profile.user_full_name} for user in User.objects.filter(
    #             id__in=self.custom_privacy)]
    #     return None

    # def create_inappnotifications(self, user=None, inappnotification_type=None):
    #     msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
    #     msg.save()


class FolderContentsQuerySet(QuerySet):
    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        post_queryset = Post.objects.filter(
            uid__in=self.values_list('content_uid', flat=True))
        queryset = post_queryset.fulltext(string)
        posts = queryset.values_list('uid', flat=True)
        return self.filter(content_uid__in=posts, content_type=ContentType.objects.get_for_model(Post))


class FolderContentsManagerQuerySet(FolderContentsQuerySet):
    def get_query_set(self):
        return FolderContentsQuerySet(self.model, using=self._db)


class FolderContents(models.Model):
    """Holds extra information about the relationship between an folder and its
    contents.
    """
    objects = BaseManager.from_queryset(FolderContentsQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE)
    content_type = models.ForeignKey(
        ContentType, blank=True, null=True, on_delete=models.CASCADE)
    content_uid = models.UUIDField(
        db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey('content_type', 'content_uid')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    modified = models.DateTimeField(auto_now=True)
    channel = models.ForeignKey(
        'networks.Channel', related_name='channel', null=True, blank=True, on_delete=models.CASCADE)

    def __unicode__(self):
        if getattr(self.content, 'title'):
            return self.content.title or self.content_uid
        return self.content_uid

    # @property
    # def content_privacy(self):
    #     return self.folder.content_privacy

    # @property
    # def custom_privacy(self):
    #     return self.folder.custom_privacy

    # @property
    # def post_uid(self):
    #     return self.content.uid if self.content and isinstance(self.content, Post) else None

    # @property
    # def title(self):
    #     return self.content.title or self.content.body

    # def create_inappnotifications(self, user=None, inappnotification_type=None):
    #     msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
    #     msg.save()


class ToDoList(Folder):

    objects = ToDoListQueryset()

    class Meta:
        proxy = True
