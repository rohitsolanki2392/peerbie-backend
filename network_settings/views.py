# from django.core.cache import cache
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
from django.shortcuts import get_object_or_404
from django.core.cache import cache
from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorPermissions
from api.views import BaseView, CustomLimitPagination

from network_settings.forms import DepartmentForm
from network_settings.serializers import DepartmentSerializer
from network_settings.models import Service, Role, NetworkRole, Department

from networks.models import Network
from networks.serializers import NetworkSerializer


class ParseError(Exception):
    pass


class DepartmentListView(BaseView):
    # Lists all network departments.
    pagination_class = CustomLimitPagination

    fields = [
        {
            "name": f,
            "required": DepartmentForm().fields[f].required,
            "description": DepartmentForm().fields[f].help_text,
            "schema": coreschema.String(),
        }
        for f in DepartmentForm().fields
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    serializer_class = DepartmentSerializer

    def get(self, request, network_uid):
        query = self.request.GET.get("query", None)
        lang = self.request.GET.get("l", "en-IN")

        if "tr" in lang:
            lang = "tr"
        else:
            lang = "en"

        offset = self.request.GET.get("offset", 0)
        limit = self.request.GET.get("limit", 50)
        if int(offset) < 50 and not query and limit == 50:
            data = cache.get(f"{network_uid}-departments-{lang}")
            if data:
                return Response(data)
        try:
            network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)
            queryset = network.department.only("uid", "name", "abbreviation").order_by(
                "name"
            )

            if query:
                queryset = queryset.filter(name__icontains=query)
            response = self.paginate(queryset)
            if int(offset) < 50 and not query and limit == 50:
                cache.set(f"{network_uid}-departments-{lang}", response.data, None)
            return response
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
            for lang in ["tr", "en"]:
                cache.delete(f"{network_uid}-departments-{lang}")

            return Response(
                DepartmentSerializer(instance=department).data,
                status=status.HTTP_201_CREATED,
            )
        else:
            raise ErrorBadRequest(form.errors)


class NetworkServiceView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/services/<slug>/

    """

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                "roles",
                required=True,
                description="Roles seperated by comma",
                location="path",
                schema=coreschema.String(),
            )
        ]
    )

    def put(self, request, network_uid, slug):

        service = get_object_or_404(Service, slug=slug)
        network = get_object_or_404(Network, pk=network_uid)
        if service not in network.service.all():
            raise ErrorPermissions(
                "Sorry this service is not associated with the network"
            )

        roles = self.data.get("roles", "")
        roles = Role.objects.filter(slug__in=roles.split(","))

        for role in roles:
            network_role = NetworkRole.objects.filter(
                role=role, network=network
            ).first()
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
        return Response(
            [{"name": i.name, "slug": i.slug} for i in network.service.all()],
            status=status.HTTP_200_OK,
        )


class NetworkRoleView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/roles/<slug>/

    """

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                "roles",
                required=True,
                description="Roles seperated by comma",
                location="path",
                schema=coreschema.String(),
            )
        ]
    )

    def put(self, request, network_uid, slug):

        role = get_object_or_404(Role, slug=slug)
        network = get_object_or_404(Network, pk=network_uid)
        if role not in network.role.all():
            raise ErrorPermissions("Sorry this role is not associated with the network")

            # network.role.add(role)

        services = self.data.get("roles", "")
        services = Service.objects.filter(slug__in=services.split(","))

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
        for lang in ["tr", "en"]:
            cache.delete(f"{network_uid}-departments-{lang}")
        return Response(status=status.HTTP_204_NO_CONTENT)
