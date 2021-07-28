from django.template.defaultfilters import slugify
from django.shortcuts import get_object_or_404


from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from networks.models import Network, Member, Channel

from utils.helpers import get_privacy_filtered_results


from ..models import Issue, Project
from ..serializers import ProjectSerializer


class ArchivedProjectsListView(BaseView):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/archived_projects/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Project.archived_objects.filter(network=network)
        author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset)


class ProjectsListView(BaseView):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/projects/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        archived = request.GET.get('archived', False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.active_objects
        queryset = projects.filter(network=network)
        author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)

        if self.user.is_authenticated:
            channel = None
            data = self.data.copy()
            name = data.get('name')
            slug = slugify(name)
            archived = data.get('archived', False)

            if not Project.active_objects.filter(slug=slug).exists():
                project = Project(name=name, slug=slug)
                project.save()
            else:
                project = Project.active_objects.filter(slug=slug).first()
            if data.get('channel'):
                if not Channel.objects.filter(uid=data.get('channel')).exists():
                    raise ErrorBadRequest("Invalid Channel")
                else:
                    channel = Channel.objects.filter(uid=data.get('channel')).first()
            project.start_date = data.get('start_date', None)
            project.end_date = data.get('end_date', None)
            project.network = network
            project.channel = channel
            project.user = self.user

            if data.get('custom_privacy'):
                project.custom_privacy = data.get('custom_privacy')

            if data.get('content_privacy', None):
                project.content_privacy = data.get('content_privacy')
            if archived in ['True', 'true', True, 1, '1']:
                project.archived = True
            else:
                project.archived = False
            project.save()
            project = Project.objects.filter(uid=project.uid).annotate_for_user(self.user).first()
            serializer = ProjectSerializer(instance=project, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)


class ProjectDetailView(BaseView):
    """
    Provides the detail of project.

    url: alpha/network/<network_uid>/projects/<project_uid>/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid, project_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            network = get_object_or_404(Network, pk=network_uid)
            projects = Project.objects

            project = get_object_or_404(projects, pk=project_uid)
            if network != project.network:
                raise ErrorBadRequest()
            queryset = projects.filter(uid=project_uid).annotate_for_user(self.user)
            if self.user != project.user and Member.objects.filter(network=network, user=self.user).exists():
                member = Member.objects.filter(network=network, user=self.user).first()
                queryset = get_privacy_filtered_results(member, queryset, self.user)
            project = queryset.first()
            if not project:
                raise ErrorPermissions()
            serializer = ProjectSerializer(instance=project, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, project_uid):
        name = None
        channel = None
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project, pk=project_uid)
        data = self.data.copy()
        archived = data.get('archived', False)

        if data.get('channel'):
            if not Channel.objects.filter(uid=data.get('channel')).exists():
                raise ErrorBadRequest("Invalid Channel")
            else:
                channel = Channel.objects.filter(uid=data.get('channel')).first()
        if project.network != network:
            raise ErrorBadRequest()
        name = data.get('name')
        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        if name:
            slug = slugify(name)

        project.custom_privacy = custom_privacy
        project.content_privacy = content_privacy
        if archived in ['True', 'true', True, 1, '1']:
            project.archived = True
        else:
            project.archived = False
        if name:
            project.name = name
            project.slug = slug
        if data.get('start_date', None):
            project.start_date = data.get('start_date', None)
        if data.get('end_date', None):
            project.end_date = data.get('end_date', None)
        project.channel = channel
        project.user = self.user
        project.network = network
        project.save()
        if project.archived:
            project = Project.archived_objects.filter(uid=project.uid).annotate_for_user(self.user).first()
        else:
            project = Project.active_objects.filter(uid=project.uid).annotate_for_user(self.user).first()

        serializer = ProjectSerializer(instance=project)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, project_uid):
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project, pk=project_uid)
        if network != project.network:
            raise ErrorBadRequest()
        Issue.objects.filter(project=project, network=network).delete()
        project.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectsListCountView(BaseView):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/project_counts/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Project.archived_objects.filter(network=network)
        author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
        else:
            raise ErrorPermissions()

        queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        data = {'archived_counts': queryset.count()}
        return Response(data, status=status.HTTP_200_OK)
