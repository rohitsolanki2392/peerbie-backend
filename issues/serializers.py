from rest_framework import serializers

from issues.models import Issue, Product, Project
from users.serializers import UserSerializer
from utils.datastructures import formatted_privacy_settings
# from generic.models import Like
from generic.serializers import CommentSerializer, LikeSerializer
from users.models import get_user_full_name
from posts.models import Post
from posts.serializers import ChoiceSerializer
from utils.cache.utils import cached


class ProductSerializer(serializers.ModelSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(ProductSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = Product
        fields = "__all__"

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(instance=obj.user, network=self.network, user=obj.user).data

    @cached
    def get_channel(self, obj):
        return {'uid': obj.channel_id, 'name': obj.channel.name} if obj.channel_id else None


class ProjectSerializer(serializers.ModelSerializer):

    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    user = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()
    open_count = serializers.SerializerMethodField()
    total_count = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(ProjectSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = Project
        fields = "__all__"

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(instance=obj.user, network=self.network, user=obj.user).data

    @cached
    def get_channel(self, obj):
        return {'uid': obj.channel_id, 'name': obj.channel.name} if obj.channel_id else None

    def get_open_count(self, obj):
        return Issue.objects.filter(project=obj, status=Issue.Status.OPEN.value).count()

    def get_total_count(self, obj):
        return Issue.objects.filter(project=obj).count()


class BaseIssueSerializer(serializers.ModelSerializer):

    description = serializers.SerializerMethodField()
    privacy = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()
    mentioned_users = serializers.SerializerMethodField()
    hashtags = serializers.SerializerMethodField()
    assigned_user = serializers.SerializerMethodField()
    author = serializers.SerializerMethodField()
    channel = serializers.SerializerMethodField()
    likes_count = serializers.SerializerMethodField()
    last_comments = serializers.SerializerMethodField()
    last_likes = serializers.SerializerMethodField()
    product = serializers.SerializerMethodField()
    project = serializers.SerializerMethodField()
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')
    type = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    priority = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = ('uid', 'description', 'title', 'created', 'privacy',
                  'comment_count', 'content_privacy', 'custom_privacy',
                  'mentioned_users', 'hashtags', 'type', 'attachment_details',
                  'status', 'closed_date', 'share_url', 'assigned_user',
                  'author', 'channel', 'priority', 'my_relations',
                  'last_comments', 'last_likes', 'product', 'likes_count', 'project')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(BaseIssueSerializer, self).__init__(*args, **kwargs)

    def get_description(self, obj):
        return obj.description if obj.description != obj.title else None

    @cached
    def get_privacy(self, obj):
        return formatted_privacy_settings(obj)

    def get_status(self, obj):
        return obj.Status.to_slug(obj.status)

    def get_priority(self, obj):
        return Issue.PriorityType.to_slug(obj.priority)

    # @cached
    def get_comment_count(self, obj):
        return obj.comments.count()

    def get_type(self, obj):
        return obj.Types.to_slug(obj.type)

    @cached
    def get_mentioned_users(self, obj):
        if obj.network_id and obj.mentioned_users.exists():
            return UserSerializer(obj.mentioned_users.all(), network=obj.network, many=True).data
        elif obj.mentioned_users.exists():
            return UserSerializer(obj.mentioned_users.all(), many=True).data
        else:
            return None

    @cached
    def get_hashtags(self, obj):
        return [{'uid': str(tag['uid']), 'name': tag['name']} for tag in obj.tags.values('uid', 'name')]

    @cached
    def get_assigned_user(self, obj):
        if obj.assignee:
            return UserSerializer(instance=obj.assignee, network=obj.network).data
        return None

    @cached
    def get_author(self, obj):
        return UserSerializer(instance=obj.user, network=obj.network).data

    @cached
    def get_channel(self, obj):
        return {'uid': obj.channel_id, 'name': obj.channel.name} if obj.channel_id else None

    # @cached
    def get_likes_count(self, obj):
        like = obj.likes.exclude(user=self.user).select_related('user').only(
            'user__username', 'user__first_name', 'user__last_name').first()
        if like:
            return {'user': get_user_full_name(like.user), 'count': obj.likes.count()}
        return {'count': obj.likes.count()}

    def get_last_comments(self, obj):
        if obj.comments.exists():
            comment = obj.comments.select_related('user').first()  # Comment.summary_for_user(self, user)
            return CommentSerializer(instance=comment, network=obj.network).data
        return None

    def get_last_likes(self, obj):
        like = obj.likes.select_related('user').first()
        if like:
            return [LikeSerializer(instance=like, network=obj.network).data]
        return None

    @cached
    def get_product(self, obj):
        if obj.product_id:
            return ProductSerializer(instance=obj.product).data
        return None

    @cached
    def get_project(self, obj):
        if obj.project:
            return ProjectSerializer(instance=obj.project).data
        return None


class IssueSerializer(BaseIssueSerializer):

    class Meta(BaseIssueSerializer.Meta):
        fields = BaseIssueSerializer.Meta.fields + (
            'development_time', 'elapsed_time', 'number_of_opens',
            'estimate', 'open_date', 'in_progress_date', 'fix_date', 'version_number')


class ToDoSerializer(BaseIssueSerializer):

    repeat_cycle = serializers.SerializerMethodField()
    related_content = serializers.SerializerMethodField()
    post_uid = serializers.SerializerMethodField()
    folder_details = serializers.SerializerMethodField()
    repeat_freequency = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = ('repeat_cycle', 'assigned_user', 'one_off', 'related_content',
                  'due_time', 'post_uid', 'folder_details', 'number_of_opens', 'estimated_time',
                  'repeat_freequency'
                  ) + BaseIssueSerializer.Meta.fields

    def get_repeat_cycle(self, obj):
        return Issue.RepeatCycles.to_slug(obj.repeat_cycle)

    def get_repeat_freequency(self, obj):
        return Issue.RepeatFreequency.to_slug(obj.repeat_freequency) if obj.repeat_freequency else None

    @cached
    def get_post_uid(self, obj):
        return obj.folder.post_uid if obj.folder_id else None

    @cached
    def get_folder_details(self, obj):
        if obj.folder:
            return {'uid': obj.folder.uid, 'name': obj.folder.name,
                    'content_privacy': obj.folder.content_privacy,
                    'channel': {
                        'name': obj.folder.channel.name,
                        'uid': obj.folder.channel_id} if obj.folder.channel else {},
                    'custom_privacy': obj.folder.formatted_custom_privacy}
        return None

    @cached
    def get_related_content(self, obj):
        result = {}
        if obj.linked_issue_id:
            result['attachment_details'] = obj.linked_issue.attachment_details
            result['title'] = obj.linked_issue.title
            result['type'] = Issue.Types.to_slug(obj.linked_issue.type)
            result['content_uid'] = obj.linked_issue.uid
            result['content_type'] = 'issue'
        elif obj.linked_post_id:
            result['attachment_details'] = obj.linked_post.attachment_details
            result['title'] = obj.linked_post.title
            result['type'] = Post.Types.to_slug(obj.linked_post.type)
            result['content_uid'] = obj.linked_post.uid
            result['content_type'] = 'post'
            if obj.linked_post.type == Post.Types.QUESTION.value:
                result['choices'] = ChoiceSerializer(obj.linked_post.choices.all(), many=True).data
        return result
