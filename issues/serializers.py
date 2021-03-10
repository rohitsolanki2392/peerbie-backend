from rest_framework import serializers

from issues.models import Issue, Product, Project, Customer
from users.serializers import UserSerializer, SimplifiedUserSerializer
# from generic.models import Like
# from generic.serializers import CommentSerializer, LikeSerializer
# from users.models import get_user_full_name
# from posts.models import Post
# from posts.serializers import ChoiceSerializer
from utils.cache.utils import cached
from api.serializers import BaseSerializer


class ProductSerializer(serializers.ModelSerializer, BaseSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')

    class Meta:
        """Defining serializer meta data."""

        model = Product
        fields = "__all__"

    @cached
    def get_user(self, obj):
        return UserSerializer.get_serialized_user(obj.user, network=obj.network, user=obj.user)


class ProjectSerializer(serializers.ModelSerializer, BaseSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()
    open_count = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')
    total_count = serializers.CharField(source='get_total_count')

    class Meta:
        """Defining serializer meta data."""

        model = Project
        fields = "__all__"

    @cached
    def get_user(self, obj):
        return UserSerializer.get_serialized_user(obj.user, network=obj.network, user=obj.user)

    def get_open_count(self, obj):
        if getattr(obj, 'user_items'):
            uids = obj.user_items.split(', ')
            return Issue.objects.filter(uid__in=uids, status=Issue.Status.OPEN.value).count()
        return 0


class BaseIssueSerializer(serializers.ModelSerializer, BaseSerializer):

    description = serializers.CharField(source='get_description')
    comment_count = serializers.CharField(source='comments.count')
    mentioned_users = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')
    # last_comments = serializers.SerializerMethodField()
    # last_likes = serializers.SerializerMethodField()
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    type = serializers.CharField(source='type_label')
    status = serializers.CharField(source='status_label')
    priority = serializers.CharField(source='priority_label')
    project = serializers.JSONField(source='get_project')
    product = serializers.JSONField(source='get_product')

    class Meta:
        model = Issue
        fields = ('uid', 'description', 'title', 'created', 'privacy',
                  'comment_count', 'content_privacy', 'custom_privacy',
                  'mentioned_users', 'hashtags', 'type', 'attachment_details',
                  'status', 'closed_date', 'share_url', 'assigned_user',
                  'author', 'channel', 'priority', 'my_relations',
                  'last_comments', 'last_likes', 'product', 'likes_count', 'project')

    @cached
    def get_mentioned_users(self, obj):
        # is_exists = obj.mentioned_users.exists()
        # if obj.network_id and is_exists:
        #     return [SimplifiedUserSerializer.get_serialized_user(user) for user in obj.mentioned_users.all()]
        #     # return UserSerializer(obj.mentioned_users.all(), network=obj.network, many=True).data
        # elif is_exists:
        #     return UserSerializer(obj.mentioned_users.all(), many=True).data
        # else:
        #     return None
        users = [SimplifiedUserSerializer.get_serialized_user(user) for user in obj.mentioned_users.all()]
        if users:
            return users
        return None

    # def get_last_comments(self, obj):
    #     if obj.comments.exists():
    #         comment = obj.comments.select_related('user').first()  # Comment.summary_for_user(self, user)
    #         return CommentSerializer(instance=comment, network=obj.network).data
    #     return None

    # def get_last_likes(self, obj):
    #     like = obj.likes.select_related('user').first()
    #     if like:
    #         return [LikeSerializer(instance=like).data]
    #     return None


class IssueSerializer(BaseIssueSerializer):

    class Meta(BaseIssueSerializer.Meta):
        fields = BaseIssueSerializer.Meta.fields + (
            'development_time', 'elapsed_time', 'number_of_opens',
            'estimate', 'open_date', 'in_progress_date', 'fix_date', 'version_number', 'customer')


class ToDoSerializer(serializers.ModelSerializer):

    repeat_cycle = serializers.CharField(source='repeat_cycle_slug')
    repeat_freequency = serializers.CharField(source='repeat_freequency_slug')
    description = serializers.CharField(source='get_description')
    comment_count = serializers.CharField(source='comments.count')
    mentioned_users = serializers.SerializerMethodField()
    channel = serializers.JSONField(source='get_channel')
    # last_comments = serializers.SerializerMethodField()
    # last_likes = serializers.SerializerMethodField()
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    type = serializers.CharField(source='type_label')
    status = serializers.CharField(source='status_label')
    priority = serializers.CharField(source='priority_label')
    project = serializers.JSONField(source='get_project')
    product = serializers.JSONField(source='get_product')

    class Meta:
        model = Issue
        fields = ('uid', 'description', 'title', 'created', 'privacy',
                  'comment_count', 'content_privacy', 'custom_privacy',
                  'mentioned_users', 'hashtags', 'type', 'attachment_details',
                  'status', 'closed_date', 'share_url', 'assigned_user',
                  'author', 'channel', 'priority', 'my_relations',
                  'last_comments', 'last_likes', 'product', 'likes_count',
                  'repeat_cycle', 'one_off', 'related_content',
                  'due_time', 'post_uid', 'folder_details', 'number_of_opens', 'estimated_time',
                  'repeat_freequency', 'project')

    @cached
    def get_mentioned_users(self, obj):
        # is_exists = obj.mentioned_users.exists()
        # if obj.network_id and is_exists:
        #     return UserSerializer(obj.mentioned_users.all(), network=obj.network, many=True).data
        # elif is_exists:
        #     return UserSerializer(obj.mentioned_users.all(), many=True).data
        # else:
        #     return None
        users = [SimplifiedUserSerializer.get_serialized_user(user) for user in obj.mentioned_users.all()]
        if users:
            return users
        return None



class CustomerSerializer(BaseIssueSerializer):

    deal_type = serializers.CharField(source='deal_type_slug')
    sales_channel = serializers.CharField(source='sales_channel_slug')
    customer_type = serializers.CharField(source='customer_type_slug')
    address = serializers.JSONField(source='address_serialized_data')

    class Meta:
        model = Customer
        fields = BaseIssueSerializer.Meta.fields + (
            'deal_size', 'currency', 'deal_type', 'sales_channel', 'customer_type', 'address',
            'development_time', 'elapsed_time', 'number_of_opens',
            'estimate', 'open_date', 'in_progress_date', 'fix_date', 'version_number')
