import uuid

# import ast
from datetime import datetime, timedelta
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.db.models.query import QuerySet
from django.core.cache import cache

from utils.cache.utils import cached
from django.contrib.auth.models import User

# from django.template.defaultfilters import slugify
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.template.defaultfilters import slugify
from django.utils.translation import ugettext as _

from utils.cache.mixins import CacheableMixin

# from utils.models import ListField
# from users.models import Profile
from posts.models import Post
from issues.models import Issue, ToDo, Product
from networks.models import UserActivityLog

# from issues.models import Issue
from notifications.models import InAppNotifications
from utils.datastructures import CustomEnum, SortedDict
from users.models import get_user_full_name
from utils.datastructures import formatted_privacy_settings


class FolderBaseManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return super(FolderBaseManager, self).get_queryset()

    def create_llm_collection(self, network):
        system_user = User.objects.get(username="system")
        self.create(
            network=network,
            visible=True,
            user=system_user,
            collaboration=True,
            name=_("Knowledge Base"),
            collection_type=Folder.CollectionTypes.LLM_KNOWLEDGE_BASE.value,
            description=_("Knowledge Base for traning LLM")
        )

    def create_plm_collection(self, network, user):
        system_user = User.objects.get(username="system")
        self.create(
            network=network,
            user=system_user,
            visible=True,
            custom_privacy=[user.id],
            collaboration=True,
            name=_("My Twin Knowledge Base"),
            collection_type=Folder.CollectionTypes.PLM_KNOWLEDGE_BASE.value,
            description=_("Knowledge Base for traning Digital Twin")
        )


class FolderManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return (
            super(FolderManager, self)
            .get_queryset()
            .exclude(collection_type=Folder.CollectionTypes.TODOLIST.value)
            .filter(archived=False)
        )


class ArchivedManager(models.Manager):
    def get_queryset(self):
        return (
            super(ArchivedManager, self)
            .get_queryset()
            .exclude(collection_type=Folder.CollectionTypes.TODOLIST.value)
            .filter(archived=True)
        )


class FolderQuerySet(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        folder_ct = ContentType.objects.get_for_model(Folder)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_follow",
                        "select id from folders_folder_following_users where \
                            folders_folder_following_users.folder_id=folders_folder.uid \
                            and folders_folder_following_users.user_id=%s limit 1",
                    ),
                    (
                        "user_items",
                        """select array_to_string(array_agg(distinct "uid"),', ') as uids from issues_issue where \
                            issues_issue.user_id=%s and issues_issue.folder_id=folders_folder.uid\
                            or issues_issue.assignee_id=%s""",
                    ),
                    (
                        "rel_muted",
                        "select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=folders_folder.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1",
                    ),
                ]
            ),
            select_params=(user.pk, user.pk, user.pk, folder_ct.pk, user.pk),
        )

    def with_post(self):
        return self.extra(
            select=SortedDict(
                [
                    (
                        "last_post_created",
                        "select p.created from posts_post as p where \
                            p.folder_id=folders_folder.uid order by created desc limit 1",
                    ),
                    (
                        "last_post_uid",
                        "select p1.uid from posts_post as p1 where \
                            p1.folder_id=folders_folder.uid order by created desc limit 1",
                    ),
                ]
            )
        )


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class ToDoListManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return (
            super(ToDoListManager, self)
            .get_queryset()
            .filter(
                issue_collection=True,
                collection_type=Folder.CollectionTypes.TODOLIST.value,
            )
            .exclude(archived=True)
        )


class ArchivedToDoListManager(models.Manager):
    def get_queryset(self):
        return (
            super(ArchivedToDoListManager, self)
            .get_queryset()
            .filter(
                issue_collection=True,
                collection_type=Folder.CollectionTypes.TODOLIST.value,
            )
            .exclude(archived=False)
        )


class ToDoListQueryset(FolderQuerySet):
    pass


class Folder(models.Model, CacheableMixin):
    class RepeatCycles(CustomEnum):
        NONE = 0
        DAILY = 1
        WEEKLY = 2
        MONTHLY = 3
        ONE_OFF = 4

    class CollectionTypes(CustomEnum):
        NONE = 0
        FOLDER = 1
        TODOLIST = 2
        LLM_KNOWLEDGE_BASE = 3
        PLM_KNOWLEDGE_BASE = 4
        
    active_objects = FolderManager.from_queryset(FolderQuerySet)()
    archived_objects = ArchivedManager.from_queryset(FolderQuerySet)()
    objects = FolderBaseManager.from_queryset(FolderQuerySet)()

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=150, null=True, blank=True)
    issue_collection = models.BooleanField(default=False, null=True, blank=True)
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey(
        "networks.Network",
        related_name="folders",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    user = models.ForeignKey(User, related_name="user_folder", on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    collaboration = models.BooleanField(default=False, null=True, blank=True)
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    following_users = models.ManyToManyField(
        User, related_name="following_users", blank=True
    )
    description = models.TextField(null=True, blank=True)
    visible = models.BooleanField(default=True)
    channel = models.ForeignKey(
        "networks.Channel",
        related_name="folder_channel",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    share_url = models.URLField(max_length=255, blank=True, null=True)
    repeat_cycle = models.IntegerField(
        choices=RepeatCycles.as_user_friendly(), blank=True, null=True
    )
    collection_type = models.IntegerField(
        choices=CollectionTypes.as_user_friendly(), blank=True, null=True
    )
    one_off = models.DateTimeField(null=True, blank=True)
    open_count = models.IntegerField(null=True, blank=True)
    archived = models.BooleanField(default=False)
    status_post = models.BooleanField(default=False)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["network"])]

    def __str__(self):
        return "%s" % self.name

    def save(self, *args, **kwargs):
        self.save_visible_users()
        super(Folder, self).save(*args, **kwargs)
        self.delete_from_cache()

    @property
    @cached
    def attachments(self):
        return FolderContents.objects.filter(folder=self).order_by("-modified")

    @property
    @cached
    def issues(self):
        issue_uids = self.attachments.filter(
            content_type=ContentType.objects.get_for_model(Issue)
        ).values_list("content_uid", flat=True)
        queryset = Issue.objects.filter(
            Q(network=self.network) & Q(uid__in=issue_uids) | Q(folder=self)
        )
        return queryset.distinct()

    @property
    @cached
    def todos(self):
        # todo_uids = self.attachments.filter(
        #     content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
        d = datetime.now() - timedelta(days=90)
        queryset = ToDo.objects.filter(network=self.network, folder=self).filter(
            created__date__gte=d.date()
        )
        return queryset.distinct()

    @property
    @cached
    def get_counts(self):
        user_open_todos = 0
        user_total_todos = 0
        if getattr(self, "user_items", None):
            user_open_todos = self.todos.filter(
                status=Issue.Status.OPEN.value, uid__in=self.user_items.split(", ")
            ).count()
            user_total_todos = self.todos.filter(
                uid__in=self.user_items.split(", "),
                status__in=[ToDo.Status.CLOSED.value, ToDo.Status.OPEN.value],
            ).count()

        count_dict = cache.get("%s-todos" % self.uid, None)
        if not count_dict:
            count_dict = {
                "closed_todos": self.todos.filter(
                    status=ToDo.Status.CLOSED.value
                ).count(),
                "total_count": self.todos.count(),
                "open_todos": self.todos.filter(status=ToDo.Status.OPEN.value).count(),
            }
            cache.set("%s-todos" % self.uid, count_dict, timeout=172800)

        return {
            "closed_todos": count_dict["closed_todos"],
            "total_count": count_dict["total_count"],
            "open_todos": count_dict["open_todos"],
            "user_open_todos": user_open_todos,
            "user_total_todos": user_total_todos,
        }

    @property
    @cached
    def get_todolist_serialized_data(self):
        data = {
            "uid": self.uid,
            "muted": self.muted,
            "one_off": self.get_one_off,
            "user": self.get_user,
            "custom_privacy": self.formatted_custom_privacy,
            "content_privacy": self.content_privacy,
            "repeat_cycle": self.get_repeat_cycle,
            "privacy": self.privacy,
            "description": self.description,
            "network": self.network_id,
            "name": self.name,
            "archived": self.archived,
            "channel": self.channel.simplified if self.channel_id else {},
            "collaboration": self.collaboration,
            "share_url": self.share_url,
            "follow": self.follow,
            "visible": self.visible,
            "status_post": self.status_post,
        }
        return data

    @property
    @cached
    def get_one_off(self):
        return (
            self.one_off
            if self.repeat_cycle == self.RepeatCycles.ONE_OFF.value
            else None
        )

    @property
    def follow(self):
        return True if getattr(self, "rel_follow", None) else False

    @property
    @cached(timeout=1800)
    def user_open_todos(self):
        if isinstance(self, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if getattr(self, "user_items", None):
            queryset = self.get_issue_with_status(Issue.Status.OPEN.value, obj_type)
            return queryset.filter(uid__in=self.user_items.split(", ")).count()
        return 0

    def post_count(self, user=None, member=None):
        # from utils.helpers import get_privacy_filtered_results

        issues = Issue.objects.filter(folder=self, visible_users__contains=[user.id]).count()
        post_uids = FolderContents.objects.filter(
            folder=self, content_type=ContentType.objects.get_for_model(Post)
        ).values_list("content_uid", flat=True)
        posts = Post.objects.filter(
            uid__in=post_uids, visible_users__contains=[user.id]
        ).count()

        # if not member and user and user.network_member.filter(network=self.network).first():
        #     member = user.network_member.filter(network=self.network).first()
        # if not member:
        #     member = self.user.network_member.filter(network=self.network).first()

        # issues = get_privacy_filtered_results(member, issues, user)
        # posts = get_privacy_filtered_results(member, posts, user)

        return issues + posts

    @property
    @cached(timeout=1800)
    def user_total_todos(self):
        if isinstance(self, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if getattr(self, "user_items", None):
            return (
                self.get_issue_with_status(Issue.Status.CLOSED.value, obj_type)
                .filter(uid__in=self.user_items.split(", "))
                .count()
                + self.get_issue_with_status(Issue.Status.OPEN.value, obj_type)
                .filter(uid__in=self.user_items.split(", "))
                .count()
            )
        return 0

    @property
    @cached(timeout=1800)
    def open_todos(self):
        if isinstance(self, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        return self.get_issue_with_status(Issue.Status.OPEN.value, obj_type).count()

    @property
    @cached(timeout=1800)
    def closed_todos(self):
        if isinstance(self, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        return self.get_issue_with_status(Issue.Status.CLOSED.value, obj_type).count()

    @property
    @cached(timeout=1800)
    def total_count(self):
        if isinstance(self, ToDoList):
            # obj_type = "todolist"
            queryset = self.todos
        else:
            # obj_type = "folder"
            queryset = self.issues
        return queryset.count()
        # return self.get_issue_with_status(Issue.Status.CLOSED.value, obj_type).count() + \
        #     self.get_issue_with_status(Issue.Status.OPEN.value, obj_type).count()

    @property
    @cached
    def privacy(self):
        return formatted_privacy_settings(self)

    @property
    @cached
    def get_repeat_cycle(self):
        return (
            Folder.RepeatCycles.to_slug(self.repeat_cycle)
            if self.repeat_cycle
            else None
        )

    @property
    def muted(self):
        return getattr(self, "rel_muted", None)

    @property
    @cached
    def get_serialized_for_issue(self):
        return {
            "uid": self.uid,
            "name": self.name,
            "content_privacy": self.content_privacy,
            "channel": self.channel.simplified if self.channel_id else {},
            "custom_privacy": self.formatted_custom_privacy,
            "status_post": self.status_post,
        }

    @property
    @cached
    def total_members(self):
        if self.get_last_post_created:
            return UserActivityLog.objects.filter(
                post__uid=self.post_uid,
                start_time__date=self.get_last_post_created.date(),
                network=self.network,
            ).count()
        return 0

    @property
    @cached
    def active_members(self):
        if self.get_last_post_created:
            return UserActivityLog.objects.filter(
                post__uid=self.post_uid,
                start_time__date=self.get_last_post_created.date(),
                network=self.network,
                end_time__isnull=True,
            ).count()
        return 0

    @property
    @cached
    def get_user(self):
        from users.serializers import UserSerializer

        return UserSerializer(self.user, network=self.network, user=self.user).data

    def get_issue_with_status(
        self, status_type=Issue.Status.OPEN.value, obj_type="folder"
    ):

        # if self.repeat_cycle == self.RepeatCycles.ONE_OFF.value:
        #     post = Post.objects.filter(folder=self, created__date=self.one_off.date()).first()

        if obj_type == "folder":
            items = self.issues
        else:
            items = self.todos
        if status_type == Issue.Status.OPEN.value:
            return items.filter(status=Issue.Status.OPEN.value)
        if status_type == Issue.Status.CLOSED.value:
            end = (
                self.get_last_post_created
                if self.get_last_post_created
                else self.created
            )
            if self.repeat_cycle == Folder.RepeatCycles.DAILY.value:
                return items.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date=end.date()
                )
            elif self.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
                return items.filter(
                    status=Issue.Status.CLOSED.value,
                    closed_date__date__range=[
                        end.date(),
                        (end + timedelta(days=5)).date(),
                    ],
                )
            elif self.repeat_cycle == Folder.RepeatCycles.MONTHLY.value:
                return items.filter(
                    status=Issue.Status.CLOSED.value,
                    closed_date__date__range=[
                        end.date(),
                        (end + timedelta(days=30)).date(),
                    ],
                )
            return items.filter(status=Issue.Status.CLOSED.value)
        return items

    @property
    @cached
    def post_uid(self):
        if self.status_post:
            try:
                return self.last_post_uid
            except:
                if Post.objects.filter(folder=self).exists():
                    return (
                        Post.objects.filter(folder=self)
                        .order_by("-created")
                        .values("uid")
                        .first()["uid"]
                    )
        return None

    @property
    @cached(timeout=10)
    def post(self):
        if self.status_post:
            return (
                Post.objects.filter(folder=self)
                .order_by("-created")
                .only("created", "modified", "uid", "state")
                .first()
            )
        return None

    @property
    @cached
    def get_last_post_created(self):
        try:
            return self.last_post_created
        except:
            if self.post:
                return self.post.starts or self.post.created
        return None

    @property
    @cached
    def issue_status(self):
        return (
            self.slug.split("-")[-2]
            if self.slug and len(self.slug.split("-")) > 2
            else None
        )

    @property
    def product_name(self):
        product_slug = (
            self.slug.split("-" + self.issue_status + "-")[0] if self.slug else None
        )
        if product_slug:
            return (
                Product.objects.filter(slug=product_slug.lower(), network=self.network)
                .values("name")
                .first()["name"]
                if Product.objects.filter(
                    slug=product_slug.lower(), network=self.network
                ).exists()
                else self.name
            )
        return self.name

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
    @classmethod
    def fetch_and_assign_issue(cls, issue, assign_folder=False):
        product = issue.product
        name = "%s %s issues" % (product.slug, Issue.Status.to_slug(issue.status))
        name = name.capitalize()
        slug = slugify(name)
        if cls.objects.filter(
            slug=slug, network=issue.network, issue_collection=True
        ).exists():
            folder = cls.objects.filter(
                slug=slug, network=issue.network, issue_collection=True
            ).first()
        else:
            folder = cls(
                slug=slug,
                user=issue.network.admin,
                name=name,
                issue_collection=True,
                collaboration=False,
                network=issue.network,
            )
        folder.custom_privacy = product.custom_privacy
        folder.content_privacy = product.content_privacy
        folder.channel = product.channel
        folder.save()
        if assign_folder:
            issue.channel = folder.channel
            issue.save()
        issue.folder = folder
        issue.save()

        FolderContents.objects.filter(
            folder__issue_collection=True,
            content_type=ContentType.objects.get_for_model(Issue),
            content_uid=issue.pk,
        ).delete()
        attachment = FolderContents(folder=folder, content=issue, user=issue.user)
        attachment.content_privacy = issue.content_privacy
        attachment.custom_privacy = issue.custom_privacy
        attachment.channel = issue.channel
        attachment.save()
        return folder

    @property
    @cached(timeout=10)
    def last_content_image(self):
        from posts.models import Post, PostAttachment

        post_uids = self.attachments.filter(
            content_type=ContentType.objects.get_for_model(Post)
        ).values_list("content_uid", flat=True)
        last_post_attachment = (
            PostAttachment.objects.filter(
                type=PostAttachment.AttachmentTypes.PHOTO.value, post_id__in=post_uids
            )
            .select_related("post")
            .only("post")
            .first()
        )
        if last_post_attachment:
            return last_post_attachment.post.attachment_details
        return None

    @property
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "username": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()

    @property
    @cached
    def serialized_data(self):
        return {
            "uid": self.uid,
            "issue_status": self.issue_status,
            # 'closed_todos': self.closed_todos,
            # 'total_count': self.total_count,
            # 'open_todos': self.open_todos,
            "muted": self.muted,
            # 'issue_status': obj.issue_status,
            # 'closed_todos': self.closed_todos,
            # 'total_count': self.total_count,
            # 'open_todos': self.open_todos,
            # 'muted': obj.muted,
            # 'archived': obj.archived,
            "last_image": self.last_content_image,
            "one_off": self.get_one_off,
            "user": self.get_user,
            "custom_privacy": self.formatted_custom_privacy,
            "content_privacy": self.content_privacy,
            "repeat_cycle": self.get_repeat_cycle,
            # 'post_uid': obj.post_uid,
            "privacy": self.privacy,
            "description": self.description,
            "network": self.network_id,
            "name": self.name,
            "channel": self.channel.simplified if self.channel else None,
            # 'active_members': obj.active_members,
            # 'total_members': obj.total_members,
            # 'product_name': obj.product_name,
            # 'user_open_todos': self.user_open_todos,
            # 'user_total_todos': self.user_total_todos,
            "collaboration": self.collaboration,
            "share_url": self.share_url,
            "follow": self.follow,
            "visible": self.visible,
            # 'status_post': obj.status_post,
        }


class FolderContentsQuerySet(QuerySet):
    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        post_queryset = Post.objects.filter(
            uid__in=self.values_list("content_uid", flat=True)
        )
        queryset = post_queryset.fulltext(string)
        posts = queryset.values_list("uid", flat=True)
        return self.filter(
            content_uid__in=posts, content_type=ContentType.objects.get_for_model(Post)
        )


class FolderContentsManagerQuerySet(FolderContentsQuerySet):
    def get_query_set(self):
        return FolderContentsQuerySet(self.model, using=self._db)


class FolderContents(models.Model):
    """Holds extra information about the relationship between an folder and its
    contents.
    """

    objects = BaseManager.from_queryset(FolderContentsQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folder = models.ForeignKey(Folder, on_delete=models.CASCADE)
    content_type = models.ForeignKey(
        ContentType, blank=True, null=True, on_delete=models.CASCADE
    )
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    modified = models.DateTimeField(auto_now=True)
    channel = models.ForeignKey(
        "networks.Channel",
        related_name="channel",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    def __str__(self):
        if getattr(self.content, "title", None):
            return self.content.title or str(self.content_uid)
        return str(self.content_uid)

    # @property
    # def content_privacy(self):
    #     return self.folder.content_privacy

    # @property
    # def custom_privacy(self):
    #     return self.folder.custom_privacy

    @property
    def post_uid(self):
        return (
            self.content.uid
            if self.content_uid and isinstance(self.content, Post)
            else None
        )

    @property
    @cached
    def title(self):
        return self.content.title or self.content.body

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type, content=self, user=user
        )
        msg.save()


class ToDoList(Folder):

    active_objects = ToDoListManager.from_queryset(ToDoListQueryset)()
    archived_objects = ArchivedToDoListManager.from_queryset(ToDoListQueryset)()
    objects = models.Manager.from_queryset(ToDoListQueryset)()

    class Meta:
        proxy = True