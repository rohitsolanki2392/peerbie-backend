from rest_framework import viewsets, permissions
from networks.serializers import DomainSerializer, NetworkSSOConfigSerializer
from networks.models import Domain, NetworkSSOConfig


class DomainViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing domain instances.
    """
    serializer_class = DomainSerializer
    queryset = Domain.objects.all()
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        network_id = self.kwargs.get('network_uid')
        return super().get_queryset().filter(network_id=network_id)


class NetworkSSOConfigViewSet(viewsets.ModelViewSet):
    """
    A viewset for viewing and editing NetworkSSOConfig instances.
    """
    serializer_class = NetworkSSOConfigSerializer
    queryset = NetworkSSOConfig.objects.all()
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        network_id = self.kwargs.get('network_uid')
        return super().get_queryset().filter(network_id=network_id)