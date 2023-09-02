from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from users.serializers import UserSerializer
from users.models import Profile
from uploads.models import Upload
from utils.helpers import validate_uuid4


class ManagementSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "custom_privacy": obj.formatted_custom_privacy,
            "content_privacy": obj.content_privacy,
            "created": obj.created,
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data


class AppSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "columns": obj.columns,
            "actions": self.get_actions(obj),
            "created": obj.created,
            "colour": obj.colour,
            'custom_privacy': obj.formatted_custom_privacy,
            'content_privacy': obj.content_privacy,
            "icon": obj.icon,
            "assignee": self.get_assignee(obj),
            "states": self.get_states(obj),
            "form_title": obj.form_title,
            'status': obj.status_label,

        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data

    @cached
    def get_assignee(self, obj):
        if obj.assignee:
            return UserSerializer(obj.assignee, network=self.network, user=obj.user).data
        return {}

    @cached
    def get_states(self, obj):
        if obj.states:
            for state in obj.states:
                if "assigned_user" in state and isinstance(state['assigned_user'], str):
                    assigned_user = state["assigned_user"]
                    if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
                        user = Profile.objects.get(uid=assigned_user).user
                        state["assigned_user"] = UserSerializer(user, network=self.network, user=obj.user).data
        return obj.states

    @cached
    def get_actions(self, obj):
        if obj.actions:
            for state in obj.actions:
                if "assigned_user" in state and isinstance(state['assigned_user'], str):
                    assigned_user = state["assigned_user"]
                    if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
                        user = Profile.objects.get(uid=assigned_user).user
                        state["assigned_user"] = UserSerializer(user, network=self.network, user=obj.user).data
        return obj.actions


class TableItemSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "created": obj.created,
            "data": self.get_data(obj),
            "state": obj.state,
            "action": obj.action,
            "new_action": True,
            "comment_count": obj.comments.count(),
            "attachments": obj.attachments,
            "actions": self.get_actions(obj),
            "assigned_user": self.get_assigned_user(obj)
        }
        return data

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data

    @cached
    def get_actions(self, obj):
        return obj.actions if obj.actions else obj.app.actions

    @cached
    def get_data(self, obj):
        data = []
        for item in obj.app.columns:
            if "name" in item and isinstance(obj.data, dict):
                item["value"] = obj.data.get(item["name"])
                data.append(item)
                if item["name"] == "attachment" and item["type"] == "attachment" and item["name"]:
                    upload = Upload.objects.filter(uid=obj.data.get(item["name"])).first()
                    if upload:
                        item["value"] =  upload.serialized_data

        return data

    @cached
    def get_assigned_user(self, obj):
        assigned_user = obj.data.get("assigned_user")
        if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
            user = Profile.objects.get(uid=assigned_user).user
            return UserSerializer(user, network=self.network, user=obj.user).data
        return {}


class TemplateSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        return obj.data

    def _simplified(self, obj):
        return self._summarized(obj)