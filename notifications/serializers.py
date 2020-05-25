
from rest_framework import serializers

from notifications.models import UserNotification


class UserNotificationSerializer(serializers.ModelSerializer):

    user = serializers.CharField(source='user.profile.get_full_name')
    mutePeriod = serializers.CharField(source='mute_period')
    notificationMethod = serializers.CharField(source='notification_method')
    notificationType = serializers.CharField(source='get_notification_type')
    mutedUser = serializers.SerializerMethodField(method_name='get_muted_user')
    mutedContent = serializers.CharField(source='get_content_serializer')

    class Meta:
        """Defining serializer meta data."""

        model = UserNotification
        fields = ('uid', 'user', 'mutePeriod', 'notificationMethod',
                  'notificationType', 'mutedUser', 'mutedContent')

    def get_muted_user(self, obj):
        return obj.muted_user.profile.get_full_name if obj.muted_user else None
