
from rest_framework import serializers

from posts.models import Category, Post, Vote, Choice


class CategorySerializer(serializers.ModelSerializer):

    serviceCategory = serializers.CharField(source='service_category')

    class Meta:
        """Defining serializer meta data."""

        model = Category
        fields = ('serviceCategory', 'name', 'slug')


class PostSerializer(serializers.ModelSerializer):

    attachments = serializers.CharField(source='attachment_details')

    class Meta:
        model = Post
        exclude = ('point', )


class VoteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Vote
        fields = "__all__"


class ChoiceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Choice
        fields = "__all__"
