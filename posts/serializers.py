
from rest_framework import serializers
from datetime import timedelta
from django.contrib.contenttypes.models import ContentType
from django.db.models import CharField, Value
from django.db.models.functions import Concat

from generic.serializers import CommentSerializer
from hashtags.serializers import HashTagSerializer
from posts.models import Category, Post, Vote, Choice
from folders.models import FolderContents, Folder
from issues.models import Issue, ToDo
# from generic.models import Like


class CategorySerializer(serializers.ModelSerializer):

    serviceCategory = serializers.BooleanField(source='service_category')

    class Meta:
        """Defining serializer meta data."""

        model = Category
        fields = ('serviceCategory', 'name', 'slug')


class VoteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Vote
        fields = "__all__"


class ChoiceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Choice
        fields = "__all__"


class PostSerializer(serializers.ModelSerializer):
    # attachments = serializers.JSONField(source='attachment_details')
    author = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField(method_name='get_comment_count')
    hashtags = HashTagSerializer(many=True, source='tags')
    new_post = serializers.SerializerMethodField(method_name='check_new_post', read_only=True)
    price = serializers.SerializerMethodField(method_name='get_price', read_only=True)
    post_type = serializers.SerializerMethodField()
    condition = serializers.SerializerMethodField()
    state = serializers.SerializerMethodField()

    # channel = serializers.CharField(source='channel')
    type = serializers.CharField(source='category.slug')
    total_vote_count = serializers.IntegerField(source='vote_count')
    my_relations = serializers.SerializerMethodField(method_name='get_my_relations', read_only=True)
    last_comments = serializers.SerializerMethodField(method_name='get_last_comments', read_only=True)
    # last_likes = serializers.SerializerMethodField(method_name='get_last_likes', read_only=True)

    likes_count = serializers.SerializerMethodField()
    welcome_count = serializers.SerializerMethodField()
    todolist = serializers.SerializerMethodField()
    choices = ChoiceSerializer(many=True)
    custom_privacy = serializers.JSONField(source='formatted_custom_privacy')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(PostSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Post
        fields = ('point', 'uid', 'author', 'network', 'body',
                  'commentable', 'condition',
                  'created', 'custom_privacy', 'duration', 'ends',
                  'join_url', 'meeting_id', 'meeting_password',
                  'mentioned_users', 'pinned_post',
                  'rating', 'recurrence', 'share_url',
                  'shareable', 'show_results', 'start_url', 'starts', 'state',
                  'title', 'hashtags', 'new_post', 'price',
                  'channel', 'comment_count', 'welcome_post', 'my_relations',
                  'privacy', 'total_vote_count',
                  'likes_count', 'rsvp_count', 'rsvp_maybe_count', 'rsvp_no_count',
                  'rsvp_yes_count', 'url', 'attachment_details',
                  'last_comments', 'content_privacy',
                  'type', 'post_type', 'todolist', 'choices',

                  # needs optimisation
                  'welcome_count',
                  'location_name',
                  'votes_formatted'

                  )

    def check_new_post(self, obj):
        return True if getattr(obj, 'posts_last_seen', False) else False

    def get_price(self, obj):
        return {
            'sellPrice': float(obj.price_high) if obj.price_high else 0,
            'fixed': obj.fixed_price
        }

    def get_condition(self, obj):
        return Post.ConditionType.to_slug(obj.condition)

    def get_state(self, obj):
        return Post.States.to_slug(obj.state)

    def get_comment_count(self, obj):
        return obj.comments.count()

    def get_my_relations(self, obj):
        return {
            'rsvp': getattr(obj, 'rel_rsvp', None),
            'like': getattr(obj, 'rel_like', None),
            'flagged': getattr(obj, 'rel_flagged', None),
            'attending': getattr(obj, 'rel_rsvp_attend', None),
            'welcome': getattr(obj, 'rel_welcome', None),
            'vote': getattr(obj, 'rel_vote', None),
            'choice': getattr(obj, 'rel_choice', None),
            'muted': getattr(obj, 'rel_muted', None),
            'reminder': getattr(obj, 'rel_reminder', None)
        }

    def get_last_comments(self, obj):
        if obj.last_comment:
            return CommentSerializer(instance=obj.last_comment).data
        return None

    # def get_last_likes(self, obj):
    #     like = obj.likes.first()
    #     return LikeSerializer(instance=like).data

    def get_likes_count(self, obj):
        if obj.likes.count() > 1:
            return ', '.join(obj.likes[:2].annotate(
                full_name=Concat(
                    'user__first_name', Value(' '),
                    'user__last_name', output_field=CharField())).values_list('full_name', flat=True))
        else:
            return obj.likes.annotate(
                full_name=Concat('user__first_name', Value(' '),
                                 'user__last_name', output_field=CharField())).values_list(
                'full_name', flat=True).first()

    def get_welcome_count(self, obj):
        return obj.welcome_count(self.user)

    def get_post_type(self, obj):
        return obj.Types.to_slug(obj.type)

    def get_todolist(self, obj):
        summarized = {}
        if obj.folder:
            todo_uids = FolderContents.objects.filter(
                folder=obj.folder,
                content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
            todos = ToDo.objects.filter(uid__in=todo_uids)
            summarized['todolist'] = {
                'uid': obj.folder_id,
                'openTodos': todos.filter(status=Issue.Status.OPEN.value).count(),
                'closedTodos': todos.filter(status=Issue.Status.CLOSED.value).count(),
            }
            if self.folder.repeat_cycle == Folder.RepeatCycles.DAILY.value:
                end = self.created
                summarized['todolist']['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date=end.date()).count()
            elif self.folder.repeat_cycle == Folder.RepeatCycles.WEEKLY.value:
                end = self.created + timedelta(days=5)
                summarized['todolist']['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED.value, closed_date__date=end.date()).count()
            elif self.folder.repeat_cycle == Folder.RepeatCycles.MONTHLY:
                end = self.created + timedelta(days=30)
                summarized['todolist']['closedTodos'] = todos.filter(
                    status=Issue.Status.CLOSED, closed_date__date=end.date()).count()
            summarized['todolist']['totalCount'] = summarized['todolist']['closedTodos'] + \
                summarized['todolist']['openTodos']
        return summarized

    def get_author(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(instance=obj.author, context={'network': self.network, 'user': self.user}).data
