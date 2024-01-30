from django.shortcuts import get_object_or_404

from django.core.cache import cache

from api.exceptions import ErrorBadRequest
from api.views import BaseView

from rest_framework.response import Response
from rest_framework import status

from networks.models import Network

from payments.serializers import RewardTriggerSerializer
from payments.forms import RewardTriggerForm
from payments.models import RewardTrigger
from network_settings.models import Role


class ParseError(Exception):
    pass


class RewardTriggerListViewBase(BaseView):
    # Lists all network reward_triggers.

    serializer_class = RewardTriggerSerializer

    def get(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)
            queryset = network.reward_trigger.all().order_by("name")
            query = self.request.GET.get("query", None)
            if query is None:
                key = "%s_reward_trigger_qs" % str(network_uid)
                if key in cache:
                    queryset = cache.get(key)
                else:
                    cache.set(key, queryset)
            else:
                queryset = queryset.filter(name__icontains=query)
            return self.paginate(queryset)
        except ParseError as e:
            raise ErrorBadRequest(e.message)

    # def post(self, request, network_uid):
    #
    #     # user_agent = request.META.get('HTTP_USER_AGENT', '')
    #     data = request.POST.copy()
    #     self.data = data
    #     network = get_object_or_404(Network, pk=network_uid)
    #     reward_
    #
    #     form = RewardTriggerForm(data)
    #     roles = data.get('roles', '')
    #     roles = Role.objects.filter(slug__in=roles.split(','))
    #
    #     if form.is_valid():
    #         reward_trigger = form.save()
    #         # reward_trigger.network_type = network.get_network_type
    #         reward_trigger.save()
    #         for role in roles:
    #             reward_trigger.roles.add(role)
    #         network.reward_trigger.add(reward_trigger)
    #
    #         return Response(RewardTriggerSerializer(instance=reward_trigger).data, status=status.HTTP_201_CREATED)
    #     else:
    #         raise ErrorBadRequest(form.errors)


class RewardTriggerDetailView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/reward_triggers/<reward_uid>/

    """

    serializer_class = RewardTriggerSerializer

    def get(self, request, network_uid, reward_uid):
        """Returns a list of networks associated with a account"""

        network = get_object_or_404(Network, pk=network_uid)
        reward_trigger = get_object_or_404(RewardTrigger, pk=reward_uid)
        if reward_trigger not in network.reward_trigger.all():
            raise ErrorBadRequest()
        serializer = RewardTriggerSerializer(instance=reward_trigger)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, reward_uid):

        reward_trigger = get_object_or_404(RewardTrigger, pk=reward_uid)
        network = get_object_or_404(Network, pk=network_uid)
        reward_value = self.data.get("reward_value")
        if reward_value:
            network.reward_trigger.remove(reward_trigger)
            reward_trigger.pk = None
            reward_trigger.reward_value = reward_value
            reward_trigger.template_master_id = reward_uid
            reward_trigger.save()

            for role in roles:
                if role not in reward_trigger.roles.all():
                    reward_trigger.roles.add(role)
            network.reward_trigger.add(reward_trigger)

        network.delete_from_cache()
        serializer = RewardTriggerSerializer(instance=reward_trigger)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, reward_uid):
        delete = False
        network = get_object_or_404(Network, pk=network_uid)
        reward_trigger = get_object_or_404(RewardTrigger, pk=reward_uid)
        if (
            network in reward_trigger.networks.all()
            and reward_trigger.networks.count() == 1
        ):
            delete = True
        network.reward_trigger.remove(reward_trigger)
        if delete:
            reward_trigger.delete()
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)
