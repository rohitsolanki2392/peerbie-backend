from datetime import datetime
import json
import logging

import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.http import Http404
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.db.models import F, Value, CharField, Q, DateTimeField, ExpressionWrapper, Count
from django.db.models.functions import Concat, Cast
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle
from django.utils.translation import ugettext as _
from django.conf import settings
from oauthlib.oauth2.rfc6749.tokens import get_token_from_header

from api.exceptions import (
    ErrorAppIsInUse,
    ErrorCredentials,
    ErrorNotFound,
    ErrorPermissions,
    ErrorBadRequest,
)
from api.views import BaseView

from issues.views.todos import ToDoForUserListView
from manageable_apps.models import CustomApp, TableItem
from manageable_apps.forms import TableItemForm
from manageable_apps.serializers import (
    TableItemSerializer,
    TableItemSimplifiedSerializer,
)
from manageable_apps.utils import action_schema_validator
from networks.models import Network, Member
from notifications.models import InAppNotificationType
from users.serializers import UserSerializer
from utils.helpers import validate_uuid4
from utils.views.branchio import generate_branch_io_share_url
from manageable_apps.tasks import call_ai_agent_api


loger = logging.getLogger("commands")


def is_a_date_field(columns, colum_name):

    for column in columns:
        if column["name"] == colum_name and column["type"] == "date":
            return True
    return False


class DateExtractor(ExpressionWrapper):
    def __init__(self, field_name, output_field=None):
        super().__init__(expression=F(f"data__{field_name}"), output_field=output_field)
        self.field_name = field_name

    def select_format(self, compiler, sql, params):
        # Implement logic to generate the SQL fragment for date selection
        sql = """TO_DATE(SUBSTRING(("manageable_apps_tableitem"."data" -> %s)::text FROM 2 FOR 12), 'YYYY-MM-DD')"""
        return super().select_format(compiler, sql, params)


class TableItemsListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    fields = [
        {
            "name": "data",
            "required": True,
            "description": "data",
            "schema": coreschema.Object(),
        },
        {
            "name": "action",
            "required": True,
            "description": "Action",
            "schema": coreschema.Object(),
        },
    ]
    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = TableItemSerializer

    http_method_names = ["get", "post"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(uid=app_uid, network=network, visible_users__contains=[self.user.id]).first()
        if not app:
            raise ErrorPermissions()
        query = self.data.get("query", None)
        action = self.data.get("action", None)
        state = self.data.get("state", None)
        assigned = self.data.get("assigned", None)
        sort_by = self.data.get("sort_by", None)
        archive = True if self.data.get("archive") == "true" else False
        product = self.data.get("product", None)

        select_key = self.data.get("select_key", None)
        select_value = self.data.get("select_value", None)

        queryset = TableItem.objects.filter(app=app, network=network).filter(archive=archive).order_by("-created")
        if query:
            queryset = queryset.filter(
                Q(data__icontains=query) | Q(action__icontains=query) | Q(state__icontains=query)
            )
        if action and validate_uuid4(action):
            queryset = queryset.filter(action__uid=action)
        if state and validate_uuid4(state):
            queryset = queryset.filter(state__uid=state)
        if assigned:
            if assigned == "false":
                queryset = queryset.filter(action__assignedUser__isnull=True)
            elif validate_uuid4(assigned):
                queryset = queryset.filter(
                    Q(action__assignedUser__username=assigned) | Q(user__isnull=False, user__profile__uid=assigned)
                )
        if product:
            queryset = queryset.filter(data__product__iexact=product)

        if select_key and select_key in [column["name"] for column in app.columns]:
            if select_value:
                select_value = [value for value in select_value.split("|") if value]
                queryset = queryset.filter(**{f"data__{select_key}__in": select_value})

        if sort_by:
            if "state" in sort_by:
                sort_by = sort_by.replace("state", "state__state")
            elif "assignee" in sort_by:
                sort_by = sort_by.replace("assignee", "full_name")
                queryset = queryset.annotate(
                    full_name=Concat(
                        "user__first_name",
                        Value(" "),
                        "user__last_name",
                        output_field=CharField(),
                    )
                )
            elif "action" in sort_by:
                sort_by = sort_by.replace("action", "action__name")
            else:
                field_name = sort_by
                if field_name.startswith("-"):
                    field_name = field_name[1:]

                if is_a_date_field(app.columns, field_name):
                    queryset = queryset.annotate(date_as_datetime=DateExtractor(field_name, DateTimeField()))
                    if sort_by.startswith("-"):
                        sort_by = "-date_as_datetime"
                    else:
                        sort_by = "date_as_datetime"
                else:
                    if sort_by.startswith("-"):
                        sort_by = f"-data__{field_name}"
                    else:
                        sort_by = f"data__{field_name}"

            queryset = queryset.order_by(sort_by)

        return self.paginate(queryset)

    def app_allowed_new_item(self, app):
        """If APP is published then block edit"""
        if app.status == CustomApp.Status.DRAFT.value:
            raise ErrorAppIsInUse(_("App is in DRAFT status. Not allowed to add new entries"))

    def post(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(uid=app_uid, network=network, visible_users__contains=[self.user.id]).first()

        if not app:
            raise ErrorNotFound()

        self.app_allowed_new_item(app)

        self.data = json.loads(request.body.decode("utf-8"))
        try:
            action_schema_validator(self.data["actions"])
        except Exception as e:
            print(f"Validation error: {e.message}")
            raise ErrorBadRequest("Invalid actions")

        form = TableItemForm(self.data)
        if form.is_valid():
            table_item = form.save(commit=False)
            table_item.app = app
            table_item.network = app.network
            table_item.save()
            table_item.action = table_item.get_actions[0]
            table_item.state = table_item.app.states[0]
            assigned_user = table_item.get_assigned_user(table_item.get_actions[0])
            if assigned_user:
                table_item.user = table_item.get_assigned_user(table_item.get_actions[0])

            if not table_item.share_url:
                table_item.share_url = generate_branch_io_share_url(table_item)

            table_item.save()
            serializer = TableItemSerializer(table_item)
            if table_item.action and "assignedUser" in table_item.action and table_item.action["assignedUser"]:
                user = User.objects.filter(profile__uid=table_item.action["assignedUser"]["username"]).first()
                profile = user.profile
                if profile.is_ai_agent:
                    call_ai_agent_api.delay(str(table_item.uid), get_token_from_header(request))
                else:
                    inappnotification_type = InAppNotificationType.objects.filter(slug="new-table-item").first()
                    if inappnotification_type:
                        table_item.create_inappnotifications(user, inappnotification_type)
            table_item.refresh_from_db()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class TableItemDetailView(TableItemsListView):
    serializer_class = TableItemSerializer

    http_method_names = ["get", "put", "delete"]

    def app_allowed_new_item(self, app):
        """If APP is published then block edit"""
        if app.status == CustomApp.Status.DRAFT.value:
            raise ErrorAppIsInUse(_("App is in DRAFT status. Not allowed to update any entry"))

    def get(self, request, network_uid, app_uid, item_uid):

        network = get_object_or_404(Network, pk=network_uid)
        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__contains=[self.user.id],
        ).first()
        if not table_item:
            raise ErrorPermissions()

        serializer = TableItemSerializer(table_item)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, app_uid, item_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__contains=[self.user.id],
        ).first()

        if not table_item:
            raise ErrorNotFound()

        self.app_allowed_new_item(table_item.app)

        self.data = json.loads(request.body.decode("utf-8"))

        if not self.data.get("data"):
            self.data["data"] = table_item.data

        if not self.data.get("actions"):
            self.data["actions"] = table_item.actions
        current_action = None
        if "action" in self.data:
            current_action = self.data.pop("action")
            for i, action in enumerate(self.data["actions"]):
                if action["uid"] == current_action["uid"]:
                    self.data["actions"][i] = current_action
                    break

        try:
            if self.data["actions"]:
                action_schema_validator(self.data["actions"])
        except Exception as e:
            print(f"Validation error: {e}")
            raise ErrorBadRequest("Invalid actions")

        archived = self.data.get("archived", False)

        next_action = None
        next_state = None
        generate_comment = False
        trigger_action = False
        selected_state_action_list = None
        if "state" in self.data:
            selected_state_action_list = self.data["state"].get("action", [])
            generate_comment = True
            if selected_state_action_list:
                trigger_action = True
            for action in self.data["actions"]:
                if action["opid"].split("~:~1")[0].replace("|", " ") == self.data["state"]["state"]:
                    next_action = action
                    break
        else:
            next_state = table_item.state
            for action in self.data["actions"]:
                # just update table action just incase if there is any change in properties in actions list obj
                if table_item.action and table_item.action["uid"] == action["uid"]:
                    if table_item.action != action:
                        next_action = action
                        break
        assigned_user = self.data.get("assigned_user")
        if next_action and assigned_user:
            next_action["assignedUser"] = assigned_user

        form = TableItemForm(self.data, instance=table_item)
        if form.is_valid():
            table_item = form.save()
            if next_action:
                table_item.action = next_action
                user = table_item.get_assigned_user(next_action, assigned_user)
                if user:
                    table_item.user = user
                else:
                    print("Assigned User not found in the request")
            if next_state:
                table_item.state = next_state

            if not table_item.share_url:
                table_item.share_url = generate_branch_io_share_url(table_item)

            if archived in ["True", "true", True, 1, "1"]:        
                table_item.archive = True
            else:
                table_item.archive = False

            table_item.save()
            if generate_comment:
                table_item.auto_generate_comment(self.user)
        else:
            raise ErrorBadRequest(form.errors)

        table_item.delete_from_cache()
        table_item = TableItem.objects.get(uid=item_uid)
        serializer = TableItemSerializer(table_item)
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

        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, app_uid, item_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__contains=[self.user.id],
        ).first()
        if not table_item:
            raise ErrorNotFound()

        table_item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TableItemNextActionView(BaseView):
    http_method_names = ["post"]

    def post(self, request, network_uid, app_uid, item_uid):
        network = get_object_or_404(Network, pk=network_uid)
        table_item = (
            TableItem.objects.filter(
                uid=item_uid,
                network=network,
                app__visible_users__contains=[self.user.id],
            )
            .only("actions")
            .first()
        )
        if not table_item:
            raise ErrorNotFound()
        actions = table_item.app.actions
        next_action = {}
        if "state" in self.data:
            if table_item.actions:
                for app_action, table_item_action in zip(actions, table_item.actions):
                    if table_item_action["opid"].split("~:~1")[0].replace("|", " ") == self.data["state"]["state"]:
                        if app_action.get('assignedUser') and not table_item_action.get('assignedUser'):
                            table_item_action['assignedUser'] = app_action['assignedUser']
                        next_action = table_item_action
                        break
        else:
            raise ErrorBadRequest("'state' is required")
        return Response({"next_action": next_action}, status=status.HTTP_200_OK)


