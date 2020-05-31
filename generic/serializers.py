from rest_framework import serializers
from .models import Rating, Comment, Flag, Purchase, Voucher, RSVP, \
    Like, Share, Reminder, Request, Welcome, Invite, Follow


class RatingSerializer(serializers.ModelSerializer):

    class Meta:
        model = Rating
        fields = "__all__"


class CommentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Comment
        fields = "__all__"


class FlagSerializer(serializers.ModelSerializer):

    class Meta:
        model = Flag
        fields = "__all__"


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


class LikeSerializer(serializers.ModelSerializer):

    class Meta:
        model = Like
        fields = "__all__"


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
