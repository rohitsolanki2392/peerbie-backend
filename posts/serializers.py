
from rest_framework import serializers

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

    class Meta:
        model = Post
        fields = ('point', 'uid', 'author', 'network', 'body',
                  'commentable', 'condition',
                  'created', 'custom_privacy', 'duration', 'ends',
                  'join_url', 'meeting_id', 'meeting_password',
                  'mentioned_users', 'pinned_post',
                  'rating', 'recurrence',  'share_url',
                  'shareable', 'show_results', 'start_url', 'starts', 'state',
                  'title', 'type', 'comment_count'

                  #  'hashtags', 'last_comments', 'last_likes', 'likes_count',
                  # 'location_name', 'my_relations', 'new_post', 'post_type', 'price',
                  # 'privacy', 'rsvp_count', 'rsvp_maybe_count', 'rsvp_no_cunt', 'rsvp_yes_count',
                  # 'subcircle', 'total_vote_count', 'votes_formatted', 'welcome_count', 'url'
                  # 'welcome_post'
                  )

    def get_comment_count(self, obj):
        return obj.comments.count()


class VoteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Vote
        fields = "__all__"


class ChoiceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Choice
        fields = "__all__"
