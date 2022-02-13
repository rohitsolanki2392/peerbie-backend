from datetime import datetime, timedelta
from django.contrib.auth.models import User
from django.db import transaction
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.decorators import action
from networks.serializers import (DomainSerializer, NetworkSSOConfigSerializer, NetworkIdentityProviderSerializer, 
        NetworkIdentityProviderUpdateSerializer)
from networks.models import Domain, NetworkSSOConfig, Network, Member, SCIMApplication
from users.models import IdentityProvider
from networks.tasks import provision_user
from api.views import BaseView
from utils.helpers import get_datetime_from_ts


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
        if "create" in data["config"] and data["config"]["create"]:
            provision_user.delay(network_uid, provider=instance.provider, invite=data["config"]["invite"])

        return Response(data, status=status.HTTP_200_OK)


class SCIMTokenView(BaseView):
    """
    Create a user and a long living token for SCIM endpoint authentication
    Mainly for azure user provisioning
    """
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def get(self, request, network_uid):
        network = Network.objects.get(uid=network_uid)
        if SCIMApplication.objects.filter(network=network).exists():
            sa = SCIMApplication.objects.get(network=network)
            refresh = RefreshToken(token=sa.refresh_token)
            access_token = refresh.access_token
            data = {
                "access": str(access_token),
                "expires": sa.expiry,
                "invite": sa.invite
            }
        else:
            data = {}

        return Response(data, status=status.HTTP_200_OK)

    def post(self, request, network_uid):
        invite = request.POST.get("invite", False)
        network = Network.objects.get(uid=network_uid)
        username = str(network.uid).replace("-", "")
        with transaction.atomic():
            new_user = User.objects.create(username=username, first_name=network, last_name="SCIM")
            refresh = RefreshToken.for_user(new_user)
            access_token = refresh.access_token
            refresh.set_exp(lifetime=timedelta(days=365))
            access_token.set_exp(lifetime=timedelta(days=365))
            expiry = get_datetime_from_ts(access_token.get("exp"))

            sa = SCIMApplication(user=new_user, network=network, invite=invite)
            sa.expiry = expiry
            sa.refresh_token = str(refresh)
            sa.save()

            data = {
                "access": str(access_token),
                "expires": expiry,
                "invite": sa.invite
            }
            return Response(data, status=status.HTTP_200_OK)
        return Response({"message": "Failed"}, status=status.HTTP_400_BAD_REQUEST)


class SCIMTokenRefreshView(BaseView):
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def post(self, request, network_uid):
        network = Network.objects.get(uid=network_uid)
        sa = SCIMApplication.objects.get(network=network)

        refresh = RefreshToken.for_user(sa.user)
        access_token = refresh.access_token
        refresh.set_exp(lifetime=timedelta(days=365))
        access_token.set_exp(lifetime=timedelta(days=365))

        expiry = get_datetime_from_ts(access_token.get("exp"))

        data = {
            "access": str(access_token),
            "expires": expiry,
            "invite": sa.invite
        }

        sa.expiry = expiry
        sa.refresh_token = str(refresh)
        sa.save()

        return Response(data, status=status.HTTP_200_OK)


class SCIMInviteSettingView(BaseView):
    """
    Invite user setting - azure user provisioning
    """
    permission_classes = [permissions.IsAuthenticated, IsNetworkAdmin]

    def put(self, request, network_uid):
        invite = request.data.get("invite", None)
        if invite:
            SCIMApplication.objects.filter(network_id=network_uid).update(invite=invite)

        return Response({"message": "Updated Successfully"}, status=status.HTTP_200_OK)

