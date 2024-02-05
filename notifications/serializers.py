from notifications.models import InAppNotifications, InAppNotificationType
from notifications.models import InAppNotifications, InAppNotificationType
from users.serializers import UserSerializer
from users.models import get_user_full_name
from folders.models import ToDoList
from issues.models import ToDo
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from relationships.models import Relationship


class UserNotificationSerializer(BaseModelSerializer):
    def get_muted_user(self, obj):
        return get_user_full_name(obj.muted_user) if obj.muted_user else None

    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": obj.user.profile.get_full_name,
            "mute_period": obj.mute_period,
            "mute_uid": obj.uid,
            "notification_method": obj.notification_method,
            "notification_type": obj.get_notification_type,
            "muted_user": self.get_muted_user(obj),
            "muted_content": obj.get_content_serializer,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class InAppNotificationSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(timeout=21600)
    def _simplified_cahed(self, obj):
        data = {
            "uid": obj.uid,
            "body": self.get_body(obj),
            "title": self.get_title(obj),
            "content_type": self.get_content_type(obj),
            "collection_id": obj.collection_id,
            "url": obj.follow_url,
            "created": obj.created,
            "common_title": obj.get_common_title,
            "post_uid": self.get_post_uid(obj),
            "slug": obj.inappnotification_type.slug
            if obj.inappnotification_type_id
            else None,
            "state": self.get_state(obj),
            "user": self.get_user(obj),
            "channel": self.get_channel(obj),
            "network_id": obj.network_id,
            "type": self.get_type(obj),
            "public": obj.public,
            "content_uid": obj.content_uid,
            "parent_type": self.get_parent_type(obj),
            "parent_uid": self.get_parent_uid(obj),
            "parent_comment_uid": str(obj.content.get_parent().uid)
            if getattr(obj.content, "get_parent", None)
            else None,
        }

        return data

    def _simplified(self, obj):
        data = self._simplified_cahed(obj)
        if obj.content and isinstance(obj.content, Relationship):
            obj.content.refresh_from_db()
            data["relationship_state"] = obj.content.state_slug
        return  data

    @cached
    def get_content_type(self, obj):
        content_type = obj.content_type.model if obj.content_type_id else None
        if content_type:
            if (
                content_type == "folder"
                and ToDoList.objects.filter(uid=obj.content_uid).exists()
            ):
                todolist = (
                    ToDoList.objects.filter(uid=obj.content_uid)
                    .values("collection_type")
                    .first()
                )
                if (
                    todolist["collection_type"]
                    == ToDoList.CollectionTypes.TODOLIST.value
                ):
                    return "todolist"
            if (
                content_type == "issue"
                and ToDo.objects.filter(uid=obj.content_uid).exists()
            ):
                return "todo"
        if obj.inappnotification_type.slug in ["forgot-end-day", "forgot-start-day"]:
            content_type = "StatusUpdate"
        if obj.inappnotification_type.slug in [
            "pending-tasks-complete",
            "create-todo-tasks",
            "congrats-end-day",
        ]:
            content_type = "TaskUpdate"
        return content_type

    @cached
    def get_post_uid(self, obj):
        return getattr(obj.content, "post_uid", None)

    def get_type(self, obj):
        return InAppNotificationType.Types.to_slug(obj.inappnotification_type.type)

    def get_state(self, obj):
        return InAppNotifications.States.to_slug(obj.state)

    def get_body(self, obj):
        return obj.generate_body()

    def get_title(self, obj):
        return obj.generate_title

    # @cached
    def get_parent_type(self, obj):
        return obj.get_parent_type

    # @cached
    def get_parent_uid(self, obj):
        return obj.get_parent_type_uid

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network, user=obj.user).data

    def get_channel(self, obj):
        if obj.channel_id:
            return obj.channel.simplified
        return None


class UserNetworkNotificationSettingSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "mute_period": obj.mute_period,
            "mute_from": obj.mute_from,
            "notification_type": obj.notification_type,
            "user": obj.user_id,
            "network": obj.network_id,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class UserContentNotificationSerializer(BaseModelSerializer):
    """docstring for UserContentNotificationSerializer"""

    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "created": obj.created,
            "network": obj.network_id,
            "content_uid": obj.content_uid,
            "user": obj.user_id,
            "content_type": obj.content_type.model if obj.content_type_id else None,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)


class NetworkInAppNotificationSerializer(InAppNotificationSerializer):
    """docstring for NetworkInAppNotificationSerializer"""

    def get_state(self, obj):
        return InAppNotifications.States.to_slug(obj.state)