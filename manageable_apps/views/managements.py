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

from manageable_apps.models import Management
from manageable_apps.forms import ManagementForm
from manageable_apps.serializers import ManagementSerializer
from networks.models import Network, Member

loger = logging.getLogger("commands")


class ManagementListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    serializer_class = ManagementSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Management.objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        return self.paginate(queryset)

    def post(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        form = ManagementForm(self.data)
        content_privacy = self.data.get("content_privacy", None)
        custom_privacy = self.data.get("custom_privacy", None)
        if form.is_valid():
            management = form.save()
            management.network = network
            management.user = self.user
            management.custom_privacy = custom_privacy
            management.content_privacy = content_privacy
            management.save()
        else:
            raise ErrorBadRequest(form.errors)
        serializer = ManagementSerializer(management)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ManagementDetailView(BaseView):
    serializer_class = ManagementSerializer

    def get(self, request, network_uid, management_uid):

        network = get_object_or_404(Network, pk=network_uid)
        management = Management.objects.filter(
            uid=management_uid, network=network, visible_users__contains=[self.user.id]
        ).first()
        if not management:
            raise ErrorBadRequest()

        serializer = ManagementSerializer(management)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, management_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        management = Management.objects.filter(
            uid=management_uid, network=network, visible_users__contains=[self.user.id]
        ).first()
        if not management:
            raise ErrorBadRequest()
        form = ManagementForm(self.data, instance=management)
        if form.is_valid():
            management = form.save()
            management.save()
        serializer = ManagementSerializer(management)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, management_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        management = Management.objects.filter(
            uid=management_uid, network=network, visible_users__contains=[self.user.id]
        ).first()
        if not management:
            raise ErrorBadRequest()
        management.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)