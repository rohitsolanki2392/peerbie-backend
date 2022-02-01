from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from networks.serializers import (DomainSerializer, NetworkSSOConfigSerializer, NetworkIdentityProviderSerializer, 
        NetworkIdentityProviderUpdateSerializer)
from networks.models import Domain, NetworkSSOConfig, Network, Member
from users.models import IdentityProvider
from networks.tasks import provision_user


from rest_framework import permissions

    
class IsNetworkAdmin(permissions.BasePermission):
    """
    Global permission check for admin privilege
    """

    def has_permission(self, request, view):
        network_id = view.kwargs.get('network_uid')
        member = Member.objects.filter(network_id=network_id, user=request.user).first()
        is_admin = member and member.member_type == "admin"
        return is_admin or request.user.is_superuser


class DomainViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing domain instances.
    """
    serializer_class = DomainSerializer
    queryset = Domain.objects.all()
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def get_queryset(self):
        network_id = self.kwargs.get('network_uid')
        return super().get_queryset().filter(network_id=network_id)


class NetworkSSOConfigViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing NetworkSSOConfig instances.
    """
    serializer_class = NetworkSSOConfigSerializer
    queryset = NetworkSSOConfig.objects.all()
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def get_queryset(self):
        network_id = self.kwargs.get('network_uid')
        return super().get_queryset().filter(network_id=network_id)


class NetworkIdentityProviderViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing IdentityProvider instances.
    """
    serializer_class = NetworkIdentityProviderSerializer
    queryset = IdentityProvider.objects.all()
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def get_queryset(self):
        network_id = self.kwargs.get('network_uid')
        return super().get_queryset().filter(network_id=network_id)


    @action(methods=["patch"], detail=True)
    def update_config(self, request, network_uid, pk=None):
        instance = self.get_object()
        serializer = NetworkIdentityProviderUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        data = serializer.data
        print (data)
        if "create" in data["config"] and data["config"]["create"]:
            provision_user.delay(network_uid, provider=instance.provider, invite=data["config"]["invite"])

        return Response(data, status=status.HTTP_200_OK)

