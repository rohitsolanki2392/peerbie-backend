
from rest_framework import serializers

# from generic.serializers import CommentSerializer, LikeSerializer
from hashtags.serializers import HashTagSerializer
from posts.models import Category, Post, Vote, Choice


class CategorySerializer(serializers.ModelSerializer):

    serviceCategory = serializers.CharField(source='service_category')

    class Meta:
        """Defining serializer meta data."""

        model = Category
        fields = ('serviceCategory', 'name', 'slug')


class PostSerializer(serializers.ModelSerializer):
    # from users.serializers import UserSerializer
    # attachments = serializers.DictField(source='attachment_details')
    # author = UserSerializer()
    comment_count = serializers.SerializerMethodField(method_name='get_comment_count')
    hashtags = HashTagSerializer(many=True, source='tags')
    new_post = serializers.SerializerMethodField(method_name='check_new_post', read_only=True)
    price = serializers.SerializerMethodField(method_name='get_price', read_only=True)
    # post_type = serializers.CharField(source='get_type_display')
    subcircle = serializers.CharField(source='channel')
    # type = serializers.CharField(source='category.slug')
    total_vote_count = serializers.IntegerField(source='vote_count')
    my_relations = serializers.SerializerMethodField(method_name='get_my_relations', read_only=True)
    # last_comments = serializers.SerializerMethodField(method_name='get_last_comments', read_only=True)
    # last_likes = serializers.SerializerMethodField(method_name='get_last_likes', read_only=True)
    # last_comments = CommentSerializer(source='comments.first', many=True)
    # last_likes = LikeSerializer(source='likes.first', many=True)

    class Meta:
        model = Post
        fields = ('point', 'uid', 'author', 'network', 'body',
                  'commentable', 'condition',
                  'created', 'custom_privacy', 'duration', 'ends',
                  'join_url', 'meeting_id', 'meeting_password',
                  'mentioned_users', 'pinned_post',
                  'rating', 'recurrence',  'share_url',
                  'shareable', 'show_results', 'start_url', 'starts', 'state',
                  'title', 'hashtags', 'new_post', 'price',
                  'subcircle', 'comment_count', 'welcome_post', 'my_relations',
                  'privacy', 'total_vote_count',
                  'likes_count', 'rsvp_count', 'rsvp_maybe_count', 'rsvp_no_count',
                  'rsvp_yes_count', 'url' ,
                  # 'last_comments', 'last_likes',
                  # 'type', 'post_type',

                  # needs optimisation
                  # 'welcome_count',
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
        from generic.serializers import CommentSerializer
        comment = obj.comments.first()
        # last_comment = comment.summarized_with_simplified_user(content=False, network=self.get_network)
        #         summarized['lastComments'] = [last_comment]
        return CommentSerializer(source='comments.first').data

    def get_last_likes(self, obj):
        from generic.serializers import LikeSerializer
        like = obj.likes.first()
        return LikeSerializer(source='likes.first').data

class VoteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Vote
        fields = "__all__"


class ChoiceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Choice
        fields = "__all__"
