# from django.core.cache import cache
from django.shortcuts import get_object_or_404

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorPermissions
from api.views import BaseView

from network_settings.forms import DepartmentForm
from network_settings.serializers import DepartmentSerializer
from network_settings.models import Service, Role, NetworkRole, Department

from networks.models import Network
from networks.serializers import NetworkSerializer


class ParseError(Exception):
    pass


class DepartmentListView(BaseView):
    # Lists all network departments.

    serializer_class = DepartmentSerializer

    def get(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)
            queryset = network.department.all().order_by('name')
            query = self.request.GET.get('query', None)
            # if query is None:
            #     key = '%s_department_qs' % str(network_uid)
            #     if key in cache:
            #         queryset = cache.get(key)
            #     else:
            #         cache.set(key, queryset)
            if query:
                queryset = queryset.filter(name__icontains=query)
            return self.paginate(queryset)
        except ParseError as e:
            raise ErrorBadRequest(e.message)

    def post(self, request, network_uid):

        # user_agent = request.META.get('HTTP_USER_AGENT', '')
        data = request.POST.copy()
        self.data = data
        network = get_object_or_404(Network, pk=network_uid)

        form = DepartmentForm(data)

        if form.is_valid():
            department = form.save()
            # department.network_type = network.get_network_type
            department.save()
            network.department.add(department)

            # queryset = network.department.all().order_by('name')
            # key = '%s_department_qs' % str(network_uid)
            # if key in cache:
            #     cache.set(key, queryset)

            return Response(DepartmentSerializer(instance=department).data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class NetworkServiceView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/services/<slug>/

    """

    def put(self, request, network_uid, slug):

        service = get_object_or_404(Service, slug=slug)
        network = get_object_or_404(Network, pk=network_uid)
        if service not in network.service.all():
            raise ErrorPermissions("Sorry this service is not associated with the network")

        roles = self.data.get('roles', '')
        roles = Role.objects.filter(slug__in=roles.split(','))

        for role in roles:
            network_role = NetworkRole.objects.filter(role=role, network=network).first()
            if not network_role:
                network_role = NetworkRole(role=role, network=network)
                network_role.save()
            if service not in network_role.service.all():
                network_role.service.add(service)

        network.delete_from_cache()
        serializer = NetworkSerializer(instance=network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, slug):
        network = get_object_or_404(Network, pk=network_uid)
        service = get_object_or_404(Service, slug=slug)
        if service in network.service.all():
            network.service.remove(service)
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class NetworkServiceListView(BaseView):

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        return Response([{"name": i.name, "slug": i.slug} for i in network.service.all()], status=status.HTTP_200_OK)


class NetworkRoleView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/roles/<slug>/

    """

    def put(self, request, network_uid, slug):

        role = get_object_or_404(Role, slug=slug)
        network = get_object_or_404(Network, pk=network_uid)
        if role not in network.role.all():
            raise ErrorPermissions("Sorry this role is not associated with the network")

            # network.role.add(role)

        services = self.data.get('roles', '')
        services = Service.objects.filter(slug__in=services.split(','))

        network_role = NetworkRole.objects.filter(role=role, network=network).first()
        if not network_role:
            network_role = NetworkRole(role=role, network=network)
            network_role.save()
        for service in services:
            network_role.service.add(service)

        network.delete_from_cache()
        serializer = NetworkSerializer(instance=network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, slug):
        network = get_object_or_404(Network, pk=network_uid)
        service = get_object_or_404(Service, slug=slug)
        if service in network.service.all():
            network.service.remove(service)
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class NetworkDepartmentDetailView(BaseView):

    def delete(self, request, network_uid, department_uid):
        network = get_object_or_404(Network, pk=network_uid)
        department = get_object_or_404(Department, pk=department_uid)
        if department in network.department.all():
            network.department.remove(department)
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)
