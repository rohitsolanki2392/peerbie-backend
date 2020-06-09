"""Serializers for generic models"""
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers

from generic.models import (Rating, Comment, CommentAttachment, Flag, RSVP,
                            Like, Share, Reminder, Request, Welcome, Invite, Follow,
                            Purchase, Voucher)
from hashtags.models import HashTag
from network_settings.models import Location
from networks.models import Member, Network
from uploads.models import Upload


class GenericBaseSerializer(serializers.ModelSerializer):
    """Serializer of Device data, entered when a device first registered."""

    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')

    uid = serializers.UUIDField()
    created = serializers.DateTimeField()
    # content relationship
    content_type = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.all(), required=False)
    content_uid = serializers.UUIDField()
    content = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.all(), required=False)


class RatingSerializer(serializers.ModelSerializer):

    class Meta:
        model = Rating
        fields = "__all__"

    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)


class CommentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Comment
        fields = ['text', 'network']

    # text = serializers.CharField()
    # parent = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.all(), required=False)
    # attachments = serializers.PrimaryKeyRelatedField(queryset=Upload.objects.all(), required=False)
    # tags = serializers.PrimaryKeyRelatedField(queryset=HashTag.objects.all(), required=False)
    # mentioned_users = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False)
    # network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)


class FlagSerializer(serializers.ModelSerializer):

    class Meta:
        model = Flag
        fields = "__all__"

    reason = serializers.CharField()
    text = serializers.CharField()
    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)


class PurchaseSerializer(serializers.ModelSerializer):

    class Meta:
        model = Purchase
        fields = "__all__"


class VoucherSerializer(serializers.ModelSerializer):

    class Meta:
        model = Voucher
        fields = "__all__"


class RSVPSerializer(serializers.ModelSerializer):

    class Meta:
        model = RSVP
        fields = "__all__"

    attending = serializers.IntegerField()
    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)


class LikeSerializer(serializers.ModelSerializer):

    class Meta:
        model = Like
        fields = ('created', 'user', 'type', 'username')


class ShareSerializer(serializers.ModelSerializer):

    class Meta:
        model = Share
        fields = "__all__"


class ReminderSerializer(serializers.ModelSerializer):

    class Meta:
        model = Reminder
        fields = "__all__"


class RequestSerializer(serializers.ModelSerializer):

    class Meta:
        model = Request
        fields = "__all__"


class WelcomeSerializer(serializers.ModelSerializer):

    class Meta:
        model = Welcome
        fields = "__all__"


class InviteSerializer(serializers.ModelSerializer):

    class Meta:
        model = Invite
        fields = "__all__"


class FollowSerializer(serializers.ModelSerializer):

    class Meta:
        model = Follow
        fields = "__all__"


class CommentAttachmentSerializer(GenericBaseSerializer):
    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')
        model = CommentAttachment

    uid = serializers.UUIDField()
    comment = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.all(), required=False)
    type = serializers.IntegerField()
    upload = serializers.PrimaryKeyRelatedField(queryset=Upload.objects.all(), required=False)
    url = serializers.URLField()
    pdf = serializers.FileField()
    preview = serializers.CharField()
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all(), required=False)
    member = serializers.PrimaryKeyRelatedField(queryset=Member.objects.all(), required=False)

