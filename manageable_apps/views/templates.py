import json
from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorCredentials, ErrorPermissions
from api.views import BaseView, CustomLimitPagination
from manageable_apps.forms import TemplateForm
from manageable_apps.models import (
    AppTemplate,
    AppTemplateDepartment,
    AppTemplateIndustry,
    CFReport,
    CustomApp,
)
from manageable_apps.serializers import (
    AppTemplateDepartmentSerializer,
    AppTemplateIndustrySerializer,
    TemplateSerializer,
)
from networks.models import Member


class CustomFlowTemplateListView(BaseView):
    serializer_class = TemplateSerializer

    http_method_names = ["get"]

    def get(self, request):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        queryset = AppTemplate.objects.filter(Q(public=True) | Q(user=self.user, public=False))
        return self.paginate(queryset)


class CustomFlowTemplateDetialView(BaseView):
    serializer_class = TemplateSerializer

    http_method_names = ["get", "delete", "put"]

    def get(self, request, template_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        template = get_object_or_404(AppTemplate, pk=template_uid)
        data = TemplateSerializer(template).data
        return Response(data)

    def delete(self, request, template_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        template = get_object_or_404(AppTemplate, pk=template_uid)
        template.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def put(self, request, template_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        template = get_object_or_404(AppTemplate, pk=template_uid)
        app = template.parent

        template.columns = app.columns
        template.actions = app.actions
        template.states = app.states
        template.workflow = app.workflow
        template.colour = app.colour
        if app.icon_id:
            template.icon = app.icon

        version = "v1"
        if app.version:
            version = f"v{int(app.version[1:])+1}"
        template.version = version

        template.form_title = app.form_title

        reports = list(
            CFReport.objects.filter(app=app, default_report=False).values(
                "parameter", "operator", "chart_type", "deafult_filter"
            )
        )

        if reports:
            template.reports = reports

        template.save()

        data = TemplateSerializer(template).data
        return Response(data)


class CustomFlowTemplateCreateView(BaseView):
    serializer_class = TemplateSerializer
    http_method_names = ["post"]

    def post(self, request, network_uid, app_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        app = get_object_or_404(CustomApp, pk=app_uid)

        member = Member.objects.filter(network_id=network_uid, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        self.data = json.loads(request.body.decode("utf-8"))

        form = TemplateForm(self.data)
        if form.is_valid():
            template = form.save(commit=False)
            template.user = self.user
            template.columns = app.columns
            template.actions = app.actions
            template.states = app.states
            template.workflow = app.workflow
            template.colour = app.colour
            if app.icon_id:
                template.icon = app.icon

            if app.version:
                template.version = app.version
            template.form_title = app.form_title
            template.parent = app

            reports = list(
                CFReport.objects.filter(app=app, default_report=False).values(
                    "parameter", "operator", "chart_type", "deafult_filter"
                )
            )

            if reports:
                template.reports = reports

            template.save()
            template_data = TemplateSerializer(template).data
            return Response(template_data, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest(form.errors)


# class CustomFlowUseTemplateView(BaseView):
#     serializer_class = AppSerializer
#     http_method_names = ['post']

#     def post(self, request, network_uid, template_uid):
#         if not self.user.is_authenticated:
#             raise ErrorCredentials()

#         template = get_object_or_404(AppTemplate, pk=template_uid)

#         member = Member.objects.filter(network_id=network_uid, user=self.user).first()
#         if not member:
#             raise ErrorPermissions()

#         self.data = json.loads(request.body.decode('utf-8'))

#         form = TemplateForm(self.data)
#         if form.is_valid():


class CustomFlowTemplateGetDepartmentListView(BaseView):
    serializer_class = AppTemplateDepartmentSerializer
    pagination_class = CustomLimitPagination

    http_method_names = ["get"]

    def get(self, request):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        queryset = AppTemplateDepartment.objects.all()

        if "q" in self.data and self.data["q"]:
            queryset = queryset.filter(name__icontains=self.data.get("q"))
        return self.paginate(queryset)


class CustomFlowTemplateGetIndustryListView(BaseView):
    serializer_class = AppTemplateIndustrySerializer
    pagination_class = CustomLimitPagination

    http_method_names = ["get"]

    def get(self, request):
        if not self.user.is_authenticated:
            raise ErrorCredentials()

        queryset = AppTemplateIndustry.objects.all()

        if "q" in self.data and self.data["q"]:
            queryset = queryset.filter(name__icontains=self.data.get("q"))
        return self.paginate(queryset)
