import ast
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.template.defaultfilters import slugify
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
from rest_framework.permissions import AllowAny

# from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from networks.models import Network, Member, Channel

# from generic.models import Reminder
from generic.serializers import SectionSerializer

# from utils.helpers import get_privacy_filtered_results
from folders.models import ToDoList
from generic.models import Section, SectionAttachments
from notifications.models import InAppNotificationType

from ..models import Issue, Project, ToDo
from ..serializers import ProjectSerializer, ToDoSerializer

from issues.views.todos import ToDoListView


class ArchivedProjectsListView(BaseView):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/archived_projects/

    """

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Project.archived_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # author_queryset = queryset.filter(user=self.user)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorPermissions()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        return self.paginate(queryset)


class ProjectsListView(BaseView):
    """
    Lists all the projects of a network.

    url: alpha/network/<network_uid>/projects/

    """

    fields = [
        {
            "name": "custom_privacy",
            "required": False,
            "description": "Custom Privacy",
            "schema": coreschema.Array(),
        },
        {
            "name": "content_privacy",
            "required": False,
            "description": "Content Privacy",
            "schema": coreschema.Object(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "name",
            "required": True,
            "description": "Name",
            "schema": coreschema.String(),
        },
        {
            "name": "start_date",
            "required": False,
            "description": "Start Date",
            "schema": coreschema.String(),
        },
        {
            "name": "end_date",
            "required": False,
            "description": "End Date",
            "schema": coreschema.String(),
        },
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

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)
        archived = request.GET.get("archived", False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.active_objects
        queryset = projects.filter(network=network, visible_users__contains=[self.user.id])
        # author_queryset = queryset.filter(user=self.user)

        if not self.member:
            if Member.objects.filter(network=network, user=self.user).exists():
                member = Member.objects.filter(network=network, user=self.user).first()
                self.member = member
            else:
                raise ErrorPermissions()

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)

        query = request.GET.get("query", None)
        channel = request.GET.get("channel", None)
        if query:
            queryset = queryset.filter(name__icontains=query)
        if channel and Channel.objects.filter(uid=channel).exists():
            queryset = queryset.filter(channel_id=channel)
        queryset = queryset.select_related(
            "user", "user__profile", "user__profile__image", "channel"
        ).distinct()

        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)

        if self.user.is_authenticated:
            channel = None
            data = self.data.copy()
            name = data.get("name")
            if not name:
                raise ErrorBadRequest("Name is required")
            if len(name) >= 100:
                raise ErrorBadRequest("name cannot be greater than 100 characters")
            slug = slugify(name)
            archived = data.get("archived", False)
            project = Project(name=name, slug=slug)
            if data.get("channel"):
                if not Channel.objects.filter(uid=data.get("channel")).exists():
                    raise ErrorBadRequest("Invalid Channel")
                else:
                    channel = Channel.objects.filter(uid=data.get("channel")).first()
            project.start_date = data.get("start_date", None)
            project.end_date = data.get("end_date", None)
            project.network = network
            project.channel = channel
            project.user = self.user

            if data.get("custom_privacy"):
                project.custom_privacy = data.get("custom_privacy")

            if data.get("content_privacy", None):
                project.content_privacy = data.get("content_privacy")
            if archived in ["True", "true", True, 1, "1"]:
                project.archived = True
            else:
                project.archived = False
            project.save()
            if not network.plan_quotas:
                network.plan_quotas = {}
            network.plan_quotas["number_of_projects"] = Project.objects.filter(
                network=network
            ).count()
            network.save()
            project = (
                Project.objects.filter(uid=project.uid)
                .annotate_for_user(self.user)
                .first()
            )
            serializer = ProjectSerializer(instance=project, user=self.user)
            section = Section(
                network=network, project=project, user=self.user, name=_("ToDos")
            )
            section.save()
            section = Section(
                network=network, project=project, user=self.user, name=_("Doing")
            )
            section.save()
            section = Section(
                network=network, project=project, user=self.user, name=_("Done")
            )
            section.save()
            return Response(serializer.data, status=status.HTTP_200_OK)


class ProjectDetailView(BaseView):
    """
    Provides the detail of project.

    url: alpha/network/<network_uid>/projects/<project_uid>/

    """

    fields = [
        {
            "name": "custom_privacy",
            "required": False,
            "description": "Custom Privacy",
            "schema": coreschema.Array(),
        },
        {
            "name": "content_privacy",
            "required": False,
            "description": "Content Privacy",
            "schema": coreschema.Object(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "name",
            "required": True,
            "description": "Name",
            "schema": coreschema.String(),
        },
        {
            "name": "start_date",
            "required": False,
            "description": "Start Date",
            "schema": coreschema.String(),
        },
        {
            "name": "end_date",
            "required": False,
            "description": "End Date",
            "schema": coreschema.String(),
        },
        {
            "name": "status",
            "required": False,
            "description": "Status",
            "schema": coreschema.String(),
        },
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
            queryset = projects.filter(
                uid=project_uid, visible_users__contains=[self.user.id]
            ).annotate_for_user(self.user)
            # if self.user != project.user and Member.objects.filter(network=network, user=self.user).exists():
            #     member = Member.objects.filter(network=network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            project = queryset.first()
            if not project:
                raise ErrorPermissions()
            serializer = ProjectSerializer(instance=project, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, project_uid):
        name = None
        channel = None
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project.objects.all(), pk=project_uid)
        data = self.data.copy()
        archived = data.get("archived", False)
        project_status = data.get("status", False)

        if data.get("channel"):
            if not Channel.objects.filter(uid=data.get("channel")).exists():
                raise ErrorBadRequest("Invalid Channel")
            else:
                channel = Channel.objects.filter(uid=data.get("channel")).first()
        if project.network != network:
            raise ErrorBadRequest()
        name = data.get("name")
        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        if name:
            slug = slugify(name)

        project.custom_privacy = custom_privacy
        project.content_privacy = content_privacy
        if archived in ["True", "true", True, 1, "1"]:
            project.archived = True
        else:
            project.archived = False
        if name:
            project.name = name
            project.slug = slug
        if data.get("start_date", None):
            project.start_date = data.get("start_date", None)
        if data.get("end_date", None):
            project.end_date = data.get("end_date", None)
        project.channel = channel
        project.user = self.user
        project.network = network
        if project_status:
            project.status = Project.Status.from_slug(project_status)
        project.reset_counts
        project.save()
        project.delete_from_cache()
        for post in project.post_set.all():
            post.delete_from_cache()
        if project.archived:
            project = (
                Project.archived_objects.filter(uid=project.uid)
                .annotate_for_user(self.user)
                .first()
            )
        else:
            project = (
                Project.active_objects.filter(uid=project.uid)
                .annotate_for_user(self.user)
                .first()
            )

        if project_status:
            inappnotification_type = InAppNotificationType.objects.get(
                slug="project-status-update"
            )
            project.create_inappnotifications(self.user, inappnotification_type)

        serializer = ProjectSerializer(instance=project)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, project_uid):
        network = get_object_or_404(Network, pk=network_uid)
        project = get_object_or_404(Project.objects.all(), pk=project_uid)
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
        queryset = Project.archived_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # author_queryset = queryset.filter(user=self.user)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorPermissions()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset
        # queryset = queryset.annotate_for_user(self.user)
        queryset = queryset.distinct()

        data = {"archived_counts": queryset.count()}
        return Response(data, status=status.HTTP_200_OK)


class ProjectToDoListView(ToDoListView):

    serializer_class = ToDoSerializer

    def get(self, request, project_uid):

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        archived = request.GET.get("archived", False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.active_objects
        todolists = ToDoList.objects

        project = get_object_or_404(projects, pk=project_uid)
        member = Member.objects.filter(user=self.user, network=project.network).first()
        network = project.network
        if not member:
            raise ErrorPermissions()

        todolists = todolists.filter(network=network, visible_users__contains=[self.user.id])
        # author_todolists = todolists.filter(user=self.user, network=network)
        # todolists = todolists.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
        todolists = todolists.filter(user=self.user) | todolists.filter(visible=True)
        # todolists = get_privacy_filtered_results(member, todolists, self.user)
        # todolists = author_todolists | todolists

        queryset = ToDo.objects.filter(
            visible_users__contains=[self.user.id], project=project, network=project.network
        ).filter(Q(folder__in=todolists) | Q(folder__isnull=True))

        # author_queryset = queryset.filter(user=self.user)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset
        sort_by_order = False
        if request.GET.get("remove_section_tasks"):
            sort_by_order = True
            sections = Section.objects.filter(project=project)
            section_sub_tasks_uids = SectionAttachments.objects.filter(
                section__in=sections
            ).values_list("todo_id", flat=True)
            queryset = queryset.exclude(uid__in=section_sub_tasks_uids)

        queryset = self.filter_results(queryset=queryset)
        queryset = queryset.annotate_for_user(self.user)
        if sort_by_order:
            queryset = queryset.order_by("order")
        return self.paginate(queryset)

    # def filter_results(self, queryset):

    #     params = self.request.GET
    #     sorting = False

    #     filter_name = params.get('type', None)
    #     filter_conditions = []
    #     if filter_name:
    #         filter_conditions.append(Q(type=Issue.Types.from_slug(filter_name)))
    #         # queryset = queryset.filter(type=ToDo.Types.from_slug(filter_name))
    #     # queryset = queryset.filter(assignee=self.user)

    #     # Fulltext filter
    #     parent = params.get('parent', False)
    #     query = params.get('query', '')
    #     if query:
    #         if not parent:
    #             filter_conditions.append(
    #                 Q(title__icontains=query) |
    #                 Q(description__icontains=query) |
    #                 Q(tags__name__icontains=query))

    #             # queryset = queryset.filter(
    #             #     Q(title__icontains=query) |
    #             #     Q(description__icontains=query) |
    #             #     Q(tags__name__icontains=query))
    #         else:
    #             filter_conditions.append(Q(parent__isnull=True))
    #             filter_conditions.append(
    #                 Q(title__icontains=query) |
    #                 Q(description__icontains=query) |
    #                 Q(tags__name__icontains=query))
    #             # queryset = queryset.filter(parent__isnull=True).filter(
    #             #     Q(title__icontains=query) |
    #             #     Q(description__icontains=query) |
    #             #     Q(tags__name__icontains=query))

    #     if 'today' in params:
    #         filter_conditions.append(Q(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date()))

    #         # queryset = queryset.filter(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date())
    #     if 'past' in params:
    #         today = date.today()
    #         weekday = today.weekday()
    #         start_delta = timedelta(days=weekday, weeks=1)
    #         start_of_week = today - start_delta
    #         end_of_week = start_of_week + timedelta(days=5)

    #         end_of_month = today - timedelta(days=today.day)
    #         filter_conditions.append(
    #             Q(status=ToDo.Status.OPEN.value) &
    #             Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
    #             Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
    #             Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
    #             Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))

    #         # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
    #         #     Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
    #         #     Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
    #         #     Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
    #         #     Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
    #     if 'open' in params:
    #         filter_conditions.append(Q(status=ToDo.Status.OPEN.value))

    #         # queryset = queryset.filter(status=ToDo.Status.OPEN.value)
    #     if 'closed' in params:
    #         closed = params.get('closed')
    #         if closed == 'Today':
    #             filter_conditions.append(Q(closed_date__date=datetime.now().date()))

    #             # queryset = queryset.filter(closed_date__date=datetime.now().date())
    #         elif closed == 'Yesterday':
    #             filter_date = datetime.now() - timedelta(days=1)
    #             filter_conditions.append(Q(closed_date__date=filter_date.date()))

    #             # queryset = queryset.filter(closed_date__date=filter_date.date())
    #         elif closed == 'Last Week':
    #             today = date.today()
    #             weekday = today.weekday()
    #             start_delta = timedelta(days=weekday, weeks=1)
    #             start_of_week = today - start_delta
    #             end_of_week = start_of_week + timedelta(days=5)

    #             filter_conditions.append(
    #                 Q(closed_date__date__range=[start_of_week, end_of_week]))

    #             # queryset = queryset.filter(
    #             #     closed_date__date__range=[start_of_week, end_of_week])
    #         elif closed == 'Last Month':
    #             today = date.today()
    #             end_of_month = today - timedelta(days=today.day)
    #             start_of_month = end_of_month.replace(day=1)
    #             filter_conditions.append(
    #                 Q(closed_date__date__range=[start_of_month, end_of_month]))

    #             # queryset = queryset.filter(
    #             #     closed_date__date__range=[start_of_month, end_of_month])
    #         elif closed == 'All Time':
    #             filter_conditions.append(Q(status=ToDo.Status.CLOSED.value))

    #             # queryset = queryset.filter(status=ToDo.Status.CLOSED.value)

    #     if 'priority' in params:
    #         priority = params.get('priority')
    #         filter_conditions.append(Q(priority=Issue.PriorityType.from_slug(priority)))

    #         # queryset = queryset.filter(priority=ToDo.PriorityType.from_slug(priority))

    #     if 'closedDate' in params:
    #         closed_date = dparser.parse(params.get('closedDate'), fuzzy=True)
    #         filter_conditions.append(Q(closed_date__date=closed_date.date()))

    #         # queryset = queryset.filter(closed_date__date=closed_date.date())
    #     if 'completed' in params:
    #         filter_conditions.append(Q(closed_date__isnull=False))

    #         # queryset = queryset.filter(closed_date__isnull=False)
    #     if 'project' in params:
    #         filter_conditions.append(Q(project__slug=params.get('project')))

    #         # queryset = queryset.filter(project__slug=params.get('project'))

    #     channel = params.get('channel', None)
    #     if channel:
    #         filter_conditions.append(Q(channel_id=channel))

    #         # queryset = queryset.filter(channel_id=channel)

    #     if 'assigned' in params:
    #         filter_conditions.append(Q(assignee=self.user))

    #         # queryset = queryset.filter(assignee=self.user)

    #     if 'assigned_user' in params:
    #         filter_conditions.append(Q(assignee__username=params.get('assigned_user')))

    #         # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

    #     if 'status' in params:
    #         status = params.get('status')
    #         filter_conditions.append(Q(status=ToDo.Status.from_slug(status)))

    #         # queryset = queryset.filter(status=ToDo.Status.from_slug(status))

    #     if 'date' in params:
    #         sorting = True
    #         created_date = dparser.parse(params.get('date'), fuzzy=True)
    #         end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
    #         start_of_month = created_date + relativedelta(day=1)

    #         weekday = created_date.weekday()
    #         start_delta = timedelta(days=weekday)
    #         start_of_week = created_date - start_delta
    #         end_of_week = start_of_week + timedelta(days=5)
    #         filter_conditions.append(
    #             Q(created__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.DAILY.value) |
    #             Q(one_off__date=created_date.date(), repeat_cycle=Issue.RepeatCycles.ONE_OFF.value) |
    #             Q(open_date__range=[start_of_month, end_of_month],
    #               repeat_cycle=Issue.RepeatCycles.MONTHLY.value) |
    #             Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=Issue.RepeatCycles.WEEKLY.value))
    #         queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
    #         queryset = queryset.distinct().order_by('repeat_cycle', 'order')
    #         return queryset
    #     queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
    #     if 'reminder' in params:
    #         uids = Reminder.objects.filter(
    #             user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
    #             content_type=ContentType.objects.get_for_model(Issue)).values_list('content_uid', flat=True)
    #         queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)

    #     due_date = params.get('due_date', None)
    #     sort_priority = params.get('sort_priority', None)
    #     sort_name = params.get('sort_title', None)

    #     if due_date:
    #         sorting = True
    #         queryset = queryset.order_by('repeat_cycle')

    #     if sort_priority:
    #         sorting = True
    #         queryset = queryset.order_by('priority', 'repeat_cycle')

    #     if 'assignee' in params:
    #         sorting = True
    #         queryset = queryset.order_by('assignee__first_name', 'priority')

    #     if sort_name:
    #         sorting = True
    #         queryset = queryset.order_by('title')
    #     if not sorting:
    #         queryset = queryset.distinct().order_by('order', 'repeat_cycle')
    #     return queryset


class SectionProjectListView(BaseView):

    serializer_class = ProjectSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        queryset = [
            i.project
            for i in SectionAttachments.objects.filter(section=section).order_by(
                "order"
            )
            if i.project
        ]
        return self.paginate(queryset)


class ProjectSectionListView(BaseView):

    serializer_class = SectionSerializer

    def get(self, request, project_uid):
        archived = request.GET.get("archived", False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.active_objects

        project = get_object_or_404(projects, pk=project_uid)
        project = get_object_or_404(Project, pk=project_uid)
        queryset = Section.objects.filter(project=project)
        # serializer = SectionSerializer(queryset, many=True, network=self.network, user=self.user)
        return self.paginate(queryset.order_by("order"))


class ProjectToDosOrderView(BaseView):
    fields = [
        {
            "name": "contents",
            "required": False,
            "description": "contents Eg: [{'uid': 'uid', 'order': 'order }]",
            "schema": coreschema.Array(),
        },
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

    def post(self, request, project_uid):
        project = get_object_or_404(Project, pk=project_uid)
        data = self.data.copy()
        contents = data.get("contents", "{}")
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest("Invalid contents")
        if contents:
            for item in contents:
                if ToDo.objects.filter(uid=item["uid"]).exists():
                    todo = ToDo.objects.get(uid=item["uid"])
                    if todo.project == project:
                        todo.order = int(item["order"])
                        todo.saved_from = "issues/views/projects/ln:533"
                        todo.save()
        return Response(status=status.HTTP_200_OK)


class ProjectDuplicateView(BaseView):
    def put(self, request, project_uid):
        project = get_object_or_404(Project.objects.all(), pk=project_uid)

        project_section_uid_maps = {}
        project_todo_uid_maps = {}
        sub_task_uids = []
        for section in Section.objects.filter(project=project):
            old_uid = section.pk
            section.pk = None
            section.name = section.name + "(Copy)"
            section.slug = section.slug + "-copy"
            section.save()
            project_section_uid_maps[old_uid] = section.uid

        for todo in ToDo.all_objects.filter(project=project):
            section_uid_maps = {}
            sub_task_uids = []
            for section in Section.objects.filter(todo=todo):
                old_uid = section.pk
                section.pk = None
                section.name = section.name + "(Copy)"
                section.slug = section.slug + "-copy"
                section.save()
                section_uid_maps[old_uid] = section.uid

            for sub_task in ToDo.sub_tasks.filter(content_uid=todo.uid):
                old_sub_task_id = sub_task.uid
                sub_task.pk = None
                sub_task.status = ToDo.Status.OPEN.value
                sub_task.title = sub_task.title + "(Copy)"
                sub_task.save()
                sub_task_uids.append(sub_task.uid)
                for sa in SectionAttachments.objects.filter(
                    section__todo=todo, todo_id=old_sub_task_id
                ):
                    if sa.section_id in section_uid_maps:
                        sa.section_id = section_uid_maps[sa.section_id]
                        sa.todo = sub_task
                        sa.pk = None
                        sa.save()
            old_uid = todo.uid
            todo.pk = None
            todo.title = todo.title + "(Copy)"
            todo.status = ToDo.Status.OPEN.value
            todo.save()
            todo = ToDo.all_objects.get(uid=todo.uid)
            project_todo_uid_maps[old_uid] = todo.uid
            ToDo.sub_tasks.filter(content_uid=old_uid, uid__in=sub_task_uids).update(
                content_uid=todo.uid
            )
            Section.objects.filter(uid__in=section_uid_maps.values()).update(todo=todo)

        # data = self.data.copy()
        project.pk = None
        project.name = project.name + "(Copy)"
        project.status = Project.Status.ON_TRACK.value
        project.save()
        project = Project.objects.get(uid=project.uid)
        project.delete_from_cache()

        Section.objects.filter(uid__in=project_section_uid_maps.values()).update(
            project=project
        )
        ToDo.objects.filter(uid__in=project_todo_uid_maps.values()).update(
            project=project
        )

        serializer = ProjectSerializer(instance=project)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProjectSectionCountsView(BaseView):
    def get(self, request, project_uid, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        project = get_object_or_404(Project, pk=project_uid)
        if section.project != project:
            raise ErrorBadRequest()
        todo_uids = SectionAttachments.objects.filter(section=section).values_list(
            "todo_id", flat=True
        )
        queryset = ToDo.all_objects.filter(uid__in=todo_uids)
        data = {
            "totalCount": queryset.count(),
            "openCount": queryset.filter(status=ToDo.Status.OPEN.value).count(),
            "closedCount": queryset.filter(status=ToDo.Status.CLOSED.value).count(),
            "userCount": queryset.filter(assignee=self.user).count(),
        }
        return Response(data, status=status.HTTP_200_OK)


class ProjectsBaseListView(BaseView):
    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Project.active_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # author_queryset = queryset.filter(user=self.user)
        if Member.objects.filter(network=network, user=self.user).exists():
            return Response(
                [{"id": project.uid, "name": project.name} for project in queryset],
                status=status.HTTP_200_OK,
            )

        return Response({}, status=status.HTTP_200_OK)


class ZapProjectListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = ProjectSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        project = Project.objects.filter(network=network).first()

        data = {
            'uid': '4344e817-99be-423b-a88c-5e34dfb27a72',
            'custom_privacy': None,
            'user': {
                'username': '981afbf5-15a7-4f62-b91d-d9202098c3cf',
                'first_name': 'Albato',
                'last_name': 'Testing',
                'images': [],
                'userId': 11618,
                'name': 'Albato Testing',
                'email': 'albatotesting@peerbie.com',
                'formatted_role': 'Employee-Operations-this month-Albato Integration',
                'primary_role': 'Albato Integration',
                'member_id': '6d3da77d-159c-4b35-b1f5-e6d07d0c2a05',
                'manager': None
            },
            'name': 'Integrations',
            'slug': 'integrations',
            'channel': None,
            'open_count': 0,
            'total_count': 0,
            'section_count': 0,
            'total_estimate_time': '0',
            'total_elapsed_time': '0',
            'status': 'on_track',
            'outcome_counts': {'happy': 0, 'sad': 0, 'neutral': 0},
            'created': '2024-02-20 16:34:14+0000',
            'content_privacy': None,
            'start_date': None,
            'end_date': None,
            'archived': False,
            'email_last_sent': '2024-02-29 06:18:42+0000',
            'email_notifications': True,
            'network': '628f7bce-5278-4479-9173-e07708946fe6'}
        if project:
            data = ProjectSerializer(project, network=network).data
        return Response({"eventType": "New Project", "object": data, "network": network_uid}, status=status.HTTP_201_CREATED)