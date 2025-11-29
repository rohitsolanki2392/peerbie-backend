import uuid
from manageable_apps.models import CFReport
from manageable_apps.utils import WorkFlow
from uploads.serializers import UploadSerializer
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer
from users.serializers import UserSerializer
from users.models import Profile
from uploads.models import Upload
from utils.helpers import validate_uuid4
from networks.models import Member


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
        workflow_data = {
            "workflow": obj.workflow,
            "states": self.get_states(obj),
            "actions": self.get_actions(obj),
        }
        states, actions = [], []
        if obj.workflow:
            states, actions = WorkFlow(workflow_data).get_sorted_actions_and_states()

        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "columns": obj.columns,
            "actions": actions,
            "created": obj.created,
            "colour": obj.colour,
            "custom_privacy": obj.formatted_custom_privacy,
            "content_privacy": obj.content_privacy,
            "icon": self.get_icon(obj),
            "assignee": self.get_assignee(obj),
            "states": obj.states,
            "form_title": obj.form_title,
            "status": obj.status_label,
            "workflow": obj.workflow,
            "attachment_details": obj.attachment_details,
            "industry": self.get_industry(obj),
            "version": obj.version,
            "template_id": obj.get_template_id,
            "is_pinned": obj.is_pinned if hasattr(obj, "is_pinned") else False,
        }
        return data

    def get_industry(self, obj):
        if obj.industry_id:
            return {
                "uid": obj.industry.uid,
                "name": obj.industry.name,
            }
        return None

    def get_icon(self, obj):
        return UploadSerializer(obj.icon).data if obj.icon_id else None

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

    def get_states(self, obj):
        return obj.states

    def get_actions(self, obj):
        if obj.actions:
            for action in obj.actions:
                if "assignedUser" in action and action["assignedUser"]:
                    assigned_user = action["assignedUser"]["username"]
                    if (
                        assigned_user
                        and validate_uuid4(assigned_user)
                        and Profile.objects.filter(uid=assigned_user).exists()
                    ):
                        user = Profile.objects.select_related("user").get(uid=assigned_user).user
                        action["assignedUser"] = UserSerializer(user, network=self.network, user=obj.user).data
        return obj.actions


class AppSharedFormSerializer(BaseModelSerializer):
    @cached(timeout=1800, version=2)
    def _summarized(self, obj):

        data = {
            "columns": obj.columns,
            "colour": obj.colour,
            "icon": self.get_icon(obj),
            "form_title": obj.form_title,
            "status": obj.status_label,
        }
        return data

    @cached(timeout=1800, version=2)
    def _simplified(self, obj):
        return self._summarized(obj)

    def get_icon(self, obj):
        return UploadSerializer(obj.icon).data if obj.icon_id else None


class TableItemSerializer(BaseModelSerializer):
    @cached(timeout=600)
    def _summarized(self, obj):
        action, actions = self.get_actions(obj)
        workflow_data = {
            "workflow": obj.app.workflow,
            "states": obj.app.get_states(),
            "actions": actions,
        }
        _, actions = WorkFlow(workflow_data).get_sorted_actions_and_states()

        states = [{"colour": "#ffffff", "textColour": "#333333", "state": "New"}]
        data = {
            "uid": obj.uid,
            "user": self.get_user(obj),
            "network": obj.network_id,
            "share_url": obj.share_url,
            "title": obj.title,
            "description": obj.description,
            "created": obj.created,
            "data": self.get_data(obj),
            "state": states[0] if not obj.state else obj.state,
            "action": action,
            "new_action": True,
            "comment_count": obj.comments.count(),
            "attachments": obj.attachments,
            "actions": actions,
            "assigned_user": self.get_assigned_user(obj, action),
            "is_archived": obj.archive

        }
        return data

    def get_actions(self, obj):
        """
        If there is any update happend in the workflow instead of updating the table item obj
        we are just find the next action and updated actions. Since if there are 1000's of records
        it might be a good idea to update all the table items. Bit odd but there is no other way
        """
        app_actions = obj.app.actions if obj.app.actions else []
        table_item_actions = obj.actions or obj.app.actions
        updated_actions = None
        new_action = app_actions[0] if not obj.action else obj.action
        existing_actions = [
            action for action in table_item_actions if action["name"] in [_an["name"] for _an in app_actions]
        ]
        if existing_actions and len(app_actions) != len(table_item_actions):
            for action in existing_actions:
                for i, _action in enumerate(app_actions):
                    if action["name"] == _action["name"]:
                        app_actions[i] = action
            updated_actions = app_actions
            if obj.state["state"] != "New" and obj.action and updated_actions:
                try:
                    old_action_index = [
                        i for i, _an in enumerate(updated_actions) if _an["name"] == obj.action["name"]
                    ][0]
                    new_action = updated_actions[old_action_index + 1]
                except IndexError:
                    pass

        return new_action, updated_actions if updated_actions else table_item_actions

    @cached(timeout=600)
    def _simplified(self, obj):
        return self._summarized(obj)

    @cached
    def get_user(self, obj):
        return UserSerializer(obj.user, network=self.network, user=obj.user).data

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
                        item["value"] = upload.serialized_data

        return data

    @cached
    def get_action_assigned_user(self, user):
        return UserSerializer(user, network=self.network, user=user).data

    def get_assigned_user(self, obj, action):
        assigned_user = obj.user
        if assigned_user:
            return UserSerializer(assigned_user, network=self.network, user=assigned_user).data
        else:
            assigned_user = (
                action["assignedUser"]["username"]
                if action and "assignedUser" in action and action["assignedUser"]
                else None
            )
            if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
                user = Profile.objects.select_related("user").get(uid=assigned_user).user
                return self.get_action_assigned_user(user)
        return {}


