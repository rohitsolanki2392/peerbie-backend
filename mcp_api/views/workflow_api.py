# All workflow related APIs that required for MCP Server
from rest_framework.response import Response
from api.views import BaseView

from manageable_apps.models import TableItem, CustomApp
from networks.models import Member
from django.utils.translation import gettext as _
from rest_framework import status
from api.exceptions import (
    ErrorAppIsInUse,
    ErrorCredentials,
    ErrorPermissions,
)
from notifications.models import InAppNotificationType
from users.models import User
from issues.views.todos import ToDoForUserListView
from mcp_api.utils import schedule_meeting_fn

class UpdateWorkflowStatusView(BaseView):
    """
    Update the status of a workflow.

    url: alpha/mcp_api/update-workflow-status/

    """
    allowed_methods = ["POST"]

    def app_allowed_new_item(self, app):
        """If APP is published then block edit"""
        if app.status == CustomApp.Status.DRAFT.value:
            raise ErrorAppIsInUse(_("App is in DRAFT status. Not allowed to add new entries"))

    def post(self, request):
        data = request.data

        if not self.data.get('state'):
            return Response({"status": "error", "message": "State is required"}, status=status.HTTP_400_BAD_REQUEST)

        table_item = TableItem.objects.filter(uid=data.get("table_item_uid")).first()
        if not table_item:
            return Response({"status": "error", "message": "Table item not found"}, status=status.HTTP_404_NOT_FOUND)

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = table_item.app.network
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        self.app_allowed_new_item(table_item.app)

        schedule_meeting = self.data.get('schedule_meeting', False)


        next_action = None
        generate_comment = False
        trigger_action = False
        selected_state_action_list = None

        selected_state = None
        for state in table_item.action.get("states", []):
            if state["uid"] == self.data["state_uid"]:
                selected_state = state
                break

        selected_state_action_list = selected_state.get("action", [])

        generate_comment = True

        if selected_state_action_list:
            trigger_action = True

        next_action = {}
        actions = table_item.app.actions
        for app_action, table_item_action in zip(actions, table_item.actions):
            if table_item_action["opid"].split("~:~1")[0].replace("|", " ") == selected_state["state"]:
                if app_action.get('assignedUser') and not table_item_action.get('assignedUser'):
                    table_item_action['assignedUser'] = app_action['assignedUser']
                next_action = table_item_action
                break

        if next_action:
            table_item.action = next_action

        ai_comment = self.data.get('comment', None)
        if schedule_meeting:
            assigned_user = next_action.get('assignedUser')
            self.data['attendees'] = [data.get('email', None)]
            if assigned_user:
                assigned_user_obj = User.objects.filter(id=assigned_user['userId']).first()
                self.data['attendees'].append(assigned_user_obj.email)
            self.data['meeting_title'] = next_action.get('name', None)
            scheduled, event, message = schedule_meeting_fn(self.data, network)
            if not scheduled:
               return Response({"status": "error", "message": "Meeting not scheduled"}, status=status.HTTP_400_BAD_REQUEST)
            ai_comment += f"\n{message}\nEvent created: {event.get('htmlLink', event.get('webLink', 'N/A'))}"

        table_item.state = selected_state
        user = table_item.get_assigned_user(next_action)
        if user:
            table_item.user = user

        table_item.save()
        if generate_comment:
            table_item.save_ai_comment(self.user, ai_comment)
        table_item.refresh_from_db()
        if trigger_action:
            if "delete" in selected_state_action_list:
                selected_state_action_list = ["delete"]

            user = None
            username = None
            if table_item.action and "assignedUser" in table_item.action and table_item.action["assignedUser"]:
                username = table_item.action["assignedUser"]["username"]
                user = User.objects.filter(profile__uid=table_item.action["assignedUser"]["username"]).first()

            for action in selected_state_action_list:
                if action == "notification" and user:
                    inappnotification_type = InAppNotificationType.objects.filter(slug="new-table-item").first()
                    if inappnotification_type:
                        table_item.create_inappnotifications(user, inappnotification_type)
                if action == "create-task":
                    todo_create_view = ToDoForUserListView()
                    todo_create_view.user = self.user
                    todo_create_view.data = {
                        "title": f"{_('Item moved to')} {table_item.state['state']}, {_('action required')}: {table_item.action['name']}",  # noqa: B
                        "description": None,
                        "category": "todo",
                        "collection_post": "true",
                        "priority": "p2",
                        "type": "todo",
                        "assigned_user": username,
                        "state": "active",
                        "shareable": "true",
                        "network": str(network.uid),
                        "content_uid": str(table_item.uid),
                        "content_type": "tableitem",
                    }
                    todo_create_view.post(request, username)
                if action == "delete":
                    table_item.delete()
                if action == "archive":
                    table_item.archive = True
                    table_item.save()
        table_item.refresh_from_db()
        table_item.delete_from_cache()
        return Response({"status": "success", "next_action": next_action}, status=status.HTTP_200_OK)