class TableItemsCreateView(BaseView):
    """
    View for creating table entries through shared forms

    url: alpha/managements/

    """

    permission_classes = (AllowAny,)
    throttle_classes = [AnonRateThrottle]

    fields = [
        {
            "name": "data",
            "required": True,
            "description": "data",
            "schema": coreschema.Object(),
        },
        {
            "name": "action",
            "required": True,
            "description": "Action",
            "schema": coreschema.Object(),
        },
    ]
    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = TableItemSerializer

    http_method_names = ["post"]

    def get_rate(self):
        return "20/day"

    def app_allowed_new_item(self, app):
        """If APP is published then block edit"""
        if app.status == CustomApp.Status.DRAFT.value:
            raise ErrorAppIsInUse(_("App is in DRAFT status. Not allowed to add new entries"))

    def post(self, request, app_uid):

        origin_url = request.META.get("HTTP_REFERER", "")

        # if not any(url for url in ['dev.peerbie.com', 'my.peerbie.com'] if url in origin_url):
        #     raise ErrorPermissions()

        app = CustomApp.objects.filter(uid=app_uid).first()

        # network = get_object_or_404(Network, pk=app.management.network_id)

        if not app:
            raise ErrorNotFound()

        self.app_allowed_new_item(app)

        form = TableItemForm(self.data)
        if form.is_valid():
            table_item = form.save(commit=False)
            table_item.app = app
            table_item.network = app.network
            table_item.actions = table_item.get_actions
            table_item.action = table_item.get_actions[0]
            table_item.state = table_item.app.states[0]

            if not table_item.share_url:
                table_item.share_url = generate_branch_io_share_url(table_item)

            table_item.save()

            if table_item.action and "assignedUser" in table_item.action and table_item.action["assignedUser"]:
                user = User.objects.filter(profile__uid=table_item.action["assignedUser"]["username"]).first()
                profile = user.profile
                if profile.is_ai_agent:
                    call_ai_agent_api.delay(str(table_item.uid), None)
                else:
                    inappnotification_type = InAppNotificationType.objects.filter(slug="new-table-item").first()
                    if inappnotification_type:
                        table_item.create_inappnotifications(user, inappnotification_type)
            serializer = TableItemSimplifiedSerializer(table_item)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class TableItemsAssigneeListView(BaseView):
    """
    Lists all the assignees.

    url: alpha/managements/

    """

    serializer_class = UserSerializer

    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(uid=app_uid, network=network, visible_users__contains=[self.user.id]).first()
        if not app:
            raise ErrorPermissions()
        table_item_assignee = (
            TableItem.objects.filter(app=app, network=network).values("action__assignedUser__userId").distinct()
        )
        user_ids = [assignee["action__assignedUser__userId"] for assignee in table_item_assignee]
        user_ids.extend(
            [user["user_id"] for user in TableItem.objects.filter(app=app, network=network).values("user_id")]
        )
        assignee_list = User.objects.filter(id__in=list(set([uid for uid in user_ids if uid])))

        return self.paginate(assignee_list)


