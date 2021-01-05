
from rest_framework import serializers

from notifications.models import UserNotification, InAppNotifications, UserNetworkNotificationSetting,\
    UserContentNotification, InAppNotificationType
from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer
from users.models import get_user_full_name
from folders.models import ToDoList
from issues.models import ToDo
from utils.cache.utils import cached


class UserNotificationSerializer(serializers.ModelSerializer):

    user = serializers.CharField(source='user.profile.get_full_name')
    notification_type = serializers.CharField(source='get_notification_type')
    muted_user = serializers.SerializerMethodField(method_name='get_muted_user')
    muted_content = serializers.CharField(source='get_content_serializer')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UserNotificationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = UserNotification
        fields = ('uid', 'user', 'mute_period', 'notification_method',
                  'notification_type', 'muted_user', 'muted_content')

    def get_muted_user(self, obj):
        return get_user_full_name(obj.muted_user) if obj.muted_user else None


class InAppNotificationSerializer(serializers.ModelSerializer):

    content_type = serializers.SerializerMethodField()
    url = serializers.CharField(source='follow_url')
    common_title = serializers.CharField(source='get_common_title')
    post_uid = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()
    user = UserSerializer()
    channel = ChannelSerializer()
    type = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    body = serializers.SerializerMethodField()
    parent_type = serializers.SerializerMethodField()
    parent_uid = serializers.SerializerMethodField()
    slug = serializers.CharField(source='inappnotification_type.slug')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(InAppNotificationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = InAppNotifications
        fields = ('uid', 'body', 'title', 'content_type', 'collection_id',
                  'url', 'created', 'common_title', 'post_uid', 'slug',
                  'state', 'user', 'channel', 'network_id', 'type', 'public', 'content_uid',
                  'parent_type', 'parent_uid')

    @cached
    def get_content_type(self, obj):
        content_type = obj.content_type.model if obj.content_type_id else None
        if content_type:
            if content_type == 'folder' and ToDoList.objects.filter(uid=obj.content_uid).exists():
                return 'todolist'
            if content_type == 'issue' and ToDo.objects.filter(uid=obj.content_uid).exists():
                return 'todo'
        if obj.inappnotification_type.slug in ['forgot-end-day', 'forgot-start-day']:
            content_type = 'StatusUpdate'
        if obj.inappnotification_type.slug in [
                'pending-tasks-complete', 'create-todo-tasks', 'congrats-end-day']:
            content_type = 'TaskUpdate'
        return content_type

    @cached
    def get_post_uid(self, obj):
        return getattr(obj.content, 'post_uid', None)

    def get_type(self, obj):
        return InAppNotificationType.Types.to_slug(obj.inappnotification_type.type)

    def get_state(self, obj):
        if self.user.profile.notifications_last_seen and obj.created < self.user.profile.notifications_last_seen:
            return InAppNotifications.States.to_slug(InAppNotifications.States.READ.value)
        return InAppNotifications.States.to_slug(obj.state)

    @cached
    def get_body(self, obj):
        return obj.generate_body()

    @cached
    def get_title(self, obj):
        return obj.generate_title

    @cached
    def get_parent_type(self, obj):
        return obj.get_parent_type_uid(get_type='parent_type')

    @cached
    def get_parent_uid(self, obj):
        return obj.get_parent_type_uid(get_type='parent_uid')


class UserNetworkNotificationSettingSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UserNetworkNotificationSettingSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = UserNetworkNotificationSetting
        fields = "__all__"


class UserContentNotificationSerializer(serializers.ModelSerializer):
    """docstring for UserContentNotificationSerializer"""

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UserContentNotificationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = UserContentNotification
        fields = "__all__"


class NetworkInAppNotificationSerializer(InAppNotificationSerializer):
    """docstring for NetworkInAppNotificationSerializer"""

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(InAppNotificationSerializer, self).__init__(*args, **kwargs)

    def get_state(self, obj):
        from networks.models import Member
        member = Member.objects.get(network=self.network, user=self.user)
        if member.notifications_last_seen and obj.created < member.notifications_last_seen:
            return InAppNotifications.States.to_slug(InAppNotifications.States.READ.value)
        return InAppNotifications.States.to_slug(obj.state)
