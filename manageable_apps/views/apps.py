import logging

from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework.response import Response
from rest_framework import status
from django.utils.translation import ugettext as _

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView
from generic.serializers import CommentSerializer
from issues.serializers import ToDoSerializer, IssueSerializer, CustomerSerializer

# from utils.helpers import get_privacy_filtered_results

from manageable_apps.models import Management, CustomApp
from manageable_apps.forms import AppForm
from manageable_apps.serializers import ManagementSerializer, AppSerializer
from networks.models import Network, Member

loger = logging.getLogger("commands")


class AppsListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    serializer_class = ManagementSerializer

    def get(self, request, network_uid, management_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        management = Management.objects.filter(
            uid=management_uid, network=network, visible_users__id=self.user.id
        ).first()
        if not management:
            raise ErrorBadRequest()

        queryset = CustomApp.objects.filter(
            network=network,
            management=management,
            management__visible_users__id=self.user.id,
        )
        return self.paginate(queryset)

    def post(self, request, network_uid, management_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        form = AppForm(self.data, initial={"management_id": management_uid})
        print(self.data)
        if form.is_valid():
            app = form.save(commit=False)
            app.user = self.user
            print(app.columns)
            app.network = network
            app.management_id = management_uid
            app.save()
            serializer = AppSerializer(app)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


class AppDetailView(BaseView):
    serializer_class = AppSerializer

    def get(self, request, network_uid, app_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        app = CustomApp.objects.filter(
            uid=app_uid, network=network, management__visible_users__id=self.user.id
        ).first()
        if not app:
            raise ErrorBadRequest()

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
            uid=app_uid, network=network, management__visible_users__id=self.user.id
        ).first()
        if not app:
            raise ErrorBadRequest()
        form = AppForm(self.data, instance=app)
        if form.is_valid():
            app = form.save()
            app.save()
            serializer = ManagementSerializer(app)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest()

    def delete(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        app = CustomApp.objects.filter(
            uid=app_uid, network=network, management__visible_users__id=self.user.id
        ).first()
        if not app:
            raise ErrorBadRequest()
        app.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
