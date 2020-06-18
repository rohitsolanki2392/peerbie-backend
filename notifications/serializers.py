
from rest_framework import serializers

from notifications.models import UserNotification, InAppNotifications, UserNetworkNotificationSetting,\
    UserContentNotification, InAppNotificationType
from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer


class UserNotificationSerializer(serializers.ModelSerializer):

    user = serializers.CharField(source='user.profile.get_full_name')
    mutePeriod = serializers.CharField(source='mute_period')
    notificationMethod = serializers.CharField(source='notification_method')
    notificationType = serializers.CharField(source='get_notification_type')
    mutedUser = serializers.SerializerMethodField(method_name='get_muted_user')
    mutedContent = serializers.CharField(source='get_content_serializer')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UserNotificationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = UserNotification
        fields = ('uid', 'user', 'mutePeriod', 'notificationMethod',
                  'notificationType', 'mutedUser', 'mutedContent')

    def get_muted_user(self, obj):
        return obj.muted_user.profile.get_full_name if obj.muted_user else None


class InAppNotificationSerializer(serializers.ModelSerializer):

    content_type = serializers.SerializerMethodField()
    url = serializers.CharField(source='follow_url')
    common_title = serializers.CharField(source='get_common_title')
    post_uid = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()
    user = UserSerializer()
    channel = ChannelSerializer()
    type = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(InAppNotificationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = InAppNotifications
        fields = ('uid', 'body', 'title', 'content_type', 'collection_id',
                  'url', 'created', 'common_title', 'post_uid',
                  'state', 'user', 'channel', 'network_id', 'type', 'public', 'content_uid')

    def get_content_type(self, obj):
        return obj.content_type.model if obj.content_type_id else None

    def get_post_uid(self, obj):
        return getattr(obj.content, 'post_uid', None)

    def get_type(self, obj):
        return InAppNotificationType.Types.to_slug(obj.inappnotification_type.type)

    def get_state(self, obj):
        return InAppNotifications.States.to_slug(obj.state)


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