class TableItemsFilterListView(BaseView):
    """
    Lists all the filters.

    url: alpha/managements/

    """

    # serializer_class = UserSerializer

    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(uid=app_uid, network=network, visible_users__contains=[self.user.id]).first()
        if not app:
            raise ErrorPermissions()

        filters = {}
        if app.columns:
            for column in app.columns:
                if column["type"] in ["single_select", "multi_select"]:
                    for option in column["options"]:
                        if column["label"] in filters:
                            filters[column["label"]].append(option["name"])
                        else:
                            filters[column["label"]] = [option["name"]]
        return Response(filters)


class TableItemsAssigneeReportView(BaseView):
    """
    Lists per assignee item count.

    url: alpha/managements/

    """

    serializer_class = UserSerializer

    http_method_names = ["get"]

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(uid=app_uid, network=network, visible_users__contains=[self.user.id]).first()
        if not app:
            raise ErrorPermissions()
        with_assigne_task_count = (
            TableItem.objects.filter(app=app, network=network)
            .values("action__assignedUser__userId")
            .annotate(count=Count("action__assignedUser__userId"))
            .exclude(action__assignedUser=None).exclude(archive=True)
        )

        without_assigne_task_count = (
            TableItem.objects.filter(app=app, network=network)
            .values("user")
            .annotate(count=Count("user"))
            .filter(action__assignedUser=None).exclude(archive=True)
        )

        res_data = []
        user_ids = [u["action__assignedUser__userId"] for u in with_assigne_task_count]
        user_ids.extend([u["user"] for u in without_assigne_task_count])
        assignee_list = User.objects.filter(id__in=list(set([uid for uid in user_ids if uid])))

        user_data = {}

        for u in assignee_list:
            user_data[u.id] = UserSerializer(u, network=network).data

        count_dict = {}
        for assignee_data in with_assigne_task_count:
            count_dict[assignee_data["action__assignedUser__userId"]] = assignee_data["count"]

        for assignee_data in without_assigne_task_count:
            if assignee_data["user"] in count_dict:
                count_dict[assignee_data["user"]] = count_dict[assignee_data["user"]] + assignee_data["count"]
            else:
                count_dict[assignee_data["user"]] = assignee_data["count"]

        for k, v in count_dict.items():
            res_data.append(
                {
                    "count": v,
                    "assignee": user_data[k],
                }
            )
        return Response(res_data)
