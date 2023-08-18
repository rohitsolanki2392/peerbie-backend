import logging

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.response import Response
from rest_framework import status
from django.utils.translation import ugettext as _

import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView
from generic.serializers import CommentSerializer
from issues.serializers import ToDoSerializer, IssueSerializer, CustomerSerializer

# from utils.helpers import get_privacy_filtered_results

from manageable_apps.models import Management, CustomApp, AppTemplate
from manageable_apps.forms import AppForm
from manageable_apps.serializers import ManagementSerializer, AppSerializer
from networks.models import Network, Member

loger = logging.getLogger("commands")


class AppsListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    fields = [
        {
            "name": "custom_privacy",
            "required": False,
            "description": "Custom Privacy",
            "schema": coreschema.Array()
        },
        {
            "name": "content_privacy",
            "required": False,
            "description": "Content Privacy",
            "schema": coreschema.Object()
        },
        {
            "name": "title",
            "required": True,
            "description": "Title",
            "schema": coreschema.String()
        },
        {
            "name": "description",
            "required": True,
            "description": "Description",
            "schema": coreschema.String()
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String()
        },
        {
            "name": "columns",
            "required": True,
            "description": "Table Definitions",
            "schema": coreschema.Object()
        },
        {
            "name": "actions",
            "required": True,
            "description": "App Actions",
            "schema": coreschema.Object()
        },

    ]

    schema = ManualSchema(fields=[coreapi.Field(
        field['name'],
        required=field['required'],
        description=field['description'],
        location="path",
        schema=field['schema']) for field in fields])

    serializer_class = AppSerializer

    http_method_names = ['get', 'post']

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        queryset = CustomApp.objects.filter(network=network).filter(
            Q(visible_users__id=self.user.id, status=CustomApp.Status.PUBLISHED.value) |
            Q(user=self.user, status=CustomApp.Status.DRAFT.value)
        )
        return self.paginate(queryset)

    def post(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        self.data['status'] = 1

        form = AppForm(self.data, initial={"network_id": network_uid})
        if form.is_valid():
            app = form.save(commit=False)
            app.user = self.user
            print(app.columns)
            app.network = network
            app.save()
            if not network.plan_quotas:
                network.plan_quotas = {}
            network.plan_quotas['number_of_custom_flows'] = CustomApp.objects.filter(network=network).count()
            network.save()
            serializer = AppSerializer(app)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class AppDetailView(AppsListView):
    http_method_names = ['get', 'put', 'delete']

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network,
            visible_users__id=self.user.id,
        ).first()
        if not app:
            raise ErrorPermissions()

        serializer = AppSerializer(app)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network,
            visible_users__id=self.user.id,
        ).first()
        if not app:
            raise ErrorPermissions()
        if app.user != self.user:
            raise ErrorPermissions()
        self.data['status'] = 1
        form = AppForm(self.data, instance=app)
        if form.is_valid():
            app = form.save()
            app.save()
            app.delete_from_cache()
            serializer = AppSerializer(app)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest(form.errors)

    def delete(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(
            uid=app_uid, network=network
        ).first()
        if not app:
            raise ErrorPermissions()
        if app.user != self.user:
            raise ErrorPermissions()
        app.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AppTemplateView(BaseView):

    http_method_names = ['put']

    def put(self, request, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        app = get_object_or_404(CustomApp, pk=app_uid)

        network = app.network
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        template_data = app.get_template_data
        if app.parent:
            template_data["parent"] = app.parent.get_template_data
        template = AppTemplate(user=self.user, data=template_data)
        template.save()
        return Response(template_data, status=status.HTTP_201_CREATED)


class AppStatusView(BaseView):

    http_method_names = ['put']

    def put(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network,
            visible_users__id=self.user.id,
        ).first()
        if not app:
            raise ErrorPermissions()
        if app.user != self.user:
            raise ErrorPermissions()
        app_status = self.data.get('status')
        if app_status not in CustomApp.Status.as_slugs():
            raise ErrorBadRequest("invalid status")
        app.status = CustomApp.Status.from_slug(app_status)
        app.save()
        app.delete_from_cache()
        serializer = AppSerializer(app)
        return Response(serializer.data, status=status.HTTP_200_OK)


class AppStatesView(BaseView):

    http_method_names = ['get']

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network,
            visible_users__id=self.user.id,
        ).first()
        if not app:
            raise ErrorPermissions()

        return Response(app.states, status=status.HTTP_200_OK)


class AppActionsView(BaseView):

    http_method_names = ['get']

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network,
            visible_users__id=self.user.id,
        ).first()
        if not app:
            raise ErrorPermissions()

        return Response(app.actions, status=status.HTTP_200_OK)