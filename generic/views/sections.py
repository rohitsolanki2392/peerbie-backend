import ast
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.shortcuts import get_object_or_404
from django.template.defaultfilters import slugify

from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView

from api.exceptions import ErrorPermissions, ErrorBadRequest
from ..models import Section, SectionAttachments

# from payments.models import Reward, RewardTrigger
from ..serializers import SectionSerializer
from networks.models import Network, Member
from issues.models import ToDo, Project
from folders.models import ToDoList


class SectionsListView(BaseView):
    """
    Lists all the sections of the user.


    url: alpha/sections/
    """

    fields = [
        {
            "name": "order",
            "required": False,
            "description": "Order",
            "schema": coreschema.Integer(),
        },
        {
            "name": "project",
            "required": False,
            "description": "Project",
            "schema": coreschema.String(),
        },
        {
            "name": "todo",
            "required": False,
            "description": "To Do Uid",
            "schema": coreschema.String(),
        },
        {
            "name": "name",
            "required": True,
            "description": "Name",
            "schema": coreschema.String(),
        },
        {
            "name": "network",
            "required": True,
            "description": "Network",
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

    serializer_class = SectionSerializer

    def get(self, request):

        queryset = Section.objects.filter(user=self.user)
        return self.paginate(queryset.order_by("order"))

    def post(self, request):
        data = self.data
        name = data.get("name")

        network = data.get("network")
        todo_uid = data.get("todo", None)
        project_uid = data.get("project", None)
        order = data.get("order")

        if not network:
            raise ErrorBadRequest("network is required")
        if not name:
            raise ErrorBadRequest("name is required")
        if network and not Network.objects.filter(uid=network).exists():
            raise ErrorBadRequest("Invalid network")
        if len(name) >= 200:
            raise ErrorBadRequest("name cannot be greater than 200 characters")
        network = Network.objects.get(uid=network)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        slug = slugify(name)
        # if Section.objects.filter(slug=slug, network=network, user=self.user).exists():
        #     raise ErrorBadRequest('Section with same name already exists for user')
        section = Section(user=self.user, name=name, slug=slug, network=network)
        if todo_uid and ToDo.all_objects.filter(uid=todo_uid).exists():
            # todo_uids = [i.strip() for i in todo_uids.split(',')]
            todo = ToDo.all_objects.filter(uid=todo_uid).first()
            section.todo = todo
            todo.delete_from_cache()
        if project_uid:
            # project_uids = [i.strip() for i in project_uids.split(',')]
            project = Project.objects.filter(uid=project_uid).first()
            section.project = project
            project.reset_counts
            project.save()
            project.delete_from_cache()
        if order:
            section.order = int(order)

        section.save()
        serializer = SectionSerializer(
            instance=section, network=self.network, user=self.user
        )
        return Response(serializer.data)


class SectionDetailView(BaseView):
    """
    Endpoint to get the details of invitation and to delete the invitation

    url: alpha/sections/<section_uid>/
    """

    fields = [
        {
            "name": "contents",
            "required": False,
            "description": "contents Eg: [{'content_type': 'todo|project|todolist', 'content_uid': 'uid', 'order': 'order }]",
            "schema": coreschema.Array(),
        },
        {
            "name": "project",
            "required": False,
            "description": "Project",
            "schema": coreschema.String(),
        },
        {
            "name": "todo",
            "required": False,
            "description": "To Do Uid",
            "schema": coreschema.String(),
        },
        {
            "name": "name",
            "required": True,
            "description": "Name",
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

    serializer_class = SectionSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)

        serializer = SectionSerializer(
            instance=section, network=self.network, user=self.user
        )
        return Response(serializer.data)

    def put(self, request, section_uid):
        data = self.data
        section = get_object_or_404(Section, pk=section_uid)
        contents = data.get("contents", "{}")
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest("Invalid contents")
        name = data.get("name")
        slug = slugify(name)
        todo_uid = data.get("todo", None)
        project_uid = data.get("project", None)

        # if Section.objects.filter(slug=slug, network=section.network, user=self.user).exists():
        #     raise ErrorBadRequest('Section with same name already exists for user')
        if name:
            section.name = name
            section.slug = slug
        if todo_uid and ToDo.all_objects.filter(uid=todo_uid).exists():
            # todo_uids = [i.strip() for i in todo_uids.split(',')]
            todo = ToDo.all_objects.filter(uid=todo_uid).first()
            section.todo = todo
            todo.delete_from_cache()
        if project_uid:
            # project_uids = [i.strip() for i in project_uids.split(',')]
            project = Project.objects.filter(uid=project_uid).first()
            section.project = project
            section.save()
            project.reset_counts
            project.save()
            project.delete_from_cache()

        if contents:
            if "update" not in data:
                SectionAttachments.objects.filter(section=section).delete()
            for item in contents:
                if (
                    item["content_type"] == "todo"
                    and ToDo.all_objects.filter(uid=item["content_uid"]).exists()
                ):
                    todo = ToDo.all_objects.get(uid=item["content_uid"])
                    attachment = SectionAttachments(
                        network=section.network,
                        section=section,
                        todo=todo,
                        order=int(item["order"]),
                    )
                    attachment.save()

                if (
                    item["content_type"] == "project"
                    and Project.objects.filter(uid=item["content_uid"]).exists()
                ):
                    project = Project.objects.get(uid=item["content_uid"])
                    attachment = SectionAttachments(
                        network=section.network,
                        section=section,
                        project=project,
                        order=int(item["order"]),
                    )
                    attachment.save()
                    project.reset_counts
                    project.save()
                    project.delete_from_cache()
                if (
                    item["content_type"] == "todolist"
                    and ToDoList.objects.filter(uid=item["content_uid"]).exists()
                ):
                    todolist = ToDoList.objects.get(uid=item["content_uid"])
                    attachment = SectionAttachments(
                        network=section.network,
                        section=section,
                        todolist=todolist,
                        order=int(item["order"]),
                    )
                    attachment.save()

        section.save()
        section.delete_from_cache()
        if section.todo:
            section.todo.delete_from_cache()
        if section.project:
            section.project.delete_from_cache()
        serializer = SectionSerializer(
            instance=section, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, section_uid):

        section = get_object_or_404(Section, pk=section_uid)
        if section.todo:
            section.todo.delete_from_cache()
        if section.project:
            section.project.delete_from_cache()
        params = self.request.GET
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if "delete_all" in params:
            for sa in SectionAttachments.objects.filter(section=section):
                if sa.project:
                    sa.project.delete()
                if sa.todolist:
                    sa.todolist.delete()
                if sa.todo:
                    sa.todo.delete()
                sa.delete()
        section.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ToDoSectionListView(BaseView):

    serializer_class = SectionSerializer

    def get(self, request, todo_uid):
        todo = get_object_or_404(ToDo, pk=todo_uid)
        queryset = Section.objects.filter(todo=todo).order_by("order")
        # serializer = SectionSerializer(queryset, many=True, network=self.network, user=self.user)
        return self.paginate(queryset)


class SectionContentDetailView(BaseView):
    fields = [
        {
            "name": "uid",
            "required": False,
            "description": "Section Uid",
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

    def put(self, request, section_uid, content_type, content_uid):
        data = self.data.copy()
        section = get_object_or_404(Section, pk=section_uid)
        new_section_uid = data.get("uid")
        if not new_section_uid:
            raise ErrorBadRequest("uid needs to be passed")
        if new_section_uid and not Section.objects.filter(uid=new_section_uid).exists():
            raise ErrorBadRequest("Invalid uid")
        new_section = Section.objects.get(uid=new_section_uid)

        if content_type == "todo" and ToDo.all_objects.filter(uid=content_uid).exists():
            SectionAttachments.objects.filter(
                section=section, todo=ToDo.all_objects.get(uid=content_uid)
            ).update(section=new_section)
        if (
            content_type == "project"
            and Project.objects.filter(uid=content_uid).exists()
        ):
            project = Project.objects.get(uid=content_uid)
            SectionAttachments.objects.filter(section=section, project=project).update(
                section=new_section
            )
            project.reset_counts
            project.save()
            project.delete_from_cache()
        if (
            content_type == "todolist"
            and ToDoList.objects.filter(uid=content_uid).exists()
        ):
            SectionAttachments.objects.filter(
                section=section, todolist=ToDoList.objects.get(uid=content_uid)
            ).update(section=new_section)

        return Response(status=status.HTTP_200_OK)

    def delete(self, request, section_uid, content_type, content_uid):

        section = get_object_or_404(Section, pk=section_uid)
        if section.todo:
            section.todo.delete_from_cache()
        if section.project:
            section.project.delete_from_cache()
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if content_type == "todo" and ToDo.all_objects.filter(uid=content_uid).exists():
            SectionAttachments.objects.filter(
                section=section, todo=ToDo.all_objects.get(uid=content_uid)
            ).delete()
        if (
            content_type == "project"
            and Project.objects.filter(uid=content_uid).exists()
        ):

            SectionAttachments.objects.filter(
                section=section, project=Project.objects.get(uid=content_uid)
            ).delete()
            project = Project.objects.get(uid=content_uid)
            project.reset_counts
            project.save()
            project.delete_from_cache()
        if (
            content_type == "todolist"
            and ToDoList.objects.filter(uid=content_uid).exists()
        ):
            SectionAttachments.objects.filter(
                section=section, todolist=ToDoList.objects.get(uid=content_uid)
            ).delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


class SectionsOrderView(BaseView):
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

    def post(self, request):
        data = self.data.copy()
        contents = data.get("contents", "{}")
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest("Invalid contents")
        if contents:
            for item in contents:
                if Section.objects.filter(uid=item["uid"]).exists():
                    section = Section.objects.get(uid=item["uid"])
                    section.order = int(item["order"])
                    if section.todo:
                        section.todo.delete_from_cache()
                    if section.project:
                        section.project.delete_from_cache()
                    section.save()
        return Response(status=status.HTTP_200_OK)


class SectionAttachmentsReorderView(BaseView):
    def post(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        target_task_id = self.data.get("target_task_id")
        source_task_id = self.data.get("source_task_id")
        target_task = SectionAttachments.objects.filter(
            section=section, todo_uid=target_task_id
        ).first()
        source_task = SectionAttachments.objects.filter(
            section=section, todo_uid=source_task_id
        ).first()
        replace_order = source_task.order
        increment = False
        if target_task.order < source_task.order:
            from_order = target_task.order
            to_order = source_task.order
        else:
            increment = True
            from_order = source_task.order
            to_order = target_task.order

        for task in SectionAttachments.objects.filter(
            section=section, order__gte=from_order, order__lte=to_order
        ):
            if increment:
                task.order += 1
            else:
                task.order -= 1
            task.save()
        target_task.order = replace_order
        target_task.save()
        return Response(status=status.HTTP_200_OK)
