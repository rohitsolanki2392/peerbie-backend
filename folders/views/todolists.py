import logging
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
import pytz

# import ast
from datetime import datetime, timedelta, date
from itertools import chain
from django.utils.translation import ugettext as _
from django.conf import settings
from django.utils import timezone

from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from ..models import ToDoList, Folder
from ..forms import FolderForm
from ..serializers import ToDoListSerializer, UserToDoListSerializer

from notifications.models import InAppNotificationType, InAppNotifications
from networks.models import Member, Network, Channel, ChannelMember, UserActivityLog
from posts.models import Post
from utils.views.branchio import generate_branch_io_share_url

# from utils.helpers import get_privacy_filtered_results
from issues.models import ToDo
from generic.models import Section, SectionAttachments
from users.models import Profile
from networks.serializers import MemberBaseSerializer
from issues.serializers import ToDoSerializer


loger = logging.getLogger("commands")

WEBUSERNAME = settings.WEBUSERNAME

web_user = User.objects.get(username=WEBUSERNAME)


# class ArchivedToDoListListView(BaseView):
#     """
#     Lists all the todolists.

#     url: alpha/networks/<network_uid>/todolists/

#     form: folders.forms.FolderForm

#     """

#     serializer_class = FolderSerializer

#     def get(self, request, network_uid):
#         collaboration = self.request.GET.get('collaboration', None)
#         if not self.user.is_authenticated:
#             raise ErrorPermissions()
#         network = get_object_or_404(Network, pk=network_uid)

#         member = Member.objects.filter(user=self.user, network=network).first()
#         if not member:
#             raise ErrorPermissions()

#         todolists = ToDoList.archived_objects.filter(network=network)
#         author_todolists = todolists.filter(user=self.user, network=network)
#         queryset = todolists.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
#         queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)
#         # Fulltext filter
#         params = self.request.GET

#         channel_uid = params.get("channel", None)
#         collaboration = params.get('collaboration', None)

#         queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
#         queryset = author_todolists | queryset
#         if 'role' in params:
#             search_pattern = '"role": "%s"' % (params['role'])
#             queryset = queryset.filter(content_privacy__icontains=search_pattern)

#         query = params.get('query', '')
#         if query:
#             queryset = queryset.filter(
#                 Q(name__icontains=query) |
#                 Q(user__first_name__icontains=query) |
#                 Q(user__last_name__icontains=query) |
#                 Q(content_privacy__icontains=query)

#             )
#         if collaboration:
#             collaboration = True if collaboration == 'true' else False
#             queryset = queryset.filter(collaboration=collaboration)
#         queryset = queryset.select_related('user', 'user__profile', 'user__profile__image', 'network').distinct()
#         queryset = queryset.annotate_for_user(self.user).with_post()

#         return self.paginate(queryset.order_by('repeat_cycle', '-open_count'))


