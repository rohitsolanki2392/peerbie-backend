import logging
import ast
import requests

# import operator
# import math
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
from functools import reduce
from itertools import chain

from datetime import datetime, timedelta, date
import dateutil.parser as dparser
from django.db.models.functions.datetime import TruncDay
from django.db.models import DateField, F, Value, Q
from dateutil.relativedelta import relativedelta
from django.db.models.aggregates import Count
from rest_framework.permissions import AllowAny
# from decimal import Decimal

# from dateutil.relativedelta import relativedelta
# from dateutil.rrule import DAILY, rrule, MO, TU, WE, TH, FR
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType

# from django.contrib.gis.geos import Point

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import (
    ErrorPermissions,
    ErrorBadRequest,
    ErrorCredentials,
    ErrorContentArchived,
    ErrorNotFound,
)
from api.views import BaseView

from posts.models import Post
from generic.models import Reminder, Section, SectionAttachments
from ..models import ToDo, Attachment, Project, Customer, Issue
from ..forms import ToDoForm
from ..serializers import ToDoSerializer

# from users.models import ContactInformation, Tag
from notifications.models import InAppNotificationType
from networks.models import Network, Member, Channel
from network_settings.models import Location as NetworkLocation
from folders.models import ToDoList, FolderContents

# from users.models import ActivityLog
from hashtags.models import HashTag

# from questions.models import Choice
from utils.views.branchio import generate_branch_io_share_url
from users.models import Profile
from utils.helpers import validate_assign_reward
from issues.tasks import update_todo_relations, send_project_update

loger = logging.getLogger("todo")


