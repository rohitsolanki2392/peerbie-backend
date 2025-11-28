"""Serializers for generic models"""
# from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from rest_framework import serializers

from generic.models import Comment, SectionAttachments
from utils.cache.utils import cached
from api.serializers import BaseSerializer, BaseModelSerializer
from users.models import get_user_full_name
from issues.models import ToDo


class GenericBaseSerializer(serializers.ModelSerializer, BaseSerializer):
    """Serializer of Device data, entered when a device first registered."""

    class Meta:
        """Defining serializer meta data."""

        fields = ("uid", "created", "username")

    uid = serializers.UUIDField()
    created = serializers.DateTimeField()
    # content relationship
    content_type = serializers.PrimaryKeyRelatedField(
        queryset=ContentType.objects.only("uid").all(), required=False
    )
    content_uid = serializers.UUIDField()
    content = serializers.PrimaryKeyRelatedField(
        queryset=ContentType.objects.only("uid").all(), required=False
    )


class RatingSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "network": obj.network_id,
            "rating": obj.rating,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": obj.user.profile.get_full_name,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class CommentParentSerializer(BaseModelSerializer):
    @cached(timeout=600, version=2)
    def _summarized(self, obj):
        return {
            "parent_username": get_user_full_name(obj.user),
            "content_type": self.get_content_type(obj),
            "content_uid": obj.content_uid,
            "uid": obj.uid,
            "text": obj.text,
            "user": self.get_user(obj),
            "created": obj.created,
            "attachment_details": obj.attachment_details,
        }

    def _simplified(self, obj):
        return {}

    def get_content_type(self, obj):
        return obj.content_type.model if obj.content_type else None

    def get_user(self, obj):
        from users.serializers import UserSerializer

        return UserSerializer(obj.user, network=obj.network).data


class CommentSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = self._simplified(obj)

        data.update(
            {
                "my_relations": self.get_my_relations(obj),
                "text": obj.text,
                "reply_count": len(obj.get_children([])) if not obj.parent else 0,
                "unread_count": self.get_unread_message_count(obj),
                "mentioned_users": self.get_mentioned_users(obj),
                "userMentioned": self.is_user_mentioned(obj),
            }
        )

        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "text": obj.text,
            "parent": self.get_parent(obj),
            "mentioned_users": self.get_mentioned_users(obj),
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "created": obj.created,
            "hashtags": self.get_tags(obj),
            "attachment_details": obj.attachment_details,
            "like_count": obj.likes.count(),
            # 'children_count': obj.children.count(),
            # 'children': self.get_children(obj),
            "user": self.get_user(obj),
            "view_count": obj.visited_users.all().count(),
            "ai_comment": obj.ai_comment,
            "userMentioned": self.is_user_mentioned(obj),
        }

    def get_unread_message_count(self, obj):
        count = 0
        if not obj.parent_id:
            for child in obj.get_children([]):
                child_comment = Comment.objects.get(uid=child)
                if self.user not in child_comment.visited_users.all():
                    count += 1
        return count

    @cached
    def get_parent(self, obj):
        if obj.parent_id:
            data = CommentParentSerializer(instance=obj.parent).data
            # data['parent'] = True
            return data
        return None

    def is_user_mentioned(self, obj):
        if not self.user:
            return False

        # Collect mentioned + visited on the object
        mentioned = set(obj.mentioned_users.all())
        visited = set(obj.visited_users.all())

        child_uids = obj.get_children([])
        children = Comment.objects.filter(uid__in=child_uids).order_by("-created").distinct()
        # Include children
        for child in children:
            mentioned.update(child.mentioned_users.all())
            visited.update(child.visited_users.all())

        return self.user in mentioned and self.user not in visited

    @cached
    def get_mentioned_users(self, obj):
        from users.serializers import UserSerializer

        if obj.mentioned_users.exists():
            return UserSerializer(
                obj.mentioned_users.select_related("profile")
                .prefetch_related("profile__images")
                .all(),
                many=True,
                property="_summarized",
                network=obj.network,
            ).data
        else:
            return None

    @cached
    def get_tags(self, obj):
        return [
            {"uid": str(tag["uid"]), "name": tag["name"]}
            for tag in obj.tags.values("uid", "name")
        ]

    @cached
    def get_children(self, obj):
        from users.serializers import UserSerializer

        network = self.network or obj.network
        return [
            {
                "uid": child.uid,
                "text": child.text,
                "user": UserSerializer(child.user, network=network).data,
            }
            for child in obj.comment_set.select_related("user", "user__profile")
            .prefetch_related("user__profile__images")
            .only("uid", "text", "user", "user__profile", "user__profile__images")
        ]

    def get_user(self, obj):
        from users.serializers import UserSerializer

        network = obj.network
        return UserSerializer(obj.user, network=network).data

    def get_my_relations(self, obj):
        return {
            "like": getattr(obj, "rel_like", None),
            "flag": getattr(obj, "rel_flagged", None),
        }


class FlagSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "network": obj.network_id,
            "reason": obj.reason,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": obj.user.profile.get_full_name,
            "text": obj.text,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class PurchaseSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "network": obj.network_id,
            "savings": obj.savings,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": obj.user.profile.get_full_name,
            "total_spent": obj.total_spent,
            "redemption_amount": obj.redemption_amount,
            "at_location": obj.at_location,
            "redeemed": obj.redeemed,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class VoucherSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "network": obj.network_id,
            "state": obj.state,
            "savings": obj.savings,
            "item_value": obj.item_value,
            "quantity": obj.quantity,
            "expires": obj.expires,
            "used": obj.used,
            "refunded": obj.refunded,
            "code": obj.code,
            "total_spent": obj.total_spent,
            "gift_to_name": obj.gift_to_name,
            "gift_to_email": obj.gift_to_email,
            "gift_to_message": obj.gift_to_message,
            "gift_delivery_method": obj.gift_delivery_method,
            "item_type": obj.item_type,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": obj.user.profile.get_full_name,
            "gift_flag": obj.gift_flag,
            "gift_user": obj.gift_user,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class RSVPSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "network": obj.network_id,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": self.get_user(obj),
            # 'redemption_amount': obj.redemption_amount,
            # 'at_location': obj.at_location,
            # 'redeemed': obj.redeemed,
            "attending": obj.attending,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer

        network = (
            obj.post.network
            if getattr(obj, "post", None)
            else getattr(obj.content, "network", None)
        )
        return UserSerializer(obj.user, network=network, user=obj.user).data


class LikeSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "username": obj.user.profile.get_full_name,
            "network": obj.network_id,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": self.get_user(obj),
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer

        network = (
            obj.post.network
            if getattr(obj, "post", None)
            else getattr(obj.content, "network", None)
        )
        if not network:
            if getattr(obj.content, "content", None) and getattr(
                obj.content.content, "network", None
            ):
                network = obj.content.content.network
        return UserSerializer(
            obj.user, network=network, user=obj.user, property="_summarized"
        ).data


class ShareSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "username": obj.user.profile.get_full_name,
            "network": obj.network_id,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "short_url": obj.short_url,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class ReminderSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "username": obj.user.profile.get_full_name,
            "event_reminder_option": self.get_event_reminder_option(obj),
            "reminder_option": self.get_reminder_option(obj),
            "network": obj.network_id,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "end": obj.end,
            "repeat": obj.repeat,
            "reminder_at": obj.reminder_at,
            "user": obj.user_id,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_event_reminder_option(self, obj):
        if obj.event_reminder_option:
            return obj.EventReminderOptions.to_slug(obj.event_reminder_option)
        return None

    def get_reminder_option(self, obj):
        if obj.reminder_option:
            return obj.ReminderPeriod.to_slug(obj.reminder_option)
        return None


class RequestSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "username": obj.user.profile.get_full_name,
            "modified": obj.modified,
            "state": obj.state,
            "anonymous_requests": obj.anonymous_requests,
            "network": obj.network_id,
            "uid": obj.uid,
            "created": obj.created,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "request_type": obj.request_type,
            "user": self.get_user(obj),
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer

        network = (
            obj.post.network
            if getattr(obj, "post", None)
            else getattr(obj.content, "network", None)
        )
        if not network:
            if getattr(obj.content, "content", None) and getattr(
                obj.content.content, "network", None
            ):
                network = obj.content.content.network
        return UserSerializer(
            obj.user, network=network, user=obj.user, property="_summarized"
        ).data


class WelcomeSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "user": self.get_user(obj),
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        from users.serializers import UserSerializer

        return UserSerializer(obj.user, network=self.network).data


class InviteSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "state": obj.state,
            "method": obj.method,
            "method_value": obj.method_value,
            "context": obj.context,
            "context_id": obj.context_id,
            "user": obj.user_id,
            "invited_user": obj.invited_user_id,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class SectionSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        data.update(
            {
                "subTaskCount": obj.sub_tasks_count,
                "projectCount": obj.project_count,
                "todolistCount": obj.todolist_count,
                "order": obj.order,
            }
        )
        data.update(self.get_counts(obj))
        return data

    def get_counts(self, obj):
        todo_uids = SectionAttachments.objects.filter(section=obj).values_list(
            "todo_id", flat=True
        )
        queryset = ToDo.all_objects.filter(uid__in=todo_uids)
        return {
            "totalCount": queryset.count(),
            "openCount": queryset.filter(status=ToDo.Status.OPEN.value).count(),
            "closedCount": queryset.filter(status=ToDo.Status.CLOSED.value).count(),
            "userCount": queryset.filter(
                assignee=self.user, status=ToDo.Status.OPEN.value
            ).count()
            if self.user
            else 0,
        }

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "name": obj.name,
            "user": self.get_user(obj),
            "created": obj.created,
            "network": obj.network_id,
            "todo": obj.todo_id,
            "project_count": obj.project_id,
        }

    def get_user(self, obj):
        from users.serializers import UserSerializer

        return UserSerializer(obj.user, network=obj.network).data


class FollowSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "content_type": obj.content_type.model if obj.content_type_id else None,
            "content_uid": obj.content_uid,
            "network": obj.network_id,
            "user": obj.user_id,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class CommentAttachmentSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "comment": obj.comment_id,
            "type": obj.type,
            "upload": obj.upload.uid if obj.upload else None,
            "url": obj.url,
            "preview": obj.preview,
            "location": obj.location_id if obj.location else None,
            "member": obj.member_id if obj.member else None,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)