class ToDoListListView(BaseView):
    """
    Lists all the todolists.

    url: alpha/networks/<network_uid>/todolists/

    form: folders.forms.FolderForm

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
            "name": "collaboration",
            "required": False,
            "description": "Collaboration",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "archived",
            "required": False,
            "description": "Archived",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "status_post",
            "required": False,
            "description": "Status Post",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "network",
            "required": True,
            "description": "Network",
            "schema": coreschema.String(),
        },
    ]
    for f in FolderForm().fields:
        fields.append(
            {
                "name": f,
                "required": FolderForm().fields[f].required,
                "description": FolderForm().fields[f].help_text,
                "schema": coreschema.String(),
            }
        )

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

    serializer_class = ToDoListSerializer

    def check_todolist_credentials(self, todolist):

        if todolist.user == self.user:
            return True

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        if todolist.channel and self.user == todolist.channel.moderator:
            return True

        # If the request is from web for preview the content then allow
        if web_user == self.user:
            return True

        # May need a work around here
        # if not todolist.collaboration and todolist.user != self.user:
        #     raise ErrorCredentials()
        if todolist.collaboration:
            if todolist.custom_privacy and self.user.id not in todolist.custom_privacy:
                raise ErrorCredentials()
            if todolist.network_id and todolist.content_privacy:

                if todolist.archived:
                    todolists = ToDoList.archived_objects
                else:
                    todolists = ToDoList.active_objects

                todolists = todolists.filter(uid=todolist.uid)
                network = todolist.network_id

                member = None
                if self.member:
                    member = self.member
                else:
                    member = (
                        Member.objects.filter(user=self.user, network__uid=network)
                        .select_related("network", "user")
                        .first()
                    )
                    self.member = member
                if not member:
                    raise ErrorCredentials()

                if member.content_privacy_conditions:
                    todolists = (
                        todolists.filter(
                            Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                            | member.content_privacy_conditions
                            | Q(custom_privacy__icontains=member.user_id)
                        )
                        .filter(uid=todolist.uid)
                        .exists()
                    )

                    if not todolists:
                        raise ErrorCredentials()

        return True

    def get(self, request, network_uid):
        collaboration = self.request.GET.get("collaboration", None)
        archived = request.GET.get("archived", False)

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)

        member = None
        if self.member:
            member = self.member
        else:
            member = (
                Member.objects.filter(user=self.user, network=network)
                .select_related("network", "user")
                .first()
            )
            self.member = member

        if not member:
            raise ErrorCredentials()

        if archived:
            queryset = ToDoList.archived_objects.filter(
                network=network, visible_users__contains=[self.user.id]
            )
        else:
            queryset = ToDoList.active_objects.filter(
                network=network, visible_users__contains=[self.user.id]
            )

        queryset = queryset.filter(Q(user=self.user) | Q(visible=True))
        # Fulltext filter
        params = self.request.GET

        collaboration = params.get("collaboration", None)

        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get("query", "")
        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
                | Q(content_privacy__icontains=query)
            )
        if collaboration:
            collaboration = True if collaboration == "true" else False
            queryset = queryset.filter(collaboration=collaboration)
        queryset = queryset.select_related(
            "user", "user__profile", "user__profile__image"
        ).distinct()
        queryset = queryset.annotate_for_user(self.user).with_post()

        return self.paginate(queryset.order_by("repeat_cycle", "-open_count"))

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if self.user.is_authenticated:
            data = self.data.copy()
            custom_privacy = data.get("custom_privacy", None)
            content_privacy = data.get("content_privacy", None)

            channel = data.get("channel", None)

            if channel:
                if not Channel.objects.filter(uid=channel).exists():
                    raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
                else:
                    channel = Channel.objects.get(uid=channel)
                    if not channel.network == network:
                        raise ErrorCredentials()
                if not Member.objects.filter(
                    Q(network=network, user=self.user, state=Member.States.Active.value)
                    & Q(expires__isnull=True)
                    | Q(expires__gt=datetime.utcnow())
                ).exists():
                    raise ErrorPermissions()

                if not ChannelMember.objects.filter(
                    channel=channel,
                    member__user=self.user,
                    state=ChannelMember.States.Active.value,
                ).exists():
                    raise ErrorPermissions()

            collaboration = data.get("collaboration", True)
            status_post = data.get("status_post", False)
            if collaboration in ["True", "true", True, 1, "1"]:
                collaboration = True
            elif collaboration in ["False", "false", False, 0, "0"]:
                collaboration = False
            data["collaboration"] = collaboration
            archived = data.get("archived", False)
            name = data.get("name")
            if ToDoList.objects.filter(name=name, network=network).exists():
                raise ErrorBadRequest(_("ToDoList with same name exists"))
            if archived in ["True", "true", True, 1, "1"]:
                archived = True
            else:
                archived = False
            if status_post in ["True", "true", True, 1, "1"]:
                status_post = True
            else:
                status_post = False
            data["archived"] = archived
            data["status_post"] = status_post
            form = FolderForm(data)

            if form.is_valid():
                todolist = form.save()
                todolist.network = network
                todolist.user = self.user
                todolist.issue_collection = True
                todolist.collection_type = Folder.CollectionTypes.TODOLIST.value
                if channel:
                    todolist.channel = channel

                todolist.custom_privacy = custom_privacy
                todolist.content_privacy = content_privacy
                todolist.save()
                if todolist.visible:
                    inappnotification_type = InAppNotificationType.objects.get(
                        slug="new-todolist"
                    )
                    todolist.create_inappnotifications(
                        self.user, inappnotification_type
                    )
                Post.create_todolist_post(todolist)
                todolist.share_url = generate_branch_io_share_url(todolist)
                todolist.save()
                if todolist.archived:
                    todolist = ToDoList.archived_objects.filter(
                        uid=todolist.uid
                    ).annotate_for_user(self.user)[0]
                else:
                    todolist = ToDoList.active_objects.filter(
                        uid=todolist.uid
                    ).annotate_for_user(self.user)[0]
                serializer = ToDoListSerializer(instance=todolist, user=self.user)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class ToDoListDetailView(ToDoListListView):
    """
    Provides the detail of todolist.

    url: alpha/todolists/<todolist_uid>/

    form: todolists.forms.FolderForm

    """

    serializer_class = ToDoListSerializer

    def check_resource_ownership(self, todolist):
        """Makes sure the current user has access to the resource."""

        if not self.user.is_authenticated:
            raise ErrorCredentials()
        if todolist.network.admin == self.user:
            return True

        if self.user == todolist.user:
            return True

        if (
            self.user != todolist.user
            or not Member.objects.filter(
                network=todolist.network, type=Member.Types.Admin.value, user=self.user
            ).exists()
        ):
            raise ErrorPermissions()

        return

    def check_todolist_credentials(self, todolist):

        if todolist.user == self.user:
            return True

        if not self.user.is_authenticated:
            raise ErrorCredentials()

        # If the request is from web for preview the content then allow
        if web_user == self.user:
            return True

        # May need a work around here
        # if not todolist.collaboration and todolist.user != self.user:
        #     raise ErrorCredentials()
        if todolist.collaboration:
            if todolist.custom_privacy and self.user.id not in todolist.custom_privacy:
                raise ErrorCredentials()
            if todolist.network_id and todolist.content_privacy:
                if todolist.archived:
                    todolists = ToDoList.archived_objects
                else:
                    todolists = ToDoList.active_objects
                todolists = todolists.filter(uid=todolist.uid)
                network = todolist.network_id

                member = None
                if self.member:
                    member = self.member
                else:
                    member = (
                        Member.objects.filter(user=self.user, network__uid=network)
                        .select_related("user", "network")
                        .first()
                    )
                    self.member = member

                if not member:
                    raise ErrorCredentials()

                if member.content_privacy_conditions:
                    todolists = (
                        todolists.filter(
                            Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                            | member.content_privacy_conditions
                            | Q(custom_privacy__icontains=member.user_id)
                        )
                        .filter(uid=todolist.uid)
                        .exists()
                    )

                    if not todolists:
                        raise ErrorCredentials()

        return True

    def get(self, request, todolist_uid):
        todolists = ToDoList.objects.select_related(
            "user", "user__profile", "user__profile__image"
        )

        todolist = get_object_or_404(todolists, pk=todolist_uid)
        member = None
        if not self.check_todolist_credentials(todolist):
            raise ErrorCredentials()

        queryset = todolists.filter(
            uid=todolist_uid, visible_users__contains=[self.user.id]
        ).annotate_for_user(self.user)
        if todolist.user != self.user:

            if self.member:
                member = self.member

            if (
                todolist.network_id
                and Member.objects.filter(
                    network__uid=todolist.network_id, user=self.user
                ).exists()
            ):
                member = (
                    Member.objects.filter(
                        network__uid=todolist.network_id, user=self.user
                    )
                    .select_related("user", "network")
                    .first()
                )
                self.member = member

            # if member:
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)

        todolist = queryset.first()

        if not todolist:
            raise ErrorPermissions()

        data = ToDoListSerializer(
            instance=todolist, user=self.user, network=todolist.network
        ).data
        data["active_members"] = todolist.active_members
        data["total_members"] = todolist.total_members
        return Response(data, status=status.HTTP_200_OK)

    def put(self, request, todolist_uid):

        archived = request.GET.get("archived", False)
        todolists = ToDoList.objects

        todolist = get_object_or_404(todolists, pk=todolist_uid)
        # if not self.check_todolist_credentials(todolist):
        #     raise ErrorPermissions()

        self.check_resource_ownership(todolist)
        data = self.data.copy()

        channel = data.get("channel", None)
        network = todolist.network
        if channel:
            if not Channel.objects.filter(uid=channel).exists():
                raise ErrorBadRequest("'%s' is not a valid sub network" % channel)
            else:
                channel = Channel.objects.get(uid=channel)
                if not channel.network == network:
                    raise ErrorCredentials()
            if not Member.objects.filter(
                Q(network=network, user=self.user, state=Member.States.Active.value)
                & Q(expires__isnull=True)
                | Q(expires__gt=datetime.utcnow())
            ).exists():
                raise ErrorPermissions()

            if not ChannelMember.objects.filter(
                channel=channel,
                member__user=self.user,
                state=ChannelMember.States.Active.value,
            ).exists():
                raise ErrorPermissions()

        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        collaboration = data.get("collaboration", False)

        if collaboration in ["True", "true", True, 1, "1"]:
            collaboration = True
        elif collaboration in ["False", "false", False, 0, "0"]:
            collaboration = False
        data["collaboration"] = collaboration
        archived = data.get("archived", False)
        if archived in ["True", "true", True, 1, "1"]:
            archived = True
        else:
            archived = False
        data["archived"] = archived
        status_post = data.get("status_post", False)
        if status_post in ["True", "true", True, 1, "1"]:
            status_post = True
        else:
            status_post = False
        data["status_post"] = status_post

        form = FolderForm(data, instance=todolist)
        if form.is_valid():
            todolist = form.save()
            todolist.content_privacy = content_privacy
            todolist.custom_privacy = custom_privacy
            todolist.collaboration = collaboration
            if channel:
                todolist.channel = channel
            else:
                todolist.channel = None
            todolist.save()
            todolist.delete_from_cache()
            if todolist.archived:
                Post.objects.filter(folder=todolist).update(
                    state=Post.States.ARCHIVED.value
                )
            else:
                Post.objects.filter(folder=todolist).update(
                    state=Post.States.ACTIVE.value
                )
            post = todolist.post
            if status_post:
                Post.create_todolist_post(todolist)
            if post:
                post.summarized["todolist"] = post.get_todolist
                post.save()
            todolist = todolists.filter(uid=todolist_uid).annotate_for_user(self.user)[
                0
            ]
            serializer = ToDoListSerializer(instance=todolist, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def delete(self, request, todolist_uid):
        todolists = ToDoList.objects

        todolist = get_object_or_404(todolists, pk=todolist_uid)
        if not self.check_todolist_credentials(todolist):
            raise ErrorPermissions()
        todolist.delete()
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(todolist),
            content_uid=todolist.uid,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ToDoListForUserListView(BaseView):
    """
    Lists all the todolists associated with the user.

    url: alpha/users/<username>/todolist/

    form: folders.forms.FolderForm

    """

    fields = [
        {
            "name": "follow",
            "required": True,
            "description": "Follow",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "archived",
            "required": False,
            "description": "Archived",
            "schema": coreschema.Boolean(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    serializer_class = UserToDoListSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile.objects.only("id", "uid"), uid=username)
        user = profile.user
        archived = request.GET.get("archived", False)
        if archived:
            todolists = ToDoList.archived_objects
        else:
            todolists = ToDoList.active_objects
        network = request.GET.get("network", None)
        collaboration = request.GET.get("collaboration", None)
        if network:
            try:
                network = get_object_or_404(Network, uid=network)
            except:
                raise ErrorBadRequest("Invalid network uid")
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest("network should be included")
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()

        queryset = todolists.filter(
            network=network,
            issue_collection=True,
            visible_users__contains=[self.user.id],
            visible=True,
        )
        queryset = queryset.exclude(~Q(user=user)) | queryset.filter(
            ~Q(user=user)
        ).filter(visible=True, collaboration=True)
        # author_todolists = todolists.filter(user=user, issue_collection=True)
        # queryset = todolists.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
        # queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)
        # Fulltext filter
        # queryset = queryset.filter(visible=True)
        params = self.request.GET

        # channel_uid = params.get("channel", None)

        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        query = params.get("query", "")
        channel = params.get("channel", None)
        if query:
            queryset = queryset.filter(name__icontains=query)
        if collaboration:
            collaboration = True if collaboration == "true" else False
            queryset = queryset.filter(collaboration=collaboration)
        if channel and Channel.objects.filter(uid=channel).exists():
            queryset = queryset.filter(channel_id=channel)
        queryset = queryset.select_related(
            "user", "user__profile", "user__profile__image", "network"
        ).distinct()
        queryset = queryset.annotate_for_user(self.user).with_post()

        return self.paginate(queryset.order_by("repeat_cycle", "-open_count"))

    def post(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        todolist = self.data.get("todolist")
        follow = self.data.get("follow", True)
        if follow in ["True", "true", True, 1, "1"]:
            follow = True
        elif follow in ["False", "false", False, 0, "0"]:
            follow = False
        archived = request.GET.get("archived", False)
        if archived:
            todolists = ToDoList.archived_objects
        else:
            todolists = ToDoList.active_objects

        todolist = get_object_or_404(todolists, pk=todolist)
        if follow and user not in todolist.following_users.all():
            todolist.following_users.add(user)
        elif not follow and user in todolist.following_users.all():
            todolist.following_users.remove(user)
        todolist = todolists.filter(uid=todolist.uid).annotate_for_user(self.user)[0]

        serializer = ToDoListSerializer(instance=todolist, user=self.user)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ToDoListCountsForUserListView(BaseView):
    """
    Lists all the todolists associated with the user.

    url: alpha/users/<username>/todolist/

    form: folders.forms.FolderForm

    """

    serializer_class = ToDoListSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        archived = request.GET.get("archived", False)
        if archived:
            todolists = ToDoList.archived_objects
        else:
            todolists = ToDoList.active_objects

        todolists = todolists.filter(issue_collection=True)
        author_todolists = todolists.filter(user=user, issue_collection=True)
        queryset = todolists.filter(
            Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True)
        )
        queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)
        # Fulltext filter
        params = self.request.GET

        # channel_uid = params.get("channel", None)
        network = params.get("network", None)
        # collaboration = params.get('collaboration', None)
        if network:
            try:
                network = get_object_or_404(Network, uid=network)
            except:
                raise ErrorBadRequest("Invalid network uid")
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest("network should be included")
        queryset = todolists.filter(network=network, visible_users__contains=[self.user.id])
        # author_todolists = author_todolists.filter(network=network)
        queryset = queryset.exclude(~Q(user=user)) | queryset.filter(
            ~Q(user=user)
        ).filter(visible=True, collaboration=True)
        member = Member.objects.filter(user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()
        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        queryset = author_todolists | queryset

        queryset = queryset.distinct()

        user_now = timezone.now()
        user_today = user_now.date()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_now = timezone.now().astimezone(user_tz)
                user_today = user_now.date()
            except pytz.UnknownTimeZoneError:
                pass

        three_months = user_now - timedelta(days=90)
        todo_queryset = ToDo.objects.filter(network=network, created__gte=three_months)
        sub_tasks = ToDo.sub_tasks.filter(
            assignee=self.user, network=network, created__gte=three_months
        )
        parent_uids = sub_tasks.values_list("content_uid", flat=True)
        uids = chain(parent_uids, todo_queryset.values_list("uid", flat=True))
        sub_tasks = ToDo.objects.filter(network=network, uid__in=uids)
        todo_queryset = todo_queryset | sub_tasks

        todo_queryset = todo_queryset.filter(
            Q(folder__archived=archived)
            | Q(folder__in=queryset)
            | Q(folder__isnull=True)
        )

        user_todos = todo_queryset.filter(
            Q(user=self.user) | Q(assignee=self.user)
        ).exclude(~Q(assignee=self.user) & Q(assignee__isnull=False))

        total_open_todos = todo_queryset.filter(
            status__in=[
                ToDo.Status.OPEN.value,
                ToDo.Status.IN_PROGRESS.value,
                ToDo.Status.PAUSED.value,
            ]
        ).count()
        user_open_todos = user_todos.filter(
            status__in=[
                ToDo.Status.OPEN.value,
                ToDo.Status.IN_PROGRESS.value,
                ToDo.Status.PAUSED.value,
            ]
        ).count()
        user_closed_todos = user_todos.filter(status=ToDo.Status.CLOSED.value).count()
        total_closed_todos = todo_queryset.filter(
            status=ToDo.Status.CLOSED.value
        ).count()
        today_open_todos = todo_queryset.filter(
            status__in=[
                ToDo.Status.OPEN.value,
                ToDo.Status.IN_PROGRESS.value,
                ToDo.Status.PAUSED.value,
            ],
            created__date=user_today,
        ).count()
        today_closed_todos = todo_queryset.filter(
            status=ToDo.Status.CLOSED.value, closed_date__date=user_today
        ).count()
        today_user_open_todos = user_todos.filter(
            status__in=[
                ToDo.Status.OPEN.value,
                ToDo.Status.IN_PROGRESS.value,
                ToDo.Status.PAUSED.value,
            ],
            created__date=user_today,
        ).count()
        today_user_closed_todos = user_todos.filter(
            status=ToDo.Status.CLOSED.value, closed_date__date=user_today
        ).count()

        data = {
            "totalOpenTodos": total_open_todos,
            "userOpenTodos": user_open_todos,
            "userClosedTodos": user_closed_todos,
            "totalClosedTodos": total_closed_todos,
            "todayOpenTodos": today_open_todos,
            "todayClosedTodos": today_closed_todos,
            "todayUserOpenTodos": today_user_open_todos,
            "todayUserClosedTodos": today_user_closed_todos,
        }
        return Response(data, status=status.HTTP_200_OK)


class ToDoListForUserListCountView(BaseView):
    """
    Lists all the todolists associated with the user.

    url: alpha/networks/<network_uid>/todolists_counts/

    form: folders.forms.FolderForm

    """

    serializer_class = ToDoListSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)

        member = Member.objects.filter(user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()

        network = get_object_or_404(Network, uid=network_uid)

        queryset = ToDoList.archived_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )

        # author_todolists = todolists.filter(user=self.user, network=network)
        # queryset = todolists.filter(Q(custom_privacy__icontains=self.user.id) | Q(custom_privacy__isnull=True))
        queryset = queryset.filter(user=self.user) | queryset.filter(visible=True)

        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid=None)
        # queryset = author_todolists | queryset
        data = {"archived_counts": queryset.count()}
        return Response(data, status=status.HTTP_200_OK)


class SectionToDoListView(BaseView):

    serializer_class = ToDoListSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        queryset = [
            i.todolist
            for i in SectionAttachments.objects.filter(section=section).order_by(
                "order"
            )
            if i.todolist
        ]
        return self.paginate(queryset)


class ToDoListBaseListView(BaseView):
    def get(self, request, network_uid):
        if self.user.is_authenticated:
            network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)
            if Member.objects.filter(user=self.user, network=network).exists():
                queryset = ToDoList.active_objects.filter(
                    network=network, visible_users__contains=[self.user.id]
                )

                queryset = queryset.filter(Q(user=self.user) | Q(visible=True))
                return Response(
                    [
                        {"id": todolist.uid, "name": todolist.name}
                        for todolist in queryset
                    ],
                    status=status.HTTP_200_OK,
                )

        return Response({}, status=status.HTTP_200_OK)


class ToDoListMembersListView(ToDoListDetailView):

    serializer_class = MemberBaseSerializer

    def get(self, request, todolist_uid):
        todo_lists = ToDoList.objects.select_related(
            "user", "user__profile", "user__profile__image"
        )
        todolist = get_object_or_404(todo_lists, pk=todolist_uid)
        if not self.check_todolist_credentials(todolist):
            raise ErrorCredentials()
        queryset = todo_lists.filter(
            uid=todolist_uid, visible_users__contains=[self.user.id]
        ).annotate_for_user(self.user)
        todolist = queryset.first()
        if not todolist:
            raise ErrorPermissions()

        queryset = Member.objects.filter(
            user_id__in=todolist.visible_users, network=todolist.network
        )
        return self.paginate(queryset)


class ToDoListMembersTasksView(ToDoListDetailView):
    serializer_class = ToDoSerializer

    def get(self, request, todolist_uid):
        todo_lists = ToDoList.objects.select_related(
            "user", "user__profile", "user__profile__image"
        )
        todolist = get_object_or_404(todo_lists, pk=todolist_uid)
        if not self.check_todolist_credentials(todolist):
            raise ErrorCredentials()
        queryset = todo_lists.filter(
            uid=todolist_uid, visible_users__contains=[self.user.id]
        ).annotate_for_user(self.user)
        todolist = queryset.first()
        if not todolist:
            raise ErrorPermissions()

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        activities = UserActivityLog.objects.filter(
            post__uid=todolist.post_uid,
            start_time__date=todolist.get_last_post_created.date()
            if todolist.get_last_post_created
            else user_today,
            network=todolist.network,
        )

        tasks_uids = []
        for item in activities:
            todo = (
                ToDo.objects.filter(
                    user=item.member.user,
                    folder=todolist,
                    status__in=[
                        ToDo.Status.IN_PROGRESS.value,
                        ToDo.Status.CLOSED.value,
                        ToDo.Status.PAUSED.value,
                    ],
                )
                .filter(
                    Q(in_progress_date__date=user_today)
                    | Q(closed_date__date=user_today)
                    | Q(created__date=user_today)
                )
                .order_by("-modified")
                .first()
            )
            if todo:
                tasks_uids.append(todo.uid)
        queryset = ToDo.objects.filter(uid__in=tasks_uids)
        return self.paginate(queryset)