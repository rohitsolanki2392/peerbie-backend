import logging

import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.http import Http404
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.response import Response
from rest_framework import status
from django.utils.translation import ugettext as _

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView

from manageable_apps.models import CustomApp, TableItem
from manageable_apps.forms import TableItemForm
from manageable_apps.serializers import TableItemSerializer
from networks.models import Network, Member
from notifications.models import InAppNotificationType
from utils.helpers import validate_uuid4

loger = logging.getLogger("commands")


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
            "schema": coreschema.Object()
        },
        {
            "name": "action",
            "required": True,
            "description": "Action",
            "schema": coreschema.Object()
        },

    ]
    schema = ManualSchema(fields=[coreapi.Field(
        field['name'],
        required=field['required'],
        description=field['description'],
        location="path",
        schema=field['schema']) for field in fields])

    serializer_class = TableItemSerializer

    http_method_names = ['get', 'post']

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network, visible_users__id=self.user.id
        ).first()
        if not app:
            raise ErrorPermissions()
        query = self.data.get("query", None)
        action = self.data.get("action", None)
        state = self.data.get("state", None)
        assigned = self.data.get("assigned", None)
        queryset = TableItem.objects.filter(app=app, network=network).order_by(
            "-created"
        )
        if query:
            queryset = queryset.filter(Q(data__icontains=query) | Q(action__icontains=query) | Q(state__icontains=query))
        if action and validate_uuid4(action):
            queryset = queryset.filter(action__uid=action)
        if state and validate_uuid4(state):
            queryset = queryset.filter(state__uid=state)
        if assigned:
            if assigned == "false":
                queryset = queryset.filter(action__assigned_user__isnull=True)
            elif validate_uuid4(assigned):
                queryset = queryset.filter(action__assigned_user=assigned)

        return self.paginate(queryset)

    def post(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network, visible_users__id=self.user.id
        ).first()
        if not app:
            raise ErrorPermissions()
        form = TableItemForm(self.data)
        if form.is_valid():
            table_item = form.save(commit=False)
            table_item.user = self.user
            table_item.app = app
            table_item.network = app.network
            table_item.save()
            serializer = TableItemSerializer(table_item)
            if table_item.action and 'user' in table_item.action:
                user = User.objects.filter(profile__uid=table_item.action['user']).first()
                inappnotification_type = InAppNotificationType.objects.get(slug='new-table-item').first()
                if inappnotification_type:
                    table_item.create_inappnotifications(user, inappnotification_type)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class TableItemDetailView(TableItemsListView):
    serializer_class = TableItemSerializer

    http_method_names = ['get', 'put', 'delete']

    def get(self, request, network_uid, item_uid):

        network = get_object_or_404(Network, pk=network_uid)
        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__id=self.user.id,
        ).first()
        if not table_item:
            raise ErrorPermissions()

        serializer = TableItemSerializer(table_item)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, item_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__id=self.user.id,
        ).first()
        if not table_item:
            raise ErrorPermissions()
        if not self.data.get("data"):
            self.data["data"] = table_item.data
        form = TableItemForm(self.data, instance=table_item)
        if form.is_valid():
            table_item = form.save()
            table_item.save()
        else:
            raise ErrorBadRequest(form.errors)
        table_item.delete_from_cache()
        table_item = TableItem.objects.get(uid=item_uid)
        serializer = TableItemSerializer(table_item)
        if table_item.action and 'user' in table_item.action:
            user = User.objects.filter(profile__uid=table_item.action['user']).first()
            inappnotification_type = InAppNotificationType.objects.get(slug='new-table-item').first()
            if inappnotification_type:
                table_item.create_inappnotifications(user, inappnotification_type)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, item_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        table_item = TableItem.objects.filter(
            uid=item_uid,
            network=network,
            app__visible_users__id=self.user.id,
        ).first()
        if not table_item:
            raise ErrorPermissions()
        table_item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)