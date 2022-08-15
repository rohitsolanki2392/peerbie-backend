from django.shortcuts import get_object_or_404
from django.contrib.auth.models import User
from django.utils.translation import ugettext as _

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions, ErrorBadRequest
from ..models import Tag, ContactInformation
from ..serializers import TagSerializer
from networks.models import Network, Channel
from folders.models import ToDoList
from users.models import ZapierSubscription

class ZapierSubscriptionCreateView(BaseView):
    """
    """

    def post(self, request):
        network = self.data.get('network', None)
        todolist = self.data.get('network', None)
        channel = self.data.get('network', None)
        if not network:
            raise ErrorBadRequest(_("network needs to be specified."))
        network = Network.objects.filter(uid=network).first()
        if todolist:
            todolist = ToDoList.objects.filter(uid=todolist).first()
        if channel:
            channel = Channel.objects.filter(uid=channel).first()
        zapsubscription = ZapierSubscription(user=self.user, channel=channel, network=network, todolist=todolist)
        zapsubscription.save()

        return Response({"uid": zapsubscription.uid}, status=status.HTTP_201_CREATED)


class ZapierSubscriptionDetailView(BaseView):
    """
    """

    def put(self, request, zapsubscription_uid):
        zapsubscription = get_object_or_404(ZapierSubscription, user=self.user, uid=zapsubscription_uid)
        network = self.data.get('network', None)
        todolist = self.data.get('network', None)
        channel = self.data.get('network', None)
        if network and Network.objects.filter(uid=network).exists():
            zapsubscription.network = Network.objects.filter(uid=network).first()
        if channel and Channel.objects.filter(uid=channel).exists():
            zapsubscription.channel = Channel.objects.filter(uid=channel).first()
        if todolist and ToDoList.objects.filter(uid=todolist).exists():
            zapsubscription.todolist = ToDoList.objects.filter(uid=todolist).first()
        zapsubscription.save()
        return Response({"uid": zapsubscription.uid}, status=status.HTTP_201_CREATED)

    def delete(self, request, zapsubscription_uid):
        zapsubscription = get_object_or_404(ZapierSubscription, user=self.user, uid=zapsubscription_uid)
        zapsubscription.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
