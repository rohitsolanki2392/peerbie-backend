from rest_framework import serializers
# from django.db.models import Q
from folders.models import Folder, ToDoList
from issues.models import Issue

from utils.datastructures import formatted_privacy_settings
from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer
from api.serializers import BaseSerializer

# from notifications.models import UserContentNotification
from django.contrib.contenttypes.models import ContentType
from networks.models import UserActivityLog
from utils.cache.utils import cached


class FolderSerializer(serializers.ModelSerializer, BaseSerializer):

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
        return True if getattr(obj, 'rel_follow') else False

    def get_user_open_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if getattr(obj, 'user_items', None):
            queryset = obj.get_issue_with_status(Issue.Status.OPEN.value, obj_type)
            return queryset.filter(uid__in=obj.user_items.split(', ')).count()
        return 0

    def get_user_total_todos(self, obj):
        if isinstance(obj, ToDoList):
            obj_type = "todolist"
        else:
            obj_type = "folder"
        if getattr(obj, 'user_items', None):
            return obj.get_issue_with_status(
                Issue.Status.CLOSED.value, obj_type).filter(uid__in=obj.user_items.split(', ')).count() + \
                obj.get_issue_with_status(
                    Issue.Status.OPEN.value, obj_type).filter(uid__in=obj.user_items.split(', ')).count()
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
        return UserSerializer.get_serialized_user(obj.user, network=obj.network)

    def get_repeat_cycle(self, obj):
        return Folder.RepeatCycles.to_slug(obj.repeat_cycle) if obj.repeat_cycle else None

    def get_muted(self, obj):
        return getattr(obj, 'rel_muted', None)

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
