from django.shortcuts import get_object_or_404

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from ..models import Network, Member
from api.exceptions import ErrorPermissions
from network_settings.models import Role
from network_settings.serializers import RoleSerializer


class RoleDetailView(BaseView):
    """
    Provides the details of fields for the corresponding role slug.

    url: alpha/roles/<role_slug>/

    Details of each field will have;
    "filterable"
    "key"
    "mandatory"
    "name"
    "type"
    "value"
    "valueLabel"
    """

    serializer_class = RoleSerializer

    def get(self, request, slug):

        user = self.user
        network = self.request.GET.get("network", None)
        if network:
            try:
                network = Network.objects.get(uid=network)
            except:
                network = None
        role = get_object_or_404(Role, slug=slug)
        if network:
            member = Member.objects.filter(network=network, user=user).first()
        else:
            member = None
        # if not member:
        #     raise ErrorPermissions()
        response = RoleSerializer(
            instance=role, user=user, member=member, network=network
        ).data
        response.update(
            {
                "name": role.name,
                "slug": role.slug,
                "validationMethod": role.validation_method,
                "networkType": role.network_type,
                "roleRestriction": role.role_restriction,
                "networkId": role.network_type,
            }
        )
        if member:
            response["info"] = role.summarized_for_user(user, member=member)
        if network:
            # network = get_object_or_404(Network.objects.only('uid', 'validation_value'), uid=network)
            response["validationValue"] = network.validation_value
        return Response(response, status=status.HTTP_200_OK)
