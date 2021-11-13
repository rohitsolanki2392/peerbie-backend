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
from api.serializers import BaseSerializer, BaseModelSerializer
from users.models import get_user_full_name


class GenericBaseSerializer(serializers.ModelSerializer, BaseSerializer):
    """Serializer of Device data, entered when a device first registered."""

    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')

    uid = serializers.UUIDField()
    created = serializers.DateTimeField()
    # content relationship
    content_type = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.only('uid').all(), required=False)
    content_uid = serializers.UUIDField()
    content = serializers.PrimaryKeyRelatedField(queryset=ContentType.objects.only('uid').all(), required=False)


class RatingSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Rating
        fields = "__all__"

    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.only('uid').all(), required=False)


class CommentParentSerializer(BaseModelSerializer):

    @cached
    def _summarized(self, obj):
        return {
            'parent_username': get_user_full_name(obj.user),
            'content_type': self.get_content_type(obj),
            'content_uid': obj.content_uid,
            'uid': obj.uid,
            'text': obj.text,
            'user': self.get_user(obj),
            'created': obj.created,
            'attachment_details': obj.attachment_details
        }

    @cached
    def _simplified(self, obj):
        return {}

    def get_content_type(self, obj):
        return obj.content_type.model if obj.content_type else None

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(obj.user, network=obj.network).data


# class CommentParentSerializer(serializers.ModelSerializer, BaseSerializer):

#     #parent_username = serializers.SerializerMethodField()
#     parent_username = serializers.CharField(source='user.profile.get_full_name')

#     content_type = serializers.SerializerMethodField()
#     user = serializers.SerializerMethodField()

#     class Meta:
#         model = Comment
#         fields = ('parent_username', 'content_type', 'content_uid',
#                   'uid', 'text', 'user', 'created', 'attachment_details')

#     def get_content_type(self, obj):
#         return obj.content_type.model if obj.content_type else None

#     @cached
#     def get_user(self, obj):
#         from users.serializers import UserSerializer
#         return UserSerializer(obj.user).data

#         # return UserSerializer(instance=obj.user).data

#     # def get_parent_username(self, obj):
#     #     return self.get_user(self.user)['name']


class CommentSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)

        data.update({
            'my_relations': self.get_my_relations(obj),
            'text': obj.text,

        })

        return data

    @cached
    def _simplified(self, obj):
        return {'uid': obj.uid,
                'text': obj.text,
                'parent': self.get_parent(obj),
                'mentioned_users': self.get_mentioned_users(obj),
                'content_type': obj.content_type.model if obj.content_type_id else None,
                'content_uid': obj.content_uid,
                'created': obj.created,
                'hashtags': self.get_tags(obj),
                'attachment_details': obj.attachment_details,
                'like_count': obj.likes.count(),
                'children_count': obj.children.count(),
                'children': self.get_children(obj),
                'user': self.get_user(obj)
                }

    @cached
    def get_parent(self, obj):
        if obj.parent_id:
            data = CommentParentSerializer(instance=obj.parent).data
            # data['parent'] = True
            return data
        return None

    @cached
    def get_mentioned_users(self, obj):
        from users.serializers import UserSerializer
        if obj.mentioned_users.exists():
            return UserSerializer(
                obj.mentioned_users.select_related('profile').prefetch_related(
                    'profile__images').all(), many=True, property='_summarized', network=obj.network).data
        else:
            return None

    @cached
    def get_tags(self, obj):
        return [{'uid': str(tag['uid']), 'name': tag['name']} for tag in obj.tags.values('uid', 'name')]

    @cached
    def get_children(self, obj):
        from users.serializers import UserSerializer
        network = self.network or obj.network
        return [{'uid': child.uid, 'text': child.text,
                 'user': UserSerializer(child.user, network=network).data} for child in obj.comment_set.select_related(
                'user', 'user__profile').prefetch_related('user__profile__images').only(
                'uid', 'text', 'user', 'user__profile', 'user__profile__images')]

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = obj.network
        return UserSerializer(obj.user, network=network).data

    def get_my_relations(self, obj):
        return {
            'like': getattr(obj, 'rel_like', None),
            'flag': getattr(obj, 'rel_flagged', None),
        }


# class CommentSerializer(serializers.ModelSerializer, BaseSerializer):

#     parent = serializers.SerializerMethodField()
#     mentioned_users = serializers.SerializerMethodField()
#     content_type = serializers.SerializerMethodField()
#     hashtags = serializers.SerializerMethodField(method_name='get_tags')
#     like_count = serializers.SerializerMethodField()
#     user = serializers.SerializerMethodField()
#     children_count = serializers.SerializerMethodField()
#     children = serializers.SerializerMethodField()
#     my_relations = serializers.SerializerMethodField(read_only=True)

#     class Meta:
#         model = Comment
#         fields = ('uid', 'text', 'parent', 'mentioned_users', 'content_type', 'content_uid',
#                   'created', 'hashtags', 'attachment_details', 'like_count', 'children_count',
#                   'children', 'user', 'my_relations')

#     def get_my_relations(self, obj):
#         return obj.my_relations(self.user) if self.user else None

#     @cached
#     def get_parent(self, obj):
#         if obj.parent_id:
#             data = CommentParentSerializer(instance=obj.parent, read_only=True).data
#             # data['parent'] = True
#             return data
#         return None

