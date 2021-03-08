from rest_framework import serializers
# from django.db.models import Q
from folders.models import Folder
# from issues.models import Issue

# from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer
from api.serializers import BaseSerializer

# from notifications.models import UserContentNotification
# from django.contrib.contenttypes.models import ContentType
# from networks.models import UserActivityLog
# from utils.cache.utils import cached


class FolderSerializer(serializers.ModelSerializer, BaseSerializer):

    last_image = serializers.JSONField(source='last_content_image')

    one_off = serializers.CharField(source='get_one_off')
    user = serializers.JSONField(source='get_user')
    channel = serializers.SerializerMethodField()
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    repeat_cycle = serializers.CharField(source='get_repeat_cycle')

    class Meta:
        """Defining serializer meta data."""

        model = Folder
        fields = ('last_image', 'uid', 'visible', 'post_count', 'one_off',
                  'open_todos', 'closed_todos', 'total_count', 'content_privacy',
                  'post_uid', 'privacy', 'custom_privacy', 'description', 'collaboration',
                  'user', 'channel', 'name', 'share_url', 'repeat_cycle', 'issue_status',
                  'muted', 'network', 'active_members', 'total_members', 'product_name',
                  'user_open_todos', 'user_total_todos', 'follow')


    def get_channel(self, obj):
        if obj.channel_id:
            return obj.channel.simplified
        return None