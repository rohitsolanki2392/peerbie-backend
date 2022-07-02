
from rest_framework import serializers

from notifications.models import UserNotification, InAppNotifications, UserNetworkNotificationSetting,\
    UserContentNotification, InAppNotificationType
from users.serializers import UserSerializer
from users.models import get_user_full_name
from folders.models import ToDoList
from issues.models import ToDo
from utils.cache.utils import cached
from api.serializers import BaseSerializer, BaseModelSerializer


class UserNotificationSerializer(serializers.ModelSerializer, BaseSerializer):

    user = serializers.CharField(source='user.profile.get_full_name')
    notification_type = serializers.CharField(source='get_notification_type')
    muted_user = serializers.SerializerMethodField(method_name='get_muted_user')
    muted_content = serializers.CharField(source='get_content_serializer')
    mute_uid = serializers.CharField(source='uid')

    class Meta:
        """Defining serializer meta data."""

        model = UserNotification
        fields = ('uid', 'user', 'mute_period', 'mute_uid', 'notification_method',
                  'notification_type', 'muted_user', 'muted_content')

    def get_muted_user(self, obj):
        return get_user_full_name(obj.muted_user) if obj.muted_user else None


class InAppNotificationSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(timeout=21600)
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'body': self.get_body(obj),
            'title': self.get_title(obj),
            'content_type': self.get_content_type(obj),
            'collection_id': obj.collection_id,
            'url': obj.follow_url,
            'created': obj.created,
            'common_title': obj.get_common_title,
            'post_uid': self.get_post_uid(obj),
            'slug': obj.inappnotification_type.slug if obj.inappnotification_type_id else None,
            'state': self.get_state(obj),
            'user': self.get_user(obj),
            'channel': self.get_channel(obj),
            'network_id': obj.network_id,
            'type': self.get_type(obj),
            'public': obj.public,
            'content_uid': obj.content_uid,
            'parent_type': self.get_parent_type(obj),
            'parent_uid': self.get_parent_uid(obj),
            'parent_comment_uid': str(obj.content.get_parent.uid)
            if getattr(obj.content, 'get_parent', None) else None
        }

    @cached
    def get_content_type(self, obj):
        content_type = obj.content_type.model if obj.content_type_id else None
        if content_type:
            if content_type == 'folder' and ToDoList.objects.filter(uid=obj.content_uid).exists():
                todolist = ToDoList.objects.filter(uid=obj.content_uid).values("collection_type").first()
                if todolist["collection_type"] == ToDoList.CollectionTypes.TODOLIST.value:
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
        return InAppNotifications.States.to_slug(obj.state)

    def get_body(self, obj):
        return obj.generate_body()

    def get_title(self, obj):
        return obj.generate_title

    # @cached
    def get_parent_type(self, obj):
        return obj.get_parent_type

    # @cached
    def get_parent_uid(self, obj):
        return obj.get_parent_type_uid

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network, user=obj.user).data

    def get_channel(self, obj):
        if obj.channel_id:
            return obj.channel.simplified
        return None


class UserNetworkNotificationSettingSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = UserNetworkNotificationSetting
        fields = "__all__"


class UserContentNotificationSerializer(serializers.ModelSerializer, BaseSerializer):
    """docstring for UserContentNotificationSerializer"""

    class Meta:
        model = UserContentNotification
        fields = "__all__"


class NetworkInAppNotificationSerializer(InAppNotificationSerializer):
    """docstring for NetworkInAppNotificationSerializer"""

    def get_state(self, obj):
        return InAppNotifications.States.to_slug(obj.state)
