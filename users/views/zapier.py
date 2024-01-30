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
from issues.models import Product
from users.models import ZapierSubscription


class ZapierSubscriptionCreateView(BaseView):
    """
    https://platform.zapier.com/docs/triggers
    """

    def post(self, request):
        network = self.data.get("network", None)
        todolist = self.data.get("todolist", None)
        channel = self.data.get("channel", None)
        webhook_url = self.data.get("url", None)
        product = self.data.get("product", None)
        subscription_type = self.data.get("type", None)
        if not network:
            raise ErrorBadRequest(_("network needs to be specified."))
        if not webhook_url:
            raise ErrorBadRequest(_("'url' parameter is missing."))
        network = Network.objects.filter(uid=network).first()
        zap_subscription = ZapierSubscription(
            user=self.user, network=network, type=subscription_type, url=webhook_url
        )
        if todolist and ToDoList.objects.filter(uid=todolist).exists():
            zap_subscription.todolist = ToDoList.objects.get(uid=todolist)

        if channel and Channel.objects.filter(uid=channel).exists():
            zap_subscription.channel = Channel.objects.get(uid=channel)
        if product and Product.objects.filter(uid=product).exists():
            zap_subscription.product = Product.objects.get(uid=product)
        zap_subscription.save()

        return Response({"uid": zap_subscription.uid}, status=status.HTTP_201_CREATED)


class ZapierSubscriptionDetailView(BaseView):
    """
    https://platform.zapier.com/docs/triggers
    """

    def put(self, request, zap_subscription_uid):
        zap_subscription = get_object_or_404(
            ZapierSubscription, user=self.user, uid=zap_subscription_uid
        )
        network = self.data.get("network", None)
        todolist = self.data.get("todolist", None)
        channel = self.data.get("channel", None)
        if network and Network.objects.filter(uid=network).exists():
            zap_subscription.network = Network.objects.filter(uid=network).first()
        if channel and Channel.objects.filter(uid=channel).exists():
            zap_subscription.channel = Channel.objects.filter(uid=channel).first()
        if todolist and ToDoList.objects.filter(uid=todolist).exists():
            zap_subscription.todolist = ToDoList.objects.filter(uid=todolist).first()
        zap_subscription.save()
        return Response({"uid": zap_subscription.uid}, status=status.HTTP_201_CREATED)

    def delete(self, request, zap_subscription_uid):
        zap_subscription = get_object_or_404(
            ZapierSubscription, user=self.user, uid=zap_subscription_uid
        )
        zap_subscription.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