class ToDoListView(BaseView):
    """
    Lists all the todos.

    type -- Filter todos by type slug.
    query -- Filter todos matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/todolists/<todolist_uid>/todos/

    form: todos.forms.ToDoForm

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
            "name": "number_of_opens",
            "required": False,
            "description": "Number of Opens",
            "schema": coreschema.String(),
        },
        {
            "name": "mentioned_users",
            "required": False,
            "description": "Mentioned Users",
            "schema": coreschema.String(),
        },
        {
            "name": "hashtags",
            "required": False,
            "description": "Hash tags",
            "schema": coreschema.String(),
        },
        {
            "name": "closed_date",
            "required": False,
            "description": "Closed Date",
            "schema": coreschema.String(),
        },
        {
            "name": "products",
            "required": True,
            "description": "Products",
            "schema": coreschema.String(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "parent_content_type",
            "required": False,
            "description": "Parent Content Type",
            "schema": coreschema.String(),
        },
        {
            "name": "parent_content_uid",
            "required": False,
            "description": "Parent Content Uid",
            "schema": coreschema.String(),
        },
        {
            "name": "content_type",
            "required": False,
            "description": "Content Type",
            "schema": coreschema.String(),
        },
        {
            "name": "content_uid",
            "required": False,
            "description": "Content Uid",
            "schema": coreschema.String(),
        },
    ]
    for f in ToDoForm().fields:
        fields.append(
            {
                "name": f,
                "required": ToDoForm().fields[f].required,
                "description": ToDoForm().fields[f].help_text,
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

    serializer_class = ToDoSerializer

    def get(self, request, todolist_uid):
        archived = request.GET.get("archived", False)
        if archived:
            todolists = ToDoList.archived_objects.only("uid", "network_id")
        else:
            todolists = ToDoList.active_objects.only("uid", "network_id")

        todolist = get_object_or_404(todolists, pk=todolist_uid)
        network = todolist.network_id

        if network:
            if self.member:
                member = self.member
            elif Member.objects.filter(network__pk=network, user=self.user).exists():
                member = (
                    Member.objects.filter(network__pk=network, user=self.user)
                    .select_related("network", "user")
                    .first()
                )
                self.member = member
            else:
                raise ErrorCredentials()
            three_months = datetime.now() - timedelta(days=90)
            queryset = ToDo.objects.filter(
                folder=todolist,
                created__gte=three_months,
                network_id=network,
                visible_users__contains=[self.user.id],
            )

            projects = Project.active_objects.filter(
                network__pk=network, visible_users__contains=[self.user.id]
            )
            queryset = queryset.filter(
                Q(project__isnull=True) | Q(project__in=projects) | Q(user=self.user)
            )
        else:
            queryset = ToDo.objects.filter(
                folder=todolist, visible_users__contains=[self.user.id]
            )

        queryset = (
            self.filter_results(queryset)
            .select_related(
                "assignee", "folder", "user", "user__profile", "channel", "network"
            )
            .prefetch_related("user__profile__image", "assignee__profile__image")
        )

        queryset = queryset.annotate_for_user(self.user)

        params = self.request.GET

        if "open" in params:
            queryset = queryset.order_by("-status")
        else:
            queryset = queryset.order_by("-created")
        return self.paginate(queryset)

    def filter_results(self, queryset):
        "Apply filter to the queryset"

        # sort_order = []
        params = self.request.GET
        sorting = False
        filter_conditions = []
        assigned_conditions = []
        if params.get("type", None):
            filter_name = params.get("type", None)
            filter_conditions.append(Q(type=ToDo.Types.from_slug(filter_name)))

        # Fulltext filter
        if params.get("query", ""):
            query = params.get("query", "")

            filter_conditions.append(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(tags__name__icontains=query)
            )

        if params.get("active_filter", ""):
            filter_conditions.append(
                Q(
                    status__in=[
                        ToDo.Status.OPEN.value,
                        ToDo.Status.IN_PROGRESS.value,
                        ToDo.Status.PAUSED.value,
                    ]
                )
            )
        if params.get("assigned_to", ""):
            filter_conditions.append(
                Q(user=self.user) & ~Q(assignee=self.user) & Q(assignee__isnull=False)
            )

        channel = params.get("channel", None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))
        if "today" in params:
            filter_conditions.append(
                Q(
                    status=ToDo.Status.CLOSED.value,
                    closed_date__date=datetime.now().date(),
                )
            )
        if "past" in params:
            today = date.today()
            filter_conditions.append(
                Q(status=ToDo.Status.OPEN.value) & Q(to_time__date__lt=today)
            )
        if "upcoming" in params:
            today = date.today()
            filter_conditions.append(
                Q(status=ToDo.Status.OPEN.value) & Q(to_time__date__gt=today)
            )

        if "open" in params:
            filter_conditions.append(
                Q(status=ToDo.Status.OPEN.value)
                | Q(status=ToDo.Status.IN_PROGRESS.value)
                | Q(status=ToDo.Status.PAUSED.value)
            )

        if "priority" in params:
            priority = params.get("priority")
            filter_conditions.append(Q(priority=ToDo.PriorityType.from_slug(priority)))

        if "assigned" in params:
            assigned_conditions = [Q(assignee=self.user)]
            assigned_conditions.append(Q(assignee=None, user=self.user))
            assigned_conditions = reduce(lambda a, b: a | b, assigned_conditions)

        if "closedDate" in params:
            closed_date = dparser.parse(params.get("closedDate"), fuzzy=True)
            filter_conditions.append(Q(closed_date__date=closed_date.date()))

        if "completed" in params:
            filter_conditions.append(Q(status=ToDo.Status.CLOSED.value))

        if "project" in params:
            filter_conditions.append(Q(project__slug=params.get("project")))

        if "assigned_user" in params:
            filter_conditions.append(
                Q(assignee__profile__uid=params.get("assigned_user"))
            )

        if "status" in params:
            status = params.get("status")
            filter_conditions.append(Q(status=ToDo.Status.from_slug(status)))

        if "date" in params:
            created_date = dparser.parse(params.get("date"), fuzzy=True).date()
            if assigned_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
            elif filter_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)
            queryset = (
                queryset.filter(reduced_filter_conditions)
                if filter_conditions
                else queryset
            )
            queryset = queryset.filter(
                Q(from_time__date__lte=created_date, to_time__date__gte=created_date)
                | Q(in_progress_date__date=created_date)
            )
            queryset = queryset.distinct().order_by("start_time")
            return queryset

        if "this_week" in params:
            today = date.today()
            start_date = today - timedelta(today.isoweekday())
            end_date = start_date + timedelta(days=7)
            if assigned_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
            elif filter_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)
            queryset = (
                queryset.filter(reduced_filter_conditions)
                if filter_conditions
                else queryset
            )
            queryset = queryset.filter(
                Q(from_time__date__gte=start_date, to_time__date__lte=end_date)
                | Q(in_progress_date__date__range=[start_date, end_date])
            )
            queryset = queryset.distinct().order_by("start_time")
            return queryset

        if "next_week" in params:
            today = date.today()
            start_date = today + timedelta(7 - today.isoweekday())
            end_date = start_date + timedelta(days=7)
            if assigned_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
            elif filter_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)
            queryset = (
                queryset.filter(reduced_filter_conditions)
                if filter_conditions
                else queryset
            )
            queryset = queryset.filter(
                Q(from_time__date__gte=start_date, to_time__date__lte=end_date)
                | Q(in_progress_date__date__range=[start_date, end_date])
            )
            queryset = queryset.distinct().order_by("start_time")

        if "this_month" in params:
            today = date.today()
            start_date = today.replace(day=1)
            end_date = today + relativedelta(day=1, months=+1, days=-1)
            if assigned_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
            elif filter_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)
            queryset = (
                queryset.filter(reduced_filter_conditions)
                if filter_conditions
                else queryset
            )
            queryset = queryset.filter(
                Q(from_time__date__gte=start_date, to_time__date__lte=end_date)
                | Q(in_progress_date__date__range=[start_date, end_date])
            )
            queryset = queryset.distinct().order_by("start_time")
        if "this_year" in params:
            today = date.today()
            start_date = today.replace(day=1, month=1)
            end_date = start_date + relativedelta(years=1, days=-1)
            if assigned_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
            elif filter_conditions:
                reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)

            queryset = (
                queryset.filter(reduced_filter_conditions)
                if filter_conditions
                else queryset
            )
            queryset = queryset.filter(
                Q(from_time__date__gte=start_date, to_time__date__lte=end_date)
                | Q(in_progress_date__date__range=[start_date, end_date])
            )
            queryset = queryset.distinct().order_by("start_time")

            return queryset
        if "closed" in params:
            closed = params.get("closed")
            filter_conditions.append(Q(status=ToDo.Status.CLOSED.value))
            if closed == "Today":
                filter_conditions.append(Q(closed_date__date=datetime.now().date()))
                # queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == "Yesterday":
                filter_date = datetime.now() - timedelta(days=1)
                filter_conditions.append(Q(closed_date__date=filter_date.date()))
                # queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == "Last Week":
                today = date.today()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday, weeks=1)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_week, end_of_week])
                )
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_week, end_of_week])
            elif closed == "Last Month":
                today = date.today()
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_month, end_of_month])
                )
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_month, end_of_month])
        if assigned_conditions:
            reduced_filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
        elif filter_conditions:
            reduced_filter_conditions = reduce(lambda a, b: a & b, filter_conditions)

        queryset = (
            queryset.filter(reduced_filter_conditions)
            if filter_conditions
            else queryset
        )

        if "reminder" in params:
            uids = Reminder.objects.filter(
                user=self.user,
                content_uid__in=queryset.values_list("uid", flat=True),
                content_type=ContentType.objects.get_for_model(ToDo),
            ).values_list("content_uid", flat=True)
            queryset = ToDo.objects.filter(uid__in=uids).annotate_for_user(self.user)

        due_date = params.get("due_date", None)
        sort_priority = params.get("sort_priority", None)
        sort_name = params.get("sort_title", None)
        sort_status = params.get("sort_status", None)

        if due_date:
            sorting = True
            queryset = queryset.order_by("repeat_cycle")

        if sort_priority:
            sorting = True
            queryset = queryset.order_by("priority", "repeat_cycle")

        if "assignee" in params:
            sorting = True
            queryset = queryset.order_by("assignee__first_name", "priority")

        if sort_name:
            sorting = True
            queryset = queryset.order_by("title")
        if sort_status:
            sorting = True
            queryset = queryset.order_by("status")
        if not sorting:
            queryset = queryset.distinct().order_by("start_time")
        return queryset

    def post(self, request, todolist_uid):

        valid_content_types = ["post", "issue", "customer"]

        todolist = get_object_or_404(ToDoList.objects.all(), pk=todolist_uid)
        if todolist.archived:
            raise ErrorContentArchived()
        linked_issue = linked_post = customer = None
        assigned_users = []
        if self.user.is_authenticated:
            data = self.data.copy()
            parent_content_type = data.get("parent_content_type", None)
            parent_content_uid = data.get("parent_content_uid", None)
            if (
                parent_content_type
                and not ContentType.objects.filter(model=parent_content_type).exists()
            ):
                raise ErrorBadRequest("Invalid parent_content_type sent")

            images = []
            if not request.META.get("HTTP_USER_AGENT", "") == "Zapier":
                images = data.getlist("images", [])
                if len(images) == 1 and "|" in images[0]:
                    images = images[0].split("|")
                    data.pop("images")
                    data.setlist("images", images)
            parent = data.get("parent", None)
            if parent:
                if not ToDo.objects.filter(uid=parent).exists():
                    raise ErrorBadRequest("Invalid parent uid sent")
                else:
                    parent = ToDo.objects.filter(uid=parent).first()
            try:
                assigned_users = data.getlist("assigned_user")
            except:
                assigned_users = data.get("assigned_user", [])
            # if not assigned_users:
            #     assigned_users = [self.user.username]
            if isinstance(assigned_users, str):
                assigned_users = assigned_users.split(",")
            if len(assigned_users) == 1:
                assigned_users = assigned_users[0].split(",")
            if (
                "content_type" in data
                and data.get("content_type") not in valid_content_types
            ):
                raise ErrorBadRequest(
                    "Invalid content_type, only post and issue allowed now."
                )
            if data.get("content_type") and not data.get("content_uid"):
                raise ErrorBadRequest("content_uid should be sent")
            if data.get("content_type") == "post":
                if not Post.objects.filter(uid=data.get("content_uid")).exists():
                    raise ErrorBadRequest("Invalid content_type, content_uid pairs")
                else:
                    linked_post = Post.objects.filter(
                        uid=data.get("content_uid")
                    ).first()
            if data.get("content_type") == "issue":
                if not Issue.objects.filter(uid=data.get("content_uid")).exists():
                    raise ErrorBadRequest("Invalid content_type, content_uid pairs")
                else:
                    linked_issue = Issue.objects.filter(
                        uid=data.get("content_uid")
                    ).first()
            if data.get("content_type") == "customer":
                if not Customer.objects.filter(uid=data.get("content_uid")).exists():
                    raise ErrorBadRequest("Invalid content_type, content_uid pairs")
                else:
                    customer = Customer.objects.filter(
                        uid=data.get("content_uid")
                    ).first()

            valid_assigned_users = []
            for username in assigned_users:
                username = username.strip()
                if not Profile.objects.filter(uid=username).exists():
                    raise ErrorBadRequest(
                        "Invalid username %s in assigned_user" % username
                    )
                else:
                    valid_assigned_users.append(
                        User.objects.filter(profile__uid=username).first()
                    )

            data["assigned_user"] = None
            custom_privacy = data.get("custom_privacy", None)
            if (
                data.get("network")
                and not Network.objects.filter(uid=data.get("network")).first()
            ):
                raise ErrorBadRequest("Invalid Network")

            form = ToDoForm(data)
            attachment_type = data.get("attachment_type", None)

            if (
                "location" in data
                and not NetworkLocation.objects.filter(
                    uid=data.get("location")
                ).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid location") % data.get("location")
                )
            if (
                "member" in data
                and not Member.objects.filter(uid=data.get("member")).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid member uid") % data.get("member")
                )
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.URL.value and not data.get("url"):
                    raise ErrorBadRequest("url should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.LOCATION.value and not data.get(
                    "location"
                ):
                    raise ErrorBadRequest("location should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                    raise ErrorBadRequest("member should be specified")
            if form.is_valid():
                todo = form.save()
                todo.user = self.user
                todo.open_date = datetime.now()
                todo.type = ToDo.Types.TODO.value
                todo.linked_issue = linked_issue
                todo.linked_post = linked_post
                todo.customer = customer
                if parent:
                    todo.parent = parent

                if todo.repeat_freequency:
                    todo.set_one_off
                else:
                    todo.repeat_time = None
                if parent_content_type and parent_content_uid:
                    todo.content_type = ContentType.objects.get(
                        model=parent_content_type
                    )
                    todo.content_uid = parent_content_uid
                    todo.type = ToDo.Types.SUB_TASK.value

                if data.get("network"):
                    network = Network.objects.filter(uid=data.get("network")).first()
                    todo.network = network
                    self.network = network
                if not data.get("status", None):
                    todo.status = ToDo.Status.OPEN.value
                todo.network = todolist.network
                if data.get("closed_date"):
                    closed_date = dparser.parse(data.get("closed_date"), fuzzy=True)
                    todo.closed_date = closed_date
                if "priority" not in data:
                    todo.priority = ToDo.PriorityType.NONE.value
                if "number_of_opens" in data and data["number_of_opens"].isdigit():
                    todo.number_of_opens = data.get("number_of_opens")
                todo.saved_from = "issues/views/todos/ln:669"
                todo.save()
                image_saved = False
                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(todo)

                if attachment_type:
                    if (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(todo)
                    else:
                        form.save_attachment(todo, attachment_type)

                if custom_privacy:
                    todo.custom_privacy = custom_privacy

                if self.data.get("content_privacy", None):
                    todo.content_privacy = self.data.get("content_privacy")
                if "hashtags" in data:
                    for hashtag in data["hashtags"].split(","):
                        if hashtag.strip():
                            hashtag = HashTag.objects.get_or_create(
                                name=hashtag.strip(), network=todo.network
                            )[0]
                            if hashtag not in todo.tags.all():
                                todo.tags.add(hashtag)

                if "mentioned_users" in data:
                    for mentioned_user in data.get("mentioned_users").split(","):
                        mentioned_user = mentioned_user.strip()
                        if (
                            mentioned_user
                            and User.objects.filter(
                                profile__uid=mentioned_user
                            ).exists()
                        ):
                            user = User.objects.get(profile__uid=mentioned_user)
                            if user not in todo.mentioned_users.all():
                                todo.mentioned_users.add(user)
                multiple_todos_uids = [todo.uid]

                multiple_todos = [todo]
                if valid_assigned_users:
                    assigned_user = valid_assigned_users.pop()
                    todo.assignee = assigned_user
                    todo.saved_from = "issues/views/todos/ln:733"
                    todo.save()
                    if todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="todo-assigned"
                        )
                        todo.create_inappnotifications(
                            self.user, inappnotification_type
                        )
                    foldercontent = FolderContents(
                        folder=todolist, content=todo, user=assigned_user
                    )
                    foldercontent.save()

                todo.share_url = generate_branch_io_share_url(todo)
                todo.folder = todolist
                member_id = self.member.uid if self.member else None
                validate_assign_reward.delay(
                    instance_id=todo.uid,
                    instance_type="ToDo",
                    slug="add-todo",
                    member_id=member_id,
                    user_id=self.user.id,
                    network_id=todo.network_id,
                )
                todo.saved_from = "issues/views/todos/ln:758"
                todo.save()

                for assigned_user in valid_assigned_users:
                    new_todo = todo
                    new_todo.pk = None
                    new_todo.assignee = assigned_user
                    new_todo.save()
                    new_todo.share_url = generate_branch_io_share_url(new_todo)
                    new_todo.saved_from = "issues/views/todos/ln:767"
                    new_todo.save()
                    multiple_todos_uids.append(new_todo.uid)
                    image_saved = False
                    attachment_type = data.get("attachment_type", None)
                    if data.get("images", None):
                        image_saved = True
                        form.save_m2m(new_todo)

                    if attachment_type:
                        if (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.PHOTO.value
                        ):
                            if not image_saved:
                                form.save_m2m(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.URL.value
                        ):
                            form.save_url(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.LOCATION.value
                        ):
                            form.save_location(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.MEMBER.value
                        ):
                            form.save_member(new_todo)
                        else:
                            form.save_attachment(new_todo, attachment_type)
                    foldercontent = FolderContents(
                        folder=todolist, content=new_todo, user=assigned_user
                    )
                    foldercontent.save()

                    if new_todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="todo-assigned"
                        )
                        new_todo.create_inappnotifications(
                            self.user, inappnotification_type
                        )
                    multiple_todos.append(new_todo)
                if todolist and todolist.post:
                    post = todolist.post
                    post.summarized["todolist"] = post.get_todolist
                    post.modified = post.modified
                    post.update_related_counts
                    post.save()
                    post.delete_from_cache()

                if todo.project:
                    todo.project.delete_from_cache()
                    for post in todo.project.post_set.all():
                        post.delete_from_cache()
                todolist.delete_from_cache()
                todo.delete_from_cache()

                inappnotification_type = InAppNotificationType.objects.get(
                    slug="new-todo"
                )
                for p in multiple_todos:
                    if todolist.visible:
                        if not p.assignee:
                            p.create_inappnotifications(
                                self.user, inappnotification_type
                            )
                serializer = ToDoSerializer(instance=todo)
                response = serializer.data
                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(
                    user_id__in=todo.visible_users, network=todo.network
                ).exists():
                    ZapierSubscription.fetch_push_to_zapier(todo, serializer)
                response["multiple_todos"] = multiple_todos_uids
                if not network.plan_quotas:
                    network.plan_quotas = {}
                network.plan_quotas["number_of_todos"] = ToDo.all_objects.filter(
                    network=network
                ).count()
                network.save()
                return Response(response, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class ToDoDetailView(ToDoListView):
    """
    Provides the detail of todo.

    url: alpha/todos/<todo_uid>/

    form: todos.forms.ToDoChangeForm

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
            "name": "number_of_opens",
            "required": False,
            "description": "Number of Opens",
            "schema": coreschema.String(),
        },
        {
            "name": "mentioned_users",
            "required": False,
            "description": "Mentioned Users",
            "schema": coreschema.String(),
        },
        {
            "name": "hashtags",
            "required": False,
            "description": "Hash tags",
            "schema": coreschema.String(),
        },
        {
            "name": "closed_date",
            "required": False,
            "description": "Closed Date",
            "schema": coreschema.String(),
        },
        {
            "name": "channel",
            "required": False,
            "description": "Channel",
            "schema": coreschema.String(),
        },
        {
            "name": "status",
            "required": True,
            "description": "Status",
            "schema": coreschema.String(),
        },
        {
            "name": "elapsed_time",
            "required": True,
            "description": "elapsed_time",
            "schema": coreschema.String(),
        },
        {
            "name": "todolist_uid",
            "required": True,
            "description": "todolist_uid",
            "schema": coreschema.String(),
        },
        {
            "name": "todolist_uid",
            "required": True,
            "description": "todolist_uid",
            "schema": coreschema.String(),
        },
        {
            "name": "estimate",
            "required": True,
            "description": "estimate",
            "schema": coreschema.String(),
        },
        {
            "name": "archived",
            "required": True,
            "description": "archived",
            "schema": coreschema.String(),
        },
        {
            "name": "estimated_time",
            "required": True,
            "description": "estimated_time",
            "schema": coreschema.String(),
        },
        {
            "name": "start_time",
            "required": True,
            "description": "start_time",
            "schema": coreschema.String(),
        },
    ]
    for f in ToDoForm().fields:
        fields.append(
            {
                "name": f,
                "required": ToDoForm().fields[f].required,
                "description": ToDoForm().fields[f].help_text,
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

    serializer_class = ToDoSerializer

    def get(self, request, todo_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            todo = ToDo.all_objects.filter(uid=todo_uid).first()
            if not todo:
                raise ErrorNotFound()
            # if todo.user == self.user:
            #     serializer = ToDoSerializer(instance=todo)
            #     return Response(serializer.data, status=status.HTTP_200_OK)
            queryset = ToDo.all_objects.filter(
                uid=todo_uid, visible_users__contains=[self.user.id]
            ).annotate_for_user(self.user)
            todo = queryset.first()
            if not todo:
                raise ErrorPermissions()
            serializer = ToDoSerializer(instance=todo).data
            if serializer.get("project") and todo.project:
                serializer["project"][
                    "custom_privacy"
                ] = todo.project.formatted_custom_privacy
                serializer["project"]["content_privacy"] = todo.project.content_privacy
                serializer["project"]["channel"] = (
                    todo.project.channel.simplified if todo.project.channel else None
                )
                serializer["comment_count"] = todo.comments.count()
            if todo.content:
                serializer["parent_todo_uid"] = todo.content_uid
            return Response(serializer, status=status.HTTP_200_OK)

    def put(self, request, todo_uid):
        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)
        todo.delete_from_cache()
        todolist = None
        assigned_user = None
        old_status = ToDo.Status.to_slug(todo.status)
        # self.check_resource_ownership(todo)
        data = self.data
        todo_status = data.get("status")
        # outcome = data.get('outcome')

        elapsed_time = data.get("elapsed_time", None)
        if not todo_status:
            raise ErrorBadRequest("Please include status")
        if "products" in data:
            data.pop("products")
        member = Member.objects.filter(user=self.user, network=todo.network).first()

        parent_content_type = data.get("parent_content_type", None)
        parent_content_uid = data.get("parent_content_uid", None)
        if (
            parent_content_type
            and not ContentType.objects.filter(model=parent_content_type).exists()
        ):
            raise ErrorBadRequest("Invalid parent_content_type sent")

        if data.get("url"):
            url = data.get("url")
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_11_5)\
                AppleWebKit/537.36 (KHTML, like Gecko) Chrome/50.0.2661.102 Safari/537.36"
                }
                ret = requests.get(url, headers=headers)
            except:
                raise ErrorBadRequest(_("'%s' is not a valid url") % url)
            # if ret.status_code != 200:
            #     raise ErrorBadRequest(_("'%s' is not a valid url") % url)

        images = data.getlist("images", [])
        todolist_uid = data.get("todolist_uid", None)
        project = data.get("project")
        estimate = data.get("estimate", 0)
        if estimate and len(estimate) > 5:
            if "." in estimate:
                a, b = estimate.split(".")
                estimate = "%s.%s" % (a[:3], b[:2])
            else:
                estimate = estimate[:3]
        data["estimate"] = estimate

        if todolist_uid:
            archived = request.GET.get("archived", False)
            if archived:
                todolists = ToDoList.archived_objects
            else:
                todolists = ToDoList.active_objects

            if todolist_uid:
                if not todolists.filter(uid=todolist_uid).exists():
                    raise ErrorBadRequest("Invalid todolistUid")
                else:
                    todolist = todolists.filter(uid=todolist_uid).first()
        if len(images) == 1 and "|" in images[0]:
            images = images[0].split("|")
            data.pop("images")
            data.setlist("images", images)
        attachment_type = self.data.get("attachment_type", None)
        if "assigned_user" in data:
            if not User.objects.filter(profile__uid=data.get("assigned_user")).exists():
                raise ErrorBadRequest("Invalid assignedUser")
            else:
                assigned_user = User.objects.filter(
                    profile__uid=data.get("assigned_user")
                ).first()
        if (
            "location" in data
            and not NetworkLocation.objects.filter(uid=data.get("location")).exists()
        ):
            raise ErrorBadRequest(
                _("'%s' is not a valid location") % data.get("location")
            )
        if (
            "member" in data
            and not Member.objects.filter(uid=data.get("member")).exists()
        ):
            raise ErrorBadRequest(
                _("'%s' is not a valid member uid") % data.get("member")
            )
        if attachment_type:
            if Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.URL.value and not data.get("url"):
                raise ErrorBadRequest("url should be specified")
            elif Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.LOCATION.value and not data.get("location"):
                raise ErrorBadRequest("location should be specified")
            elif Attachment.AttachmentTypes.from_slug(
                attachment_type
            ) == Attachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                raise ErrorBadRequest("member should be specified")

        form = ToDoForm(data, instance=todo)
        if data.get("title"):
            todo.title = data.get("title")
        if data.get("description"):
            todo.description = data.get("description")

        channel = data.get("channel", None)
        if channel and Channel.objects.filter(uid=channel).exists():
            todo.channel_id = channel

        if data.get("content_privacy", None):
            todo.content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        if custom_privacy:
            todo.custom_privacy = custom_privacy

        project = data.get("project")
        if project and Project.objects.filter(uid=project).exists():
            todo.project_id = project

        todo.status = ToDo.Status.from_slug(todo_status)
        priority = data.get("priority")
        if priority:
            todo.priority = ToDo.PriorityType.from_slug(priority)

        if data.get("version_number"):
            todo.version_number = data.get("version_number")
        if data.get("estimate"):
            todo.estimate = data.get("estimate")
        repeat_cycle = data.get("repeat_cycle")
        if repeat_cycle:
            todo.repeat_cycle = ToDo.RepeatCycles.from_slug(repeat_cycle)

        if data.get("estimated_time"):
            todo.estimated_time = data.get("estimated_time")
        if data.get("one_off"):
            todo.one_off = dparser.parse(data.get("one_off"))

        repeat_freequency = data.get("repeat_freequency")
        if repeat_freequency:
            todo.repeat_freequency = ToDo.RepeatFreequency.from_slug(repeat_freequency)
        if data.get("order"):
            todo.order = data.get("order")
        if data.get("start_time"):
            todo.start_time = data.get("start_time")

        outcome = data.get("outcome")
        if outcome:
            if outcome not in ToDo.OutcomeTypes.as_slugs():
                raise ErrorBadRequest("Invalid outcome sent")

            todo.outcome = ToDo.OutcomeTypes.from_slug(outcome)

        # form = ToDoForm(data, instance=todo)
        if form.is_valid():
            form.save()
        if elapsed_time:
            todo.elapsed_time = elapsed_time
        todo.assignee = assigned_user
        if data.get("closed_date"):
            closed_date = dparser.parse(data.get("closed_date"), fuzzy=True)
            todo.closed_date = closed_date

        if todo.status == ToDo.Status.OPEN.value:
            # todo.update_due_time
            todo.closed_date = None
        if todo.repeat_freequency:
            todo.set_one_off
        else:
            todo.repeat_time = None
        if (
            not data.get("estimated_time")
            and not todo.status == ToDo.Status.CLOSED.value
        ):
            # fix estimated time gets none while closing task
            todo.estimated_time = None
        if not data.get("start_time"):
            todo.start_time = None
        if parent_content_type and parent_content_uid:
            todo.content_type = ContentType.objects.get(model=parent_content_type)
            todo.content_uid = parent_content_uid
            todo.type = ToDo.Types.SUB_TASK.value
        if todo_status == "closed":
            todo.status = ToDo.Status.CLOSED.value
            todo.closed_date = datetime.now()
            if todo.in_progress_date:
                in_progress_date = todo.in_progress_date
                elapsed = todo.closed_date - in_progress_date
                if todo.paused_time:
                    elapsed = elapsed - todo.paused_time
                todo.elapsed_time = "%s.%s" % (
                    elapsed.seconds // 3600,
                    (elapsed.seconds // 60) % 60,
                )
            if not todo.estimate and todo.elapsed_time:
                todo.estimate = todo.elapsed_time
        # todo.saved_from = 'issues/views/todos/ln:681'
        if todo.status == ToDo.Status.IN_PROGRESS.value:
            if old_status == "open":
                todo.in_progress_date = datetime.now()
            elif old_status == "paused" and todo.paused_date:
                if todo.paused_time:
                    todo.paused_time += datetime.now() - todo.paused_date
                else:
                    todo.paused_time = datetime.now() - todo.paused_date
        elif todo.status == ToDo.Status.PAUSED.value:
            todo.paused_date = datetime.now()
        todo.tags.remove()
        if "hashtags" in data:
            for hashtag in data["hashtags"].split(","):
                if hashtag.strip():
                    hashtag = HashTag.objects.get_or_create(
                        name=hashtag.strip(), network=todo.network
                    )[0]
                    if hashtag not in todo.tags.all():
                        todo.tags.add(hashtag)
        if "mentioned_users" in data:
            for mentioned_user in data.get("mentioned_users").split(","):
                mentioned_user = mentioned_user.strip()
                if (
                    mentioned_user
                    and User.objects.filter(profile__uid=mentioned_user).exists()
                ):
                    user = User.objects.get(profile__uid=mentioned_user)
                    if user not in todo.mentioned_users.all():
                        todo.mentioned_users.add(user)
        if "number_of_opens" in data and data["number_of_opens"].isdigit():
            todo.number_of_opens = data.get("number_of_opens")
        todolist = todolist or todo.folder
        todo.folder = todolist
        todo.set_from_and_to_dates
        todo.save()
        image_saved = False
        if self.data.get("images", None):
            image_saved = True
            form.save_m2m(todo)

        if attachment_type:
            if (
                Attachment.AttachmentTypes.from_slug(attachment_type)
                == Attachment.AttachmentTypes.PHOTO.value
            ):
                if not image_saved:
                    form.save_m2m(todo)
            elif (
                Attachment.AttachmentTypes.from_slug(attachment_type)
                == Attachment.AttachmentTypes.URL.value
            ):
                form.save_url(todo)
            elif (
                Attachment.AttachmentTypes.from_slug(attachment_type)
                == Attachment.AttachmentTypes.LOCATION.value
            ):
                form.save_location(todo)
            elif (
                Attachment.AttachmentTypes.from_slug(attachment_type)
                == Attachment.AttachmentTypes.MEMBER.value
            ):
                form.save_member(todo)
            else:
                form.save_attachment(todo, attachment_type)
        update_todo_relations.delay(
            todo_uid, image_saved, attachment_type, str(member.uid)
        )
        todo.delete_from_cache()

        if (
            todo_status == "closed"
            and SectionAttachments.objects.filter(todo=todo).exists()
        ):
            section = SectionAttachments.objects.filter(todo=todo).first().section
            if section.project:
                todo_uids = (
                    SectionAttachments.objects.filter(section=section)
                    .values_list("todo_id", flat=True)
                    .distinct("todo_id")
                )
                if (
                    len(todo_uids)
                    == ToDo.all_objects.filter(
                        uid__in=todo_uids, status=ToDo.Status.CLOSED.value
                    ).count()
                ):
                    Post.create_project_post(section.project, section, len(todo_uids))
                update_data = {}
                for todo in ToDo.all_objects.filter(uid__in=todo_uids):
                    todo_user = todo.assignee or todo.user
                    update_data[
                        "{} has updated status of task to {}".format(
                            todo_user.profile.get_full_name, todo.get_status_display()
                        )
                    ] = todo.title
                if update_data:
                    send_project_update.delay(section.project.uid, update_data)
        todo = ToDo.all_objects.get(uid=todo_uid)
        serializer = ToDoSerializer(instance=todo)

        return Response(serializer.data, status=status.HTTP_200_OK)

    def check_access(self, todo):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if todo.network:
            member = Member.objects.filter(user=self.user, network=todo.network).first()

        if todo.channel and self.user == todo.channel.moderator:
            return True

        if (
            self.user == todo.user
            or (todo.network and self.user == todo.network.admin)
            or (member and member.type == Member.Types.Admin.value)
        ):
            return
        raise ErrorPermissions()

    def delete(self, request, todo_uid):
        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)

        self.check_access(todo)
        if request.GET.get("delete_all"):
            ToDo.objects.filter(
                already_repeated=True,
                title=todo.title,
                user=todo.user,
                network=todo.network,
            ).delete()
        if request.GET.get("delete_future"):
            ToDo.objects.filter(
                title=todo.title, user=todo.user, network=todo.network
            ).delete()
        try:
            from payments.models import Reward

            Reward.objects.filter(content_uid=todo.uid).update(content_uid=None)
        except:
            pass
        if todo.project:
            project = todo.project
            project.reset_counts
            project.save()
            project.delete_from_cache()
            for post in project.post_set.all():
                post.delete_from_cache()
        todo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ToDoForUserListView(ToDoListView):
    """
    Lists all the todolists associated with the user.

    url: alpha/users/<username>/todos/

    form: folders.forms.FolderForm

    """

    serializer_class = ToDoSerializer

    def get(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        params = self.request.GET
        query = params.get("query", "")
        if query and len(query) < 3:
            return self.paginate(ToDo.objects.none())

        # # todolists = None
        # network = params.get('network', None)
        # if network:
        #     try:
        #         network = get_object_or_404(Network, uid=network)
        #     except:
        #         raise ErrorBadRequest('Invalid network uid')
        # else:
        network = self.network
        if not network:
            raise ErrorBadRequest("network should be included")
        # member = Member.objects.filter(user=user, network=network).first()
        # if not member:
        #     raise ErrorPermissions()
        three_months = datetime.now() - timedelta(days=90)
        if "assigned_to" not in params:
            queryset = (
                ToDo.objects.filter(network=network, created__gte=three_months)
                .filter(Q(folder__archived=False) | Q(folder__isnull=True))
                .filter(Q(user=user) | Q(assignee=user))
                .exclude(~Q(assignee=user) & Q(assignee__isnull=False))
            )
        else:
            queryset = (
                ToDo.objects.filter(network=network, created__gte=three_months)
                .filter(Q(folder__archived=False) | Q(folder__isnull=True))
                .filter(Q(user=user) | Q(assignee=user))
            )
        # channel_uid = params.get("channel", None)

        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset=queryset)

        if "assigned" in params:
            sub_tasks = ToDo.sub_tasks.filter(
                assignee=self.user, network=network, created__gte=three_months
            )
            sub_tasks = self.filter_results(queryset=sub_tasks)
            parent_uids = sub_tasks.values_list("content_uid", flat=True)
            uids = chain(parent_uids, queryset.values_list("uid", flat=True))
            queryset = ToDo.objects.filter(network=network, uid__in=uids)
            queryset = queryset.distinct()

            # if 'date' in params:
            #     queryset = queryset.order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
        queryset = queryset.order_by("start_time", "to_time")
        if "open" in params:
            queryset = queryset.order_by("start_time", "created")

        queryset = queryset.annotate_for_user(user)
        return self.paginate(queryset)

    def post(self, request, username):

        valid_content_types = ["post", "issue", "customer"]

        linked_issue = linked_post = None
        assigned_users = []
        set_assigned_user = False
        if self.user.is_authenticated:
            data = self.data.copy()
            images = data.getlist("images", [])
            parent = data.get("parent", None)

            parent_content_type = data.get("parent_content_type", None)
            parent_content_uid = data.get("parent_content_uid", None)
            if (
                parent_content_type
                and not ContentType.objects.filter(model=parent_content_type).exists()
            ):
                raise ErrorBadRequest("Invalid parent_content_type sent")

            if parent:
                if not ToDo.objects.filter(uid=parent).exists():
                    raise ErrorBadRequest("Invalid parent uid sent")
                else:
                    parent = ToDo.objects.filter(uid=parent).first()
            if len(images) == 1 and "|" in images[0]:
                images = images[0].split("|")
                data.pop("images")
                data.setlist("images", images)
            if not data.get("network"):
                raise ErrorBadRequest("Network uid not in params")

            try:
                assigned_users = data.getlist("assigned_user")
            except:
                assigned_users = data.get("assigned_user", None)
            form_assigned_users = assigned_users
            if isinstance(assigned_users, str):
                assigned_users = assigned_users.split(",")
            if len(assigned_users) == 1:
                assigned_users = assigned_users[0].split(",")
            if (
                "content_type" in data
                and data.get("content_type") not in valid_content_types
            ):
                raise ErrorBadRequest(
                    "Invalid content_type, only post and issue allowed now."
                )
            if data.get("content_type") and not data.get("content_uid"):
                raise ErrorBadRequest("content_uid should be sent")
            if data.get("content_type") == "post":
                if not Post.objects.filter(uid=data.get("content_uid")).exists():
                    raise ErrorBadRequest("Invalid content_type, content_uid pairs")
                else:
                    linked_post = Post.objects.filter(
                        uid=data.get("content_uid")
                    ).first()
            if data.get("content_type") == "issue":
                if not Issue.objects.filter(uid=data.get("content_uid")).exists():
                    raise ErrorBadRequest("Invalid content_type, content_uid pairs")
                else:
                    linked_issue = Issue.objects.filter(
                        uid=data.get("content_uid")
                    ).first()

            valid_assigned_users = []
            for uname in assigned_users:
                uname = uname.strip()
                if not User.objects.filter(profile__uid=uname).exists():
                    raise ErrorBadRequest(
                        "Invalid username %s in assigned_user" % uname
                    )
                else:
                    valid_assigned_users.append(
                        User.objects.filter(profile__uid=uname).first()
                    )

            # data["assigned_user"] = None
            custom_privacy = data.get("custom_privacy", None)
            if (
                data.get("network")
                and not Network.objects.filter(uid=data.get("network")).first()
            ):
                raise ErrorBadRequest("Invalid Network")

            form = ToDoForm(data)
            attachment_type = data.get("attachment_type", None)

            if (
                "location" in data
                and not NetworkLocation.objects.filter(
                    uid=data.get("location")
                ).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid location") % data.get("location")
                )
            if (
                "member" in data
                and not Member.objects.filter(uid=data.get("member")).exists()
            ):
                raise ErrorBadRequest(
                    _("'%s' is not a valid member uid") % data.get("member")
                )
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.URL.value and not data.get("url"):
                    raise ErrorBadRequest("url should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.LOCATION.value and not data.get(
                    "location"
                ):
                    raise ErrorBadRequest("location should be specified")
                elif Attachment.AttachmentTypes.from_slug(
                    attachment_type
                ) == Attachment.AttachmentTypes.MEMBER.value and not data.get("member"):
                    raise ErrorBadRequest("member should be specified")
            if form.is_valid():
                todo = form.save()
                todo.user = self.user
                todo.open_date = datetime.now()
                todo.type = ToDo.Types.TODO.value
                todo.linked_issue = linked_issue
                todo.linked_post = linked_post
                if parent:
                    todo.parent = parent

                if todo.repeat_freequency:
                    todo.set_one_off
                else:
                    todo.repeat_time = None

                if data.get("network"):
                    network = Network.objects.filter(uid=data.get("network")).first()
                    todo.network = network
                    self.network = network
                if not data.get("status", None):
                    todo.status = ToDo.Status.OPEN.value
                if data.get("closed_date"):
                    closed_date = dparser.parse(data.get("closed_date"), fuzzy=True)
                    todo.closed_date = closed_date
                if "priority" not in data:
                    todo.priority = ToDo.PriorityType.NONE.value
                if "number_of_opens" in data and data["number_of_opens"].isdigit():
                    todo.number_of_opens = data.get("number_of_opens")
                if parent_content_type and parent_content_uid:
                    todo.content_type = ContentType.objects.get(
                        model=parent_content_type
                    )
                    todo.content_uid = parent_content_uid
                    todo.type = ToDo.Types.SUB_TASK.value
                todo.form_data = form_assigned_users
                todo.saved_from = "issues/views/todos/ln:1599"
                todo.save()
                image_saved = False
                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(todo)

                if attachment_type:
                    if (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(todo)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(todo)
                    else:
                        form.save_attachment(todo, attachment_type)

                if custom_privacy:
                    todo.custom_privacy = custom_privacy

                if self.data.get("content_privacy", None):
                    todo.content_privacy = self.data.get("content_privacy")
                if "hashtags" in data:
                    for hashtag in data["hashtags"].split(","):
                        if hashtag.strip():
                            hashtag = HashTag.objects.get_or_create(
                                name=hashtag.strip(), network=todo.network
                            )[0]
                            if hashtag not in todo.tags.all():
                                todo.tags.add(hashtag)

                if "mentioned_users" in data:
                    for mentioned_user in data.get("mentioned_users").split(","):
                        mentioned_user = mentioned_user.strip()
                        if (
                            mentioned_user
                            and User.objects.filter(
                                profile__uid=mentioned_user
                            ).exists()
                        ):
                            user = User.objects.get(profile__uid=mentioned_user)
                            if user not in todo.mentioned_users.all():
                                todo.mentioned_users.add(user)

                multiple_todos = [todo]
                multiple_todos_uids = [todo.uid]
                if valid_assigned_users:
                    assigned_user = valid_assigned_users.pop()
                    todo.assignee = assigned_user
                    todo.saved_from = "issues/views/todos/ln:1663"
                    todo.save()
                    if todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="todo-assigned"
                        )
                        todo.create_inappnotifications(
                            self.user, inappnotification_type
                        )
                else:
                    if not todo.assignee:
                        todo.assignee = todo.user
                        todo.saved_from = "issues/views/todos/ln:1675"
                        todo.save()

                todo.share_url = generate_branch_io_share_url(todo)
                member_id = self.member.uid if self.member else None
                validate_assign_reward.delay(
                    instance_id=todo.uid,
                    instance_type="ToDo",
                    slug="add-todo",
                    member_id=member_id,
                    user_id=self.user.id,
                    network_id=todo.network_id,
                )

                for assigned_user in valid_assigned_users:
                    new_todo = todo
                    new_todo.pk = None
                    new_todo.assignee = assigned_user
                    new_todo.save()
                    new_todo.share_url = generate_branch_io_share_url(new_todo)
                    new_todo.saved_from = "issues/views/todos/ln:1695"
                    new_todo.save()
                    multiple_todos_uids.append(new_todo.uid)
                    image_saved = False
                    attachment_type = data.get("attachment_type", None)
                    if data.get("images", None):
                        image_saved = True
                        form.save_m2m(new_todo)

                    if attachment_type:
                        if (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.PHOTO.value
                        ):
                            if not image_saved:
                                form.save_m2m(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.URL.value
                        ):
                            form.save_url(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.LOCATION.value
                        ):
                            form.save_location(new_todo)
                        elif (
                            Attachment.AttachmentTypes.from_slug(attachment_type)
                            == Attachment.AttachmentTypes.MEMBER.value
                        ):
                            form.save_member(new_todo)
                        else:
                            form.save_attachment(new_todo, attachment_type)

                    if new_todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug="todo-assigned"
                        )
                        new_todo.create_inappnotifications(
                            self.user, inappnotification_type
                        )
                    multiple_todos.append(new_todo)

                if todo.project:
                    todo.project.delete_from_cache()
                    for post in todo.project.post_set.all():
                        post.delete_from_cache()

                inappnotification_type = InAppNotificationType.objects.get(
                    slug="new-todo"
                )
                for p in multiple_todos:
                    if not p.assignee:
                        p.create_inappnotifications(self.user, inappnotification_type)
                serializer = ToDoSerializer(instance=todo)
                response = serializer.data
                response["multiple_todos"] = multiple_todos_uids
                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(
                    user_id__in=todo.visible_users, network=todo.network
                ).exists():
                    ZapierSubscription.fetch_push_to_zapier(todo, serializer.data)
                if not network.plan_quotas:
                    network.plan_quotas = {}
                network.plan_quotas["number_of_todos"] = ToDo.all_objects.filter(
                    network=network
                ).count()
                network.save()
                return Response(response, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class CountForDatesMixin(BaseView):
    """Mixin for todos"""

    def get_dates(self, request):
        """Get start date and end date from request."""
        today = date.today()
        end_of_month = today + relativedelta(day=1, months=+1, days=-1)
        start_of_month = today + relativedelta(day=1)

        from_date = request.GET.get("from_date", None)
        end_date = request.GET.get("end_date", None)
        if from_date:
            from_date = dparser.parse(from_date, fuzzy=True).date()
        else:
            from_date = start_of_month

        if end_date:
            end_date = dparser.parse(end_date, fuzzy=True).date()
        else:
            end_date = end_of_month
        return from_date, end_date


class ToDoCountForDatesView(CountForDatesMixin):
    """
    Lists all the todolists associated with the user.

    url: alpha/networks/<todolist_uid>/todocounts/

    form: folders.forms.FolderForm

    """

    serializer_class = ToDoSerializer

    def get(self, request, todolist_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        from_date, end_date = self.get_dates(request)

        archived = request.GET.get("archived", False)
        if archived:
            todolists = ToDoList.archived_objects
        else:
            todolists = ToDoList.active_objects

        todolist = get_object_or_404(todolists, pk=todolist_uid)

        tasks = ToDo.objects.filter(folder=todolist, status=ToDo.Status.OPEN.value)

        daily_tasks = (
            tasks.filter(
                repeat_freequency__in=[
                    ToDo.RepeatCycles.DAILY.value,
                    ToDo.RepeatCycles.NONE.value,
                ],
                created__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("created"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        one_off_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.ONE_OFF.value,
                one_off__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("one_off"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )

        monthly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.MONTHLY.value,
                open_date__month__in=[from_date.month, end_date.month],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        weekly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.WEEKLY.value,
                open_date__year__in=[from_date.year, end_date.year],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )

        daily_tasks = list(daily_tasks)
        daily_tasks.extend(list(one_off_tasks))

        new_dict = {}
        for item in daily_tasks:
            if new_dict.get(item["date"]):
                new_dict[item["date"]] = (
                    new_dict.get(item["date"]) + item["created_count"]
                )
            else:
                new_dict[item["date"]] = item["created_count"]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task["date"]
                weekday = today.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                if start_of_week.date() < from_date:
                    start_of_week = from_date
                if end_of_week.date() > end_date:
                    end_of_week = end_date
                if isinstance(end_of_week, datetime):
                    end_of_week = end_of_week.date()
                if isinstance(start_of_week, datetime):
                    start_of_week = start_of_week.date()
                for i in range((end_of_week - start_of_week).days):
                    week_day = start_of_week + timedelta(days=i)
                    if new_dict.get(week_day):
                        new_dict[week_day] += 1
                    else:
                        new_dict[week_day] = 1
        if monthly_tasks:
            for task in monthly_tasks:
                today = task["date"]
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month.date() < from_date:
                    start_of_month = from_date
                if end_of_month.date() > end_date:
                    end_of_month = end_date
                for i in range((end_of_month - start_of_month).days):
                    week_day = start_of_month + timedelta(days=i)
                    if new_dict.get(week_day):
                        new_dict[week_day] += 1
                    else:
                        new_dict[week_day] = 1

        return JsonResponse(
            {
                "data": [
                    {"date": date, "created_count": count}
                    for date, count in new_dict.items()
                ]
            },
            status=200,
        )


class ProjectToDoCountForDatesView(CountForDatesMixin):
    """
    Lists all the todolists associated with the user.

    url: alpha/projects/<project_uid>/todocounts/

    """

    serializer_class = ToDoSerializer

    def get(self, request, project_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        archived = request.GET.get("archived", False)
        if archived:
            projects = Project.archived_objects
        else:
            projects = Project.active_objects
        project = get_object_or_404(projects, pk=project_uid)
        issue_status = request.GET.get("status", "open")
        try:
            issue_status = ToDo.Status.from_slug(issue_status)
        except KeyError:
            raise ErrorBadRequest(
                "Status must be in {0}".format(",".join(ToDo.Status.as_slugs()))
            )
        from_date, end_date = self.get_dates(request)
        tasks = ToDo.objects.filter(project=project, status=issue_status)
        daily_tasks = (
            tasks.filter(
                repeat_freequency__in=[
                    ToDo.RepeatCycles.DAILY.value,
                    ToDo.RepeatCycles.NONE.value,
                ],
                created__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("created"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        one_off_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.ONE_OFF.value,
                one_off__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("one_off"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        monthly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.MONTHLY.value,
                open_date__month__in=[from_date.month, end_date.month],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        weekly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.WEEKLY.value,
                open_date__year__in=[from_date.year, end_date.year],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )

        extra_lists = []
        if daily_tasks:
            for dtask in daily_tasks:
                for otask in one_off_tasks:
                    if otask["date"] == dtask["date"]:
                        dtask["created_count"] += otask["created_count"]
                    else:
                        extra_lists.append(
                            {
                                "date": otask["date"],
                                "created_count": otask["created_count"],
                            }
                        )
        elif one_off_tasks:
            for otask in one_off_tasks:
                extra_lists.append(
                    {"date": otask["date"], "created_count": otask["created_count"]}
                )

        daily_tasks = list(daily_tasks)
        daily_tasks.extend(extra_lists)
        dates = [i["date"].date() for i in daily_tasks]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task["date"]
                weekday = today.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                if start_of_week.date() < from_date:
                    start_of_week = from_date
                if end_of_week.date() > end_date:
                    end_of_week = end_date
                if isinstance(end_of_week, datetime):
                    end_of_week = end_of_week.date()
                if isinstance(start_of_week, datetime):
                    start_of_week = start_of_week.date()
                for i in range((end_of_week - start_of_week).days):
                    week_day = start_of_week + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append({"date": week_day, "created_count": 1})
        if monthly_tasks:
            for task in monthly_tasks:
                today = task["date"]
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month.date() < from_date:
                    start_of_month = from_date
                if end_of_month.date() > end_date:
                    end_of_month = end_date
                for i in range((end_of_month - start_of_month).days):
                    week_day = start_of_month + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append({"date": week_day, "created_count": 1})

        return JsonResponse({"data": daily_tasks}, status=200)


class ToDoSubTasksView(ToDoListView, BaseView):

    serializer_class = ToDoSerializer

    def get(self, request, todo_uid):
        todo = get_object_or_404(ToDo, pk=todo_uid)

        network = todo.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = ToDo.sub_tasks.filter(
            visible_users__contains=[self.user.id],
            content_type=ContentType.objects.get_for_model(todo),
            content_uid=todo_uid,
        )
        if request.GET.get("remove_section_tasks"):
            sections = Section.objects.filter(todo=todo)
            section_sub_tasks_uids = SectionAttachments.objects.filter(
                section__in=sections
            ).values_list("todo_id", flat=True)
            queryset = queryset.exclude(uid__in=section_sub_tasks_uids)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = (
            self.filter_results(queryset)
            .select_related(
                "assignee", "folder", "user", "user__profile", "channel", "network"
            )
            .prefetch_related("user__profile__image", "assignee__profile__image")
        )
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset.order_by("order"))


class SectionToDosListView(ToDoListView):

    serializer_class = ToDoSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        params = request.GET
        queryset = []
        # filter_conditions = []
        # items = ['assigned_user', 'status', 'assigned']

        todo_uids = (
            SectionAttachments.objects.filter(section=section)
            .order_by("order")
            .values_list("todo_id", flat=True)
        )
        queryset = ToDo.all_objects.filter(uid__in=todo_uids)
        queryset = self.filter_results(queryset=queryset)

        if not any(x for x in params.keys() if x.startswith("sort")):
            queryset = [
                ToDo.all_objects.filter(uid=i.todo_id)
                .annotate_for_user(self.user)
                .first()
                for i in SectionAttachments.objects.filter(
                    section=section, todo_id__in=queryset.values_list("uid", flat=True)
                ).order_by("order")
                if i.todo
            ]
        else:
            queryset = queryset.annotate_for_user(self.user)

        return self.paginate(queryset)


class ToDoSubTasksOrderView(BaseView):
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

    def post(self, request, todo_uid):
        todo = get_object_or_404(ToDo, pk=todo_uid)
        data = self.data.copy()
        contents = data.get("contents", "{}")
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest("Invalid contents")
        if contents:
            for item in contents:
                if ToDo.sub_tasks.filter(uid=item["uid"]).exists():
                    sub_task = ToDo.sub_tasks.get(uid=item["uid"])
                    if sub_task.content == todo:
                        sub_task.order = int(item["order"])
                        sub_task.saved_from = "networks/views/networks/ln:2164"
                        sub_task.save()
        return Response(status=status.HTTP_200_OK)


class ToDoDuplicateView(BaseView):
    def put(self, request, todo_uid):
        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)
        todo.delete_from_cache()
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
            sub_task.reset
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
        section_attachments = SectionAttachments.objects.filter(todo=todo)

        todo.pk = None
        todo.title = todo.title + "(Copy)"
        todo.status = ToDo.Status.OPEN.value
        todo.reset
        todo.save()
        for attachment in section_attachments:
            attachment.pk = None
            attachment.todo = todo
            attachment.save()
        todo = ToDo.all_objects.get(uid=todo.uid)
        ToDo.sub_tasks.filter(content_uid=todo_uid, uid__in=sub_task_uids).update(
            content_uid=todo.uid
        )
        Section.objects.filter(uid__in=section_uid_maps.values()).update(todo=todo)

        serializer = ToDoSerializer(instance=todo)

        return Response(serializer.data, status=status.HTTP_200_OK)


class ToDoCountsForStartDay(BaseView):
    def get(self, request, network_uid):
        all_todos = (
            ToDo.objects.filter(
                created__gte=datetime.now() - timedelta(days=90),
                network_id=self.network.uid,
            )
            .filter(Q(user_id=self.user.id) | Q(assignee_id=self.user.id))
            .exclude(~Q(assignee_id=self.user.id) & Q(assignee_id__isnull=False))
        )
        queryset = all_todos.filter(
            status__in=[
                ToDo.Status.OPEN.value,
                ToDo.Status.IN_PROGRESS.value,
                ToDo.Status.PAUSED.value,
            ]
        )
        current_tasks = queryset.filter(
            from_time__date__lte=date.today(), to_time__date__gte=date.today()
        ).count()
        past_tasks = queryset.filter(to_time__date__lt=date.today()).count()
        future_tasks = queryset.filter(from_time__date__gt=date.today()).count()
        todolists = {}
        for task in queryset.select_related("folder").only("folder__name"):
            if task.folder_id:
                name = task.folder.name
            else:
                name = "No List"
            if name in todolists:
                todolists[name] += 1
            else:
                todolists[name] = 1

        return Response(
            {
                "past": past_tasks,
                "today": current_tasks,
                "future": future_tasks,
                "todolists": todolists,
                "closed": all_todos.filter(
                    status=ToDo.Status.CLOSED.value, closed_date__date=date.today()
                ).count(),
            }
        )


class ZapToDosListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = ToDoSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        todo = ToDo.objects.filter(network=network).first()

        data = {
            "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
            "description": "Customer description goes here",
            "title": "test customer",
            "created": "2021-06-01 06:53:16+0000",
            "status": "fixed",
            "assigned_user": {
                "username": "username",
                "first_name": "John",
                "last_name": "Davis",
                "userId": 123,
                "name": "John Davis",
            },
            "author": {
                "username": "username",
                "first_name": "John",
                "last_name": "Davis",
                "userId": 123,
                "name": "John Davis",
            },
            "channel": {
                "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
                "name": "UI/UX Team",
            },
            "priority": "p1",
            "closed_date": "2021-06-01 06:53:16+0000",
            "open_date": "2021-06-01 06:53:16+0000",
            "repeat_cycle": "daily",
            "one_off": None,
            "estimated_time": None,
            "start_time": "2022-09-12 15:00:00+0000",
            "repeat_freequency": None,
            "outcome": "none",
            "estimate": 0.0,
            "elapsed_time": 0.0,
        }
        if todo:
            data = ToDoSerializer(todo, network=network).data
        return Response({"eventType": "New ToDo", "object": data, "network": network_uid}, status=status.HTTP_201_CREATED)


class ToDoSubTasksReOrderView(BaseView):
    fields = [
        {
            "name": "target_task_id",
            "required": True,
            "description": "target sub task uid",
            "schema": coreschema.String(),
        },
        {
            "name": "source_task_id",
            "required": True,
            "description": "Source sub task uid",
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

    def post(self, request, todo_uid):
        todo = get_object_or_404(ToDo, pk=todo_uid)
        target_task_id = self.data.get("target_task_id")
        source_task_id = self.data.get("source_task_id")
        target_task = ToDo.sub_tasks.filter(parent=todo, uid=target_task_id).first()
        source_task = ToDo.sub_tasks.filter(parent=todo, uid=source_task_id).first()
        replace_order = source_task.order
        increment = False
        if target_task.order < source_task.order:
            from_order = target_task.order
            to_order = source_task.order
        else:
            increment = True
            from_order = source_task.order
            to_order = target_task.order

        for task in ToDo.sub_tasks.filter(
            parent=todo, order__gte=from_order, order__lte=to_order
        ):
            if increment:
                task.order += 1
            else:
                task.order -= 1
            task.save()
        target_task.order = replace_order
        target_task.save()

        return Response(status=status.HTTP_200_OK)


class ToDoForTeamsListView(ToDoListView):
    """
    Lists all the todos associated with the user.

    url: alpha/managers/<member_uid>/team_todos/

    form: folders.forms.FolderForm

    """

    serializer_class = ToDoSerializer

    def get(self, request, manager_uid):
        member = get_object_or_404(Member, pk=manager_uid)
        params = self.request.GET
        query = params.get("query", "")
        if query and len(query) < 3:
            return self.paginate(ToDo.objects.none())
        user_ids = Member.objects.filter(
            network=member.network, manager=member
        ).values_list("user_id", flat=True)
        users = User.objects.filter(id__in=user_ids)

        # todolists = None
        network = member.network
        three_months = datetime.now() - timedelta(days=90)
        if "assigned_to" not in params:
            queryset = (
                ToDo.objects.filter(network=network, created__gte=three_months)
                .filter(Q(folder__archived=False) | Q(folder__isnull=True))
                .filter(Q(user__in=users) | Q(assignee__in=users))
                .exclude(~Q(assignee__in=users) & Q(assignee__isnull=False))
            )
        else:
            queryset = (
                ToDo.objects.filter(network=network, created__gte=three_months)
                .filter(Q(folder__archived=False) | Q(folder__isnull=True))
                .filter(Q(user__in=users) | Q(assignee__in=users))
            )
        # channel_uid = params.get("channel", None)

        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        if "role" in params:
            search_pattern = '"role": "%s"' % (params["role"])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset=queryset)

        if "assigned" in params:
            sub_tasks = ToDo.sub_tasks.filter(
                assignee__in=users, network=network, created__gte=three_months
            )
            sub_tasks = self.filter_results(queryset=sub_tasks)
            parent_uids = sub_tasks.values_list("content_uid", flat=True)
            uids = chain(parent_uids, queryset.values_list("uid", flat=True))
            queryset = ToDo.objects.filter(network=network, uid__in=uids)
            queryset = queryset.distinct()

            # if 'date' in params:
            #     queryset = queryset.order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
        queryset = queryset.order_by("start_time", "to_time")

        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)


class ToDosDateFilterView(CountForDatesMixin):
    """
    Lists all the todos associated with the user.

    url: alpha/networks/<network_uid>/todocounts/


    """

    serializer_class = ToDoSerializer

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        from_date, end_date = self.get_dates(request)

        if isinstance(from_date, datetime):
            from_date = from_date.date()
        if isinstance(end_date, datetime):
            end_date = end_date.date()

        dates_list = []
        current_date = from_date
        while current_date <= end_date:
            dates_list.append(str(current_date))
            current_date += timedelta(days=1)

        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(user=self.user, network=network).first()
        if not member:
            raise ErrorPermissions()
        params = self.request.GET
        assigned_conditions = []
        filter_conditions = [Q(network=network)]

        if "status" in params:
            status = params.get("status")
            filter_conditions.append(Q(status=ToDo.Status.from_slug(status)))

        if "assigned" in params:
            assigned_conditions = [Q(assignee=self.user)]
            assigned_conditions.append(Q(assignee=None, user=self.user))
            assigned_conditions = reduce(lambda a, b: a | b, assigned_conditions)
        if 'assigned_to' in params:
            filter_conditions.append(
                Q(user=self.user) & ~Q(assignee=self.user) & Q(assignee__isnull=False)
            )
        if 'myteam' in params:
            user_ids = Member.objects.filter(network=network, manager=member).values_list("user", flat=True)
            filter_conditions.append(Q(user_id__in=user_ids) | Q(assignee_id__in=user_ids))

        if "project" in params:
            project_uid = params.get("project")
            if not Project.objects.filter(uid=project_uid).exists():
                raise ErrorBadRequest("invalid project uid")
            filter_conditions.append(Q(project_id=project_uid))
        if assigned_conditions:
            filter_conditions = reduce(lambda a, b: a & b, [assigned_conditions] + filter_conditions)
        elif filter_conditions:
            filter_conditions = reduce(lambda a, b: a & b, filter_conditions)

        tasks = ToDo.objects.filter(filter_conditions)

        daily_tasks = (
            tasks.filter(
                repeat_freequency__in=[
                    ToDo.RepeatCycles.DAILY.value,
                    ToDo.RepeatCycles.NONE.value,
                ],
                created__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("created"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        one_off_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.ONE_OFF.value,
                one_off__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("one_off"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )

        monthly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.MONTHLY.value,
                open_date__month__in=[from_date.month, end_date.month],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        weekly_tasks = (
            tasks.filter(
                repeat_freequency=ToDo.RepeatCycles.WEEKLY.value,
                open_date__year__in=[from_date.year, end_date.year],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )

        daily_tasks = list(daily_tasks)
        daily_tasks.extend(list(one_off_tasks))

        new_dict = {}
        for item in daily_tasks:
            key = str(item["date"].date())
            if key in dates_list:
                if key in new_dict:
                    new_dict[key] += item["created_count"]
                else:
                    new_dict[key] = item["created_count"]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task["date"]
                weekday = today.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                if start_of_week.date() < from_date:
                    start_of_week = from_date
                if end_of_week.date() > end_date:
                    end_of_week = end_date
                if isinstance(end_of_week, datetime):
                    end_of_week = end_of_week.date()
                if isinstance(start_of_week, datetime):
                    start_of_week = start_of_week.date()
                for i in range((end_of_week - start_of_week).days):
                    week_day = str(start_of_week + timedelta(days=i))
                    if week_day in dates_list:
                        if new_dict.get(week_day):
                            new_dict[week_day] += 1
                        else:
                            new_dict[week_day] = 1
        if monthly_tasks:
            for task in monthly_tasks:
                today = task["date"]
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month.date() < from_date:
                    start_of_month = from_date
                if end_of_month.date() > end_date:
                    end_of_month = end_date
                if isinstance(end_of_month, datetime):
                    end_of_month = end_of_month.date()
                if isinstance(start_of_month, datetime):
                    start_of_month = start_of_month.date()
                for i in range((end_of_month - start_of_month).days):
                    week_day = str(start_of_month + timedelta(days=i))
                    if week_day in dates_list:
                        if new_dict.get(week_day):
                            new_dict[week_day] += 1
                        else:
                            new_dict[week_day] = 1

        return JsonResponse(
            {
                "total_tasks": sum(new_dict.values()),
                "data": [
                    {"date": date, "created_count": count}
                    for date, count in new_dict.items()
                ]
            },
            status=200,
        )