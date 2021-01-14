from rest_framework import serializers
from django.db.models import Q
from folders.models import Folder, ToDoList
from issues.models import Issue

from utils.datastructures import formatted_privacy_settings
from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer

from notifications.models import UserContentNotification
from django.contrib.contenttypes.models import ContentType
from networks.models import UserActivityLog
from utils.cache.utils import cached


class FolderSerializer(serializers.ModelSerializer):

    last_image = serializers.JSONField(source='last_content_image')
    post_count = serializers.SerializerMethodField()
    one_off = serializers.SerializerMethodField()
    open_todos = serializers.SerializerMethodField()
    closed_todos = serializers.SerializerMethodField()
    total_count = serializers.SerializerMethodField()
    # issue_status = serializers.CharField(source='issue_status')
    # post_uid = serializers.CharField(source='post_uid')
    privacy = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()
    channel = ChannelSerializer()
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    repeat_cycle = serializers.SerializerMethodField()
    muted = serializers.SerializerMethodField()
    active_members = serializers.SerializerMethodField()
    total_members = serializers.SerializerMethodField()
    user_open_todos = serializers.SerializerMethodField()
    user_total_todos = serializers.SerializerMethodField()
    follow = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(FolderSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = Folder
        fields = ('last_image', 'uid', 'visible', 'post_count', 'one_off',
                  'open_todos', 'closed_todos', 'total_count', 'content_privacy',
                  'post_uid', 'privacy', 'custom_privacy', 'description', 'collaboration',
                  'user', 'channel', 'name', 'share_url', 'repeat_cycle', 'issue_status',
                  'muted', 'network', 'active_members', 'total_members', 'product_name',
                  'user_open_todos', 'user_total_todos', 'follow')

    def get_post_count(self, obj):
        return obj.attachments.exclude(
            content_type=ContentType.objects.get_for_model(Issue)).count() + Issue.objects.filter(
            folder=obj).count()

    def get_one_off(self, obj):
        return obj.one_off if obj.repeat_cycle == obj.RepeatCycles.ONE_OFF.value else None

    def get_follow(self, obj):
        return True if self.user and self.user in obj.following_users.all() else False

    def get_user_open_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if self.user:
            queryset = obj.get_issue_with_status(Issue.Status.OPEN.value, obj_type)
            return queryset.filter(Q(user=self.user) | Q(assignee=self.user)).count()
        return 0

    def get_user_total_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if self.user:
            return obj.get_issue_with_status(
                Issue.Status.CLOSED.value, obj_type).filter(
                Q(user=self.user) | Q(assignee=self.user)).count() + \
                obj.get_issue_with_status(
                    Issue.Status.OPEN.value, obj_type).filter(
                    Q(user=self.user) | Q(assignee=self.user)).count()
        return 0

    def get_open_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        return obj.get_issue_with_status(Issue.Status.OPEN.value, obj_type).count()

    def get_closed_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        return obj.get_issue_with_status(Issue.Status.CLOSED.value, obj_type).count()

    def get_total_count(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        return obj.get_issue_with_status(Issue.Status.CLOSED.value, obj_type).count() + \
            obj.get_issue_with_status(Issue.Status.OPEN.value, obj_type).count()

    def get_privacy(self, obj):
        return formatted_privacy_settings(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer.get_serialized_user(obj.user, network=self.network)

    def get_repeat_cycle(self, obj):
        return Folder.RepeatCycles.to_slug(obj.repeat_cycle) if obj.repeat_cycle else None

    def get_muted(self, obj):
        mute = UserContentNotification.objects.filter(
            user=self.user, content_uid=obj.uid).values('uid').first()
        return mute['uid'] if mute else None

    @cached
    def get_total_members(self, obj):
        if obj.post:
            return UserActivityLog.objects.filter(
                post=obj.post,
                start_time__date=obj.post.created.date(),
                network=obj.network).count()
        return 0

    @cached
    def get_active_members(self, obj):
        if obj.post:
            return UserActivityLog.objects.filter(
                post=obj.post, start_time__date=obj.post.created.date(),
                network=obj.network,
                end_time__isnull=True).count()
        return 0
