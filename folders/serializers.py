from rest_framework import serializers

from folders.models import Folder
from issues.models import Issue

from utils.datastructures import formatted_privacy_settings
from users.serializers import UserSerializer
from networks.serializers import ChannelSerializer


class FolderSerializer(serializers.ModelSerializer):

    last_image = serializers.CharField(source='last_content_image')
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
                  'user', 'channel', 'name', 'share_url', 'repeat_cycle', 'issue_status')

    def get_post_count(self, obj):
        return obj.attachments.count()

    def get_one_off(self, obj):
        return obj.one_off if obj.repeat_cycle == obj.RepeatCycles.ONE_OFF else None

    def get_follow(self, obj):
        return True if self.user and self.user in obj.following_users.all() else False

    def get_open_todos(self, obj):
        return obj.get_issue_with_status(Issue.Status.OPEN).count()

    def get_closed_todos(self, obj):
        return obj.get_issue_with_status(Issue.Status.CLOSED).count()

    def get_total_count(self, obj):
        return obj.issues.count()

    def get_privacy(self, obj):
        return formatted_privacy_settings(obj)

    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network).data
