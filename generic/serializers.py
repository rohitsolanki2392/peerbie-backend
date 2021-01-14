"""Serializers for generic models"""
# from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers

from generic.models import (Rating, Comment, CommentAttachment, Flag, RSVP,
                            Like, Share, Reminder, Request, Welcome, Invite, Follow,
                            Purchase, Voucher)
# from hashtags.models import HashTag
from network_settings.models import Location
from networks.models import Member, Network
from uploads.models import Upload
from utils.cache.utils import cached


class GenericBaseSerializer(serializers.ModelSerializer):
    """Serializer of Device data, entered when a device first registered."""

    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(GenericBaseSerializer, self).__init__(*args, **kwargs)

    uid = serializers.UUIDField()
    created = serializers.DateTimeField()
    # content relationship
    content_type = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.only('uid').all(), required=False)
    content_uid = serializers.UUIDField()
    content = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.only('uid').all(), required=False)


class RatingSerializer(serializers.ModelSerializer):

    class Meta:
        model = Rating
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RatingSerializer, self).__init__(*args, **kwargs)

    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.only('uid').all(), required=False)


class CommentParentSerializer(serializers.ModelSerializer):

    parent_username = serializers.CharField(source='user.profile.get_full_name')
    content_type = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CommentParentSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Comment
        fields = ('parent_username', 'content_type', 'content_uid',
                  'uid', 'text', 'user', 'created', 'attachment_details')

    def get_content_type(self, obj):
        return obj.content_type.model if obj.content_type else None

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer.get_serialized_user(obj.user)

        # return UserSerializer(instance=obj.user).data


class CommentSerializer(serializers.ModelSerializer):

    parent = serializers.SerializerMethodField()
    mentioned_users = serializers.SerializerMethodField()
    content_type = serializers.SerializerMethodField()
    hashtags = serializers.SerializerMethodField(method_name='get_tags')
    like_count = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()
    children_count = serializers.SerializerMethodField()
    children = serializers.SerializerMethodField()
    my_relations = serializers.SerializerMethodField(read_only=True)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CommentSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Comment
        fields = ('uid', 'text', 'parent', 'mentioned_users', 'content_type', 'content_uid',
                  'created', 'hashtags', 'attachment_details', 'like_count', 'children_count',
                  'children', 'user', 'my_relations')

    def get_my_relations(self, obj):
        return obj.my_relations(self.user) if self.user else None

    @cached
    def get_parent(self, obj):
        if obj.parent_id:
            data = CommentParentSerializer(instance=obj.parent, read_only=True).data
            # data['parent'] = True
            return data
        return None

    def get_content_type(self, obj):
        return obj.content_type.model if obj.content_type_id else None

    @cached
    def get_mentioned_users(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.network
        if obj.mentioned_users.exists():
            return UserSerializer(
                obj.mentioned_users.select_related('profile').prefetch_related(
                    'profile__images').all(), network=network, many=True, read_only=True).data
        else:
            return None

    @cached
    def get_tags(self, obj):
        return [{'uid': str(tag['uid']), 'name': tag['name']} for tag in obj.tags.values('uid', 'name')]

    def get_like_count(self, obj):
        return obj.likes.count()

    def get_children_count(self, obj):
        return obj.children.count()

    @cached
    def get_children(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.network
        return [{'uid': child.uid, 'text': child.text,
                 'user': UserSerializer(child.user,
                                        network=network, read_only=True).data} for child in obj.comment_set.select_related(
                'user', 'user__profile').prefetch_related('user__profile__images').only(
                'uid', 'text', 'user', 'user__profile', 'user__profile__images')]

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.network
        return UserSerializer.get_serialized_user(obj.user, network=network)

        # return UserSerializer(instance=obj.user, network=network, read_only=True).data


class FlagSerializer(serializers.ModelSerializer):

    reason = serializers.CharField()
    text = serializers.CharField()
    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.only('uid').all(), required=False)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(FlagSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Flag
        fields = "__all__"


class PurchaseSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(PurchaseSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Purchase
        fields = "__all__"


class VoucherSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(VoucherSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Voucher
        fields = "__all__"


class RSVPSerializer(serializers.ModelSerializer):

    attending = serializers.IntegerField()
    user = serializers.SerializerMethodField()
    # network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RSVPSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = RSVP
        fields = "__all__"

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.post.network \
            if getattr(obj, 'post', None) else getattr(obj.content, 'network', None)
        return UserSerializer(network=network, user=self.user, instance=obj.user).data


class LikeSerializer(serializers.ModelSerializer):

    username = serializers.CharField(source='user.profile.get_full_name')
    user = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(LikeSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Like
        fields = ('username', 'created', 'uid', 'user')

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.post.network if getattr(obj, 'post', None) else None
        return UserSerializer(network=network, user=self.user, instance=obj.user).data


class ShareSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(ShareSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Share
        fields = "__all__"


class ReminderSerializer(serializers.ModelSerializer):

    event_reminder_option = serializers.SerializerMethodField()
    reminder_option = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(ReminderSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Reminder
        fields = "__all__"

    def get_event_reminder_option(self, obj):
        if obj.event_reminder_option:
            return obj.EventReminderOptions.to_slug(obj.event_reminder_option)
        return None

    def get_reminder_option(self, obj):
        if obj.reminder_option:
            return obj.ReminderPeriod.to_slug(obj.reminder_option)
        return None


class RequestSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RequestSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Request
        fields = "__all__"


class WelcomeSerializer(serializers.ModelSerializer):
    user = serializers.SerializerMethodField(method_name='get_user')
    content_type = serializers.CharField(source='content_type.name')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(WelcomeSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Welcome
        fields = ['uid', 'content_type', 'content_uid', 'user']

    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(instance=obj.user).data


class InviteSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(InviteSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Invite
        fields = "__all__"


class FollowSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(FollowSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Follow
        fields = "__all__"


class CommentAttachmentSerializer(GenericBaseSerializer):

    uid = serializers.UUIDField()
    comment = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.only('uid').all(), required=False)
    type = serializers.IntegerField()
    upload = serializers.PrimaryKeyRelatedField(queryset=Upload.objects.only('uid').all(), required=False)
    url = serializers.URLField()
    pdf = serializers.FileField()
    preview = serializers.CharField()
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.only('uid').all(), required=False)
    member = serializers.PrimaryKeyRelatedField(queryset=Member.objects.only('uid').all(), required=False)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CommentAttachmentSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')
        model = CommentAttachment