class TableItemSimplifiedSerializer(BaseModelSerializer):
    @cached(timeout=600, version=2)
    def _summarized(self, obj):

        data = {
            "uid": obj.uid,
            "title": obj.title,
            "description": obj.description,
            "created": obj.created,
            "data": self.get_data(obj),
            "new_action": True,
            "attachments": obj.attachments,
            "is_archived": obj.archive
        }
        return data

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
                        item["value"] = upload.serialized_data

        return data

    @cached(timeout=600, version=2)
    def _simplified(self, obj):
        return self._summarized(obj)


class TemplateSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "title": obj.title,
            "description": obj.description,
            "workflow": obj.workflow,
            "actions": obj.actions,
            "columns": obj.columns,
            "states": obj.states,
            "colour": obj.colour,
            "icon": self.get_icon(obj),
            "form_title": obj.form_title,
            "industry": self.get_industry(obj),
            "department": self.get_department(obj),
            "workflow_view_img": self.get_workflow_view_img(obj),
            "list_view_img": self.get_list_view_img(obj),
            "board_view_img": self.get_board_view_img(obj),
            "public": obj.public,
            "created": obj.created,
            "version": obj.version,
        }
        return data

    def get_icon(self, obj):
        return UploadSerializer(obj.icon).data if obj.icon_id else None

    def get_industry(self, obj):
        if obj.industry_id:
            return {
                "uid": obj.industry.uid,
                "name": obj.industry.name,
            }
        return None

    def get_department(self, obj):
        if obj.department_id:
            return {
                "uid": obj.department.uid,
                "name": obj.department.name,
            }
        return None

    def _simplified(self, obj):
        return self._summarized(obj)

    def get_workflow_view_img(self, obj):
        return UploadSerializer(obj.workflow_view_img).data if obj.workflow_view_img_id else None

    def get_list_view_img(self, obj):
        return UploadSerializer(obj.list_view_img).data if obj.list_view_img_id else None

    def get_board_view_img(self, obj):
        return UploadSerializer(obj.board_view_img).data if obj.board_view_img_id else None


class AppTemplateDepartmentSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "name": obj.name,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class AppTemplateIndustrySerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "name": obj.name,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class CFReportSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "title": obj.title,
            "parameter": obj.parameter,
            "operator": dict(CFReport.OperatorType.as_user_friendly())[obj.operator].lower(),
            "chart_type": dict(CFReport.ChartType.as_user_friendly())[obj.chart_type].lower(),
            "app_id": obj.app_id,
            "default_report": obj.default_report,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)


class AiSourceSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = {
            "uid": obj.uid,
            "state_uid": obj.state_uid,
            "title": obj.title,
            "description": obj.description,
            "app_id": obj.app_id,
            "mapped_field": obj.mapped_field,
            "created": obj.created,
            "modified": obj.modified,
        }
        return data

    def _simplified(self, obj):
        return self._summarized(obj)
