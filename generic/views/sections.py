import ast
from django.shortcuts import get_object_or_404
from django.template.defaultfilters import slugify

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions, ErrorBadRequest
from ..models import Section
# from payments.models import Reward, RewardTrigger
from ..serializers import SectionSerializer
from networks.models import Network, Member
from issues.models import ToDo, Project
from folders.models import Folder


class SectionsListView(BaseView):
    """
    Lists all the inivitations of the user.


    url: alpha/sections/
    """

    serializer_class = SectionSerializer

    def get(self, request):

        queryset = Section.objects.filter(user=self.user)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True, network=self.network, user=self.user)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset, many=True, network=self.network, user=self.user)
        return Response(serializer.data)

    def post(self, request):
        data = self.data
        name = data.get('name')
        network = data.get('network')
        if not network:
            raise ErrorBadRequest('network is required')
        if not name:
            raise ErrorBadRequest('name is required')
        if network and not Network.objects.filter(uid=network).exists():
            raise ErrorBadRequest('Invalid network')
        network = Network.objects.get(uid=network)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        slug = slugify(name)
        if Section.objects.filter(slug=slug, network=network, user=self.user).exists():
            raise ErrorBadRequest('Section with same name already exists for user')
        section = Section(user=self.user, name=name, slug=slug, network=network)
        section.save()
        serializer = SectionSerializer(instance=section, network=self.network, user=self.user)
        return Response(serializer.data)


class SectionDetailView(BaseView):
    """
    Endpoint to get the details of invitation and to delete the invitation

    url: alpha/sections/<section_uid>/
    """
    serializer_class = SectionSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)

        serializer = SectionSerializer(instance=section, network=self.network, user=self.user)
        return Response(serializer.data)

    def put(self, request, section_uid):
        data = self.data
        todo_uids = data.get('todo_uids')
        todolist_uids = data.get('todolist_uids')
        project_uids = data.get('project_uids')
        section = get_object_or_404(Section, pk=section_uid)
        if todo_uids:
            section.todos.set(
                ToDo.objects.filter(uid__in=ast.literal_eval(todo_uids),
                                    network=section.network))
        if todolist_uids:
            section.todolists.set(
                Folder.objects.filter(uid__in=ast.literal_eval(todo_uids),
                                      network=section.network))
        if project_uids:
            section.projects.set(
                Project.objects.filter(uid__in=ast.literal_eval(todo_uids),
                                       network=section.network))
        section.save()
        serializer = SectionSerializer(instance=section, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, section_uid):

        section = get_object_or_404(Section, pk=section_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        section.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