#     def get_content_type(self, obj):
#         return obj.content_type.model if obj.content_type_id else None

#     @cached
#     def get_mentioned_users(self, obj):
#         from users.serializers import SimplifiedUserSerializer
#         network = obj.network
#         if obj.mentioned_users.exists():
#             # return UserSerializer(
#             #     obj.mentioned_users.select_related('profile').prefetch_related(
#             #         'profile__images').all(), network=network, many=True, read_only=True).data
#             return [SimplifiedUserSerializer.get_serialized_user(user) for user in obj.mentioned_users.select_related('profile').prefetch_related(
#                     'profile__images').all()]
#         else:
#             return None

#     @cached
#     def get_tags(self, obj):
#         return [{'uid': str(tag['uid']), 'name': tag['name']} for tag in obj.tags.values('uid', 'name')]

#     def get_like_count(self, obj):
#         return obj.likes.count()

#     def get_children_count(self, obj):
#         return obj.children.count()

#     @cached
#     def get_children(self, obj):
#         from users.serializers import UserSerializer
#         network = self.network or obj.network
#         return [{'uid': child.uid, 'text': child.text,
#                  'user': UserSerializer(child.user, network=network).data} for child in obj.comment_set.select_related(
#                 'user', 'user__profile').prefetch_related('user__profile__images').only(
#                 'uid', 'text', 'user', 'user__profile', 'user__profile__images')]

#     @cached
#     def get_user(self, obj):
#         from users.serializers import UserSerializer
#         network = obj.network
#         return UserSerializer(obj.user, network=network).data

#         # return UserSerializer(instance=obj.user, network=network, read_only=True).data


class FlagSerializer(serializers.ModelSerializer, BaseSerializer):

    reason = serializers.CharField()
    text = serializers.CharField()
    network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.only('uid').all(), required=False)

    class Meta:
        model = Flag
        fields = "__all__"


class PurchaseSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Purchase
        fields = "__all__"


class VoucherSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Voucher
        fields = "__all__"


class RSVPSerializer(serializers.ModelSerializer, BaseSerializer):

    attending = serializers.IntegerField()
    user = serializers.SerializerMethodField()
    # network = serializers.PrimaryKeyRelatedField(queryset=Network.objects.all(), required=False)

    class Meta:
        model = RSVP
        fields = "__all__"

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = obj.post.network if getattr(obj, 'post', None) else getattr(obj.content, 'network', None)
        return UserSerializer(obj.user, network=network, user=obj.user).data


class LikeSerializer(serializers.ModelSerializer, BaseSerializer):

    username = serializers.CharField(source='user.profile.get_full_name')
    user = serializers.SerializerMethodField()

    class Meta:
        model = Like
        fields = ('username', 'created', 'uid', 'user')

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        network = obj.post.network if getattr(obj, 'post', None) else getattr(obj.content, 'network', None)
        if not network:
            if getattr(obj.content, 'content', None) and getattr(obj.content.content, 'network', None):
                network = obj.content.content.network
        return UserSerializer(obj.user, network=network, user=obj.user, property='_summarized').data


class ShareSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Share
        fields = "__all__"


class ReminderSerializer(serializers.ModelSerializer, BaseSerializer):

    event_reminder_option = serializers.SerializerMethodField()
    reminder_option = serializers.SerializerMethodField()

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


class RequestSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Request
        fields = "__all__"


class WelcomeSerializer(serializers.ModelSerializer, BaseSerializer):
    user = serializers.SerializerMethodField(method_name='get_user')
    content_type = serializers.CharField(source='content_type.name')

    class Meta:
        model = Welcome
        fields = ['uid', 'content_type', 'content_uid', 'user']

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(obj.user, network=self.network).data


class InviteSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Invite
        fields = "__all__"


class SectionSerializer(BaseModelSerializer):

    @cached
    def _summarized(self, obj):
        return {
            'uid': obj.uid,
            'name': obj.name,
            'user': self.get_user(obj),
            'created': obj.created,
            'network': obj.network_id,
            'todo': obj.todo_id,
            'project_count': obj.project_id,
            'subTaskCount': obj.sub_tasks_count,
            'projectCount': obj.project_count,
            'todolistCount': obj.todolist_count,
            'order': obj.order

        }

    @cached
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'name': obj.name,
            'user': self.get_user(obj),
            'created': obj.created,
            'network': obj.network_id,
            'todo': obj.todo_id,
            'project_count': obj.project_id,

        }

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer
        return UserSerializer(obj.user, network=obj.network).data


class FollowSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Follow
        fields = "__all__"


class CommentAttachmentSerializer(GenericBaseSerializer, BaseSerializer):

    uid = serializers.UUIDField()
    comment = serializers.PrimaryKeyRelatedField(queryset=Comment.objects.only('uid').all(), required=False)
    type = serializers.IntegerField()
    upload = serializers.PrimaryKeyRelatedField(queryset=Upload.objects.only('uid').all(), required=False)
    url = serializers.URLField()
    pdf = serializers.FileField()
    preview = serializers.CharField()
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.only('uid').all(), required=False)
    member = serializers.PrimaryKeyRelatedField(queryset=Member.objects.only('uid').all(), required=False)

    class Meta:
        """Defining serializer meta data."""
        fields = ('uid', 'created', 'username')
        model = CommentAttachment
