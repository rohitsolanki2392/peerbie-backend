import logging
import ast
# import operator
# import math
from functools import reduce
from itertools import chain

from datetime import datetime, timedelta, date
import dateutil.parser as dparser
from django.db.models.functions.datetime import TruncDay
from dateutil.relativedelta import relativedelta
from django.db.models.aggregates import Count
# from decimal import Decimal

# from dateutil.relativedelta import relativedelta
# from dateutil.rrule import DAILY, rrule, MO, TU, WE, TH, FR
from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.models import User
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType
# from django.contrib.gis.geos import Point

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials, \
    ErrorContentArchived, ErrorNotFound
from api.views import BaseView

from posts.models import Post
from generic.models import Reminder, Section, SectionAttachments
from ..models import ToDo, Attachment, Project, Customer, Issue
from ..forms import ToDoForm
from ..serializers import ToDoSerializer

# from users.models import ContactInformation, Tag
from notifications.models import InAppNotificationType
from networks.models import Network, Member
from network_settings.models import Location as NetworkLocation
from folders.models import ToDoList, FolderContents
# from users.models import ActivityLog
from hashtags.models import HashTag
# from questions.models import Choice
from utils.views.branchio import generate_branch_io_share_url
# from posts.serializers import PostSerializer
from utils.helpers import validate_assign_reward
from issues.tasks import update_todo_relations

loger = logging.getLogger('todo')


class ToDoListView(BaseView):
    """
    Lists all the todos.

    type -- Filter todos by type slug.
    query -- Filter todos matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/todolists/<todolist_uid>/todos/

    form: todos.forms.ToDoForm

    """

    serializer_class = ToDoSerializer

    # def paginate(self, queryset, post=None):
    #     """Paginator for all views."""

    #     page = self.paginate_queryset(queryset)
    #     if page is not None:
    #         serializer = self.serializer_class(page, many=True)
    #         if self.paginator.offset == 0 and post:
    #             post = Post.objects.filter(uid=post.uid).annotate_for_user(self.user)[0]
    #             data = [PostSerializer(instance=post).data]
    #             data.extend(serializer.data)
    #             return self.get_paginated_response(data)
    #         else:
    #             return self.get_paginated_response(serializer.data)
    #     else:
    #         serializer = self.serializer_class(
    #             queryset, many=True)
    #     return Response(serializer.data)

    def get(self, request, todolist_uid):
        archived = request.GET.get('archived', False)
        if archived:
            todolists = ToDoList.archived_objects.only("uid", "network_id")
        else:
            todolists = ToDoList.active_objects.only("uid", "network_id")

        todolist = get_object_or_404(todolists, pk=todolist_uid)
        network = todolist.network_id

        # todo_uids = FolderContents.objects.filter(folder=todolist).values_list('content_uid', flat=True)
        if network:
            if self.member:
                member = self.member
            elif Member.objects.filter(network__pk=network, user=self.user).exists():
                member = Member.objects.filter(
                    network__pk=network, user=self.user).select_related('network', 'user').first()
                self.member = member
            else:
                raise ErrorCredentials()
            three_months = datetime.now() - timedelta(days=90)
            queryset = ToDo.objects.filter(
                folder=todolist, created__gte=three_months, network_id=network, visible_users__id=self.user.id)

            # author_todos = queryset.filter(user=self.user)

            projects = Project.active_objects.filter(
                network__pk=network, visible_users__id=self.user.id)
            #  | Project.active_objects.filter(
            # network=network, visible_users__id=self.user.id)

            queryset = queryset.filter(Q(project__isnull=True) | Q(project__in=projects) | Q(user=self.user))

            # if author_todos.exists():
            # queryset = author_todos | queryset.exclude(user=self.user)
        else:
            queryset = ToDo.objects.filter(folder=todolist, visible_users__id=self.user.id)

        queryset = self.filter_results(queryset).select_related(
            'assignee', 'folder', 'user', 'user__profile', 'channel', "network").prefetch_related(
            'user__profile__image', 'assignee__profile__image')

        queryset = queryset.annotate_for_user(self.user)

        # post = Post.objects.filter(
        #     author=todolist.user,
        #     collection_post=True, category=Category.objects.get(slug='status'),
        #     uid__in=todo_uids).first()
        # folder_contents = FolderContents.objects.filter(folder=todolist)
        # params = self.request.GET
        # filtered = any([i for i in params if i in filter_keys])
        # if post and not filtered:
        #     return self.paginate(queryset, post)

        return self.paginate(queryset)

    def filter_results(self, queryset):
        "Apply filter to the queryset"

        # sort_order = []
        params = self.request.GET
        sorting = False
        filter_conditions = []
        if params.get('type', None):
            filter_name = params.get('type', None)
            filter_conditions.append(Q(type=ToDo.Types.from_slug(filter_name)))

            # queryset = queryset.filter(type=ToDo.Types.from_slug(filter_name))

        # Fulltext filter
        if params.get('query', ''):
            query = params.get('query', '')

            filter_conditions.append(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(tags__name__icontains=query))

            # queryset = queryset.filter(
            #     Q(title__icontains=query) |
            #     Q(description__icontains=query) |
            #     Q(tags__name__icontains=query))
        if params.get('active_filter', ''):
            filter_conditions.append(
                Q(status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value,
                              ToDo.Status.PAUSED.value]))
        if params.get('assigned_to', ''):
            filter_conditions.append(
                Q(user=self.user) & ~Q(assignee=self.user) & Q(assignee__isnull=False)
            )

        channel = params.get('channel', None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))
            # queryset = queryset.filter(channel_id=channel)
        if 'today' in params:
            filter_conditions.append(Q(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date()))

            # queryset = queryset.filter(closed_date__date=datetime.now().date(), status=ToDo.Status.CLOSED.value)
        if 'past' in params:
            today = date.today()
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)

            end_of_month = today - timedelta(days=today.day)
            filter_conditions.append(
                Q(status=ToDo.Status.OPEN.value) &
                Q(repeat_cycle=ToDo.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
                Q(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
                Q(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
                Q(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
            # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
            #     Q(repeat_cycle=ToDo.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
            #     Q(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
            #     Q(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
            #     Q(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))

        if 'open' in params:
            filter_conditions.append(Q(status=ToDo.Status.OPEN.value))

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value)
        if 'priority' in params:
            priority = params.get('priority')
            filter_conditions.append(Q(priority=ToDo.PriorityType.from_slug(priority)))

            # queryset = queryset.filter(priority=ToDo.PriorityType.from_slug(priority))

        if 'assigned' in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)
        if 'closedDate' in params:
            closed_date = dparser.parse(params.get('closedDate'), fuzzy=True)
            filter_conditions.append(Q(closed_date__date=closed_date.date()))
            # queryset = queryset.filter(closed_date__date=closed_date.date())
        if 'completed' in params:
            filter_conditions.append(Q(closed_date__isnull=False))

            # queryset = queryset.filter(closed_date__isnull=False)
        if 'project' in params:
            filter_conditions.append(Q(project__slug=params.get('project')))

            # queryset = queryset.filter(project__slug=params.get('project'))
        if 'assigned_user' in params:
            filter_conditions.append(Q(assignee__username=params.get('assigned_user')))

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if 'status' in params:
            status = params.get('status')
            filter_conditions.append(Q(status=ToDo.Status.from_slug(status)))

            # queryset = queryset.filter(status=ToDow.Status.from_slug(status))

        if 'date' in params:
            sorting = True
            created_date = dparser.parse(params.get('date'), fuzzy=True)
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(created__date=created_date.date(), repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date.date(), repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
                Q(open_date__range=[start_of_month, end_of_month],
                  repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
                Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            queryset = queryset.distinct().order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
            return queryset

        if 'this_week' in params:
            sorting = True
            created_date = date.today()
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
                Q(open_date__range=[start_of_month, end_of_month],
                  repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
                Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            queryset = queryset.distinct().order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
            return queryset

        if 'next_week' in params:
            sorting = True
            today = date.today()
            created_date = today + timedelta(7 - today.isoweekday())
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(created__date=created_date, repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
                Q(one_off__date=created_date, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
                Q(open_date__range=[start_of_month, end_of_month],
                  repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
                Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value))
            queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
            queryset = queryset.distinct().order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
            return queryset
        if 'closed' in params:
            closed = params.get('closed')
            if closed == 'Today':
                filter_conditions.append(Q(closed_date__date=datetime.now().date()))
                # queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == 'Yesterday':
                filter_date = datetime.now() - timedelta(days=1)
                filter_conditions.append(Q(closed_date__date=filter_date.date()))
                # queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == 'Last Week':
                today = date.today()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday, weeks=1)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_week, end_of_week]))
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_week, end_of_week])
            elif closed == 'Last Month':
                today = date.today()
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_month, end_of_month]))
                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_month, end_of_month])
            elif closed == 'All Time':
                filter_conditions.append(Q(status=ToDo.Status.CLOSED.value))
                # queryset = queryset.filter(status=ToDo.Status.CLOSED.value)
        queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset

        if 'reminder' in params:
            uids = Reminder.objects.filter(
                user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
                content_type=ContentType.objects.get_for_model(ToDo)).values_list('content_uid', flat=True)
            queryset = ToDo.objects.filter(uid__in=uids).annotate_for_user(self.user)

        due_date = params.get('due_date', None)
        sort_priority = params.get('sort_priority', None)
        sort_name = params.get('sort_title', None)
        sort_status = params.get('sort_status', None)

        if due_date:
            sorting = True
            queryset = queryset.order_by('repeat_cycle')

        if sort_priority:
            sorting = True
            queryset = queryset.order_by('priority', 'repeat_cycle')

        if 'assignee' in params:
            sorting = True
            queryset = queryset.order_by('assignee__first_name', 'priority')

        if sort_name:
            sorting = True
            queryset = queryset.order_by('title')
        if sort_status:
            sorting = True
            queryset = queryset.order_by('status')
        if not sorting:
            queryset = queryset.distinct().order_by('repeat_cycle')
        return queryset

    def post(self, request, todolist_uid):

        valid_content_types = ['post', 'issue', 'customer']

        todolist = get_object_or_404(ToDoList.objects.all(), pk=todolist_uid)
        if todolist.archived:
            raise ErrorContentArchived()
        linked_issue = linked_post = customer = None
        assigned_users = []
        if self.user.is_authenticated:
            data = self.data.copy()
            parent_content_type = data.get('parent_content_type', None)
            parent_content_uid = data.get('parent_content_uid', None)
            if parent_content_type and not ContentType.objects.filter(model=parent_content_type).exists():
                raise ErrorBadRequest('Invalid parent_content_type sent')

            images = []
            if not request.META.get('HTTP_USER_AGENT', '') == 'Zapier':
                images = data.getlist('images', [])
                if len(images) == 1 and '|' in images[0]:
                    images = images[0].split('|')
                    data.pop("images")
                    data.setlist('images', images)
            parent = data.get('parent', None)
            if parent:
                if not ToDo.objects.filter(uid=parent).exists():
                    raise ErrorBadRequest('Invalid parent uid sent')
                else:
                    parent = ToDo.objects.filter(uid=parent).first()
            try:
                assigned_users = data.getlist('assigned_user')
            except:
                assigned_users = data.get('assigned_user', [])
            # if not assigned_users:
            #     assigned_users = [self.user.username]
            if isinstance(assigned_users, str):
                assigned_users = assigned_users.split(',')
            if len(assigned_users) == 1:
                assigned_users = assigned_users[0].split(',')
            if 'content_type' in data and data.get('content_type') not in valid_content_types:
                raise ErrorBadRequest('Invalid content_type, only post and issue allowed now.')
            if data.get('content_type') and not data.get('content_uid'):
                raise ErrorBadRequest('content_uid should be sent')
            if data.get('content_type') == 'post':
                if not Post.objects.filter(uid=data.get('content_uid')).exists():
                    raise ErrorBadRequest('Invalid content_type, content_uid pairs')
                else:
                    linked_post = Post.objects.filter(uid=data.get('content_uid')).first()
            if data.get('content_type') == 'issue':
                if not Issue.objects.filter(uid=data.get('content_uid')).exists():
                    raise ErrorBadRequest('Invalid content_type, content_uid pairs')
                else:
                    linked_issue = Issue.objects.filter(uid=data.get('content_uid')).first()
            if data.get('content_type') == 'customer':
                if not Customer.objects.filter(uid=data.get('content_uid')).exists():
                    raise ErrorBadRequest('Invalid content_type, content_uid pairs')
                else:
                    customer = Customer.objects.filter(uid=data.get('content_uid')).first()

            valid_assigned_users = []
            for username in assigned_users:
                username = username.strip()
                if not User.objects.filter(username=username).exists():
                    raise ErrorBadRequest('Invalid username %s in assigned_user' % username)
                else:
                    valid_assigned_users.append(User.objects.filter(username=username).first())

            data['assigned_user'] = None
            custom_privacy = data.get('custom_privacy', None)
            if data.get('network') and not Network.objects.filter(uid=data.get('network')).first():
                raise ErrorBadRequest('Invalid Network')

            form = ToDoForm(data)
            attachment_type = data.get('attachment_type', None)

            if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
            if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.URL.value and not data.get('url'):
                    raise ErrorBadRequest('url should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                    raise ErrorBadRequest('location should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                    raise ErrorBadRequest('member should be specified')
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
                    todo.content_type = ContentType.objects.get(model=parent_content_type)
                    todo.content_uid = parent_content_uid
                    todo.type = ToDo.Types.SUB_TASK.value

                if data.get('network'):
                    network = Network.objects.filter(uid=data.get('network')).first()
                    todo.network = network
                    self.network = network
                if not data.get('status', None):
                    todo.status = ToDo.Status.OPEN.value
                todo.network = todolist.network
                if data.get('closed_date'):
                    closed_date = dparser.parse(data.get('closed_date'), fuzzy=True)
                    todo.closed_date = closed_date
                if 'priority' not in data:
                    todo.priority = ToDo.PriorityType.NONE.value
                if 'number_of_opens' in data and data['number_of_opens'].isdigit():
                    todo.number_of_opens = data.get('number_of_opens')
                todo.saved_from = 'issues/views/todos/ln:436'
                todo.save()
                image_saved = False
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(todo)

                if attachment_type:
                    if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.URL.value:
                        form.save_url(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.LOCATION.value:
                        form.save_location(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.MEMBER.value:
                        form.save_member(todo)
                    else:
                        form.save_attachment(todo, attachment_type)

                if custom_privacy:
                    todo.custom_privacy = custom_privacy

                if self.data.get('content_privacy', None):
                    todo.content_privacy = self.data.get('content_privacy')
                if 'hashtags' in data:
                    for hashtag in data['hashtags'].split(','):
                        hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=todo.network)[0]
                        if hashtag not in todo.tags.all():
                            todo.tags.add(hashtag)

                if 'mentioned_users' in data:
                    for mentioned_user in data.get('mentioned_users').split(','):
                        mentioned_user = mentioned_user.strip()
                        if User.objects.filter(username=mentioned_user).exists():
                            user = User.objects.get(username=mentioned_user)
                            if user not in todo.mentioned_users.all():
                                todo.mentioned_users.add(user)
                multiple_todos_uids = [todo.uid]

                multiple_todos = [todo]
                if valid_assigned_users:
                    assigned_user = valid_assigned_users.pop()
                    todo.assignee = assigned_user
                    todo.saved_from = 'issues/views/todos/ln:483'
                    todo.save()
                    if todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(slug='todo-assigned')
                        todo.create_inappnotifications(self.user, inappnotification_type)
                    foldercontent = FolderContents(folder=todolist, content=todo, user=assigned_user)
                    foldercontent.save()

                todo.share_url = generate_branch_io_share_url(todo)
                todo.folder = todolist
                member_id = self.member.uid if self.member else None
                validate_assign_reward.delay(instance_id=todo.uid, instance_type='ToDo', slug='add-todo',
                                             member_id=member_id, user_id=self.user.id,
                                             network_id=todo.network_id)
                todo.saved_from = 'issues/views/todos/ln:497'
                todo.save()

                for assigned_user in valid_assigned_users:
                    new_todo = todo
                    new_todo.pk = None
                    new_todo.assignee = assigned_user
                    new_todo.save()
                    new_todo.share_url = generate_branch_io_share_url(new_todo)
                    new_todo.saved_from = 'issues/views/todos/ln:506'
                    new_todo.save()
                    multiple_todos_uids.append(new_todo.uid)
                    image_saved = False
                    attachment_type = data.get('attachment_type', None)
                    if data.get('images', None):
                        image_saved = True
                        form.save_m2m(new_todo)

                    if attachment_type:
                        if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.PHOTO.value:
                            if not image_saved:
                                form.save_m2m(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.URL.value:
                            form.save_url(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.LOCATION.value:
                            form.save_location(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.MEMBER.value:
                            form.save_member(new_todo)
                        else:
                            form.save_attachment(new_todo, attachment_type)
                    foldercontent = FolderContents(folder=todolist, content=new_todo, user=assigned_user)
                    foldercontent.save()

                    if new_todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(slug='todo-assigned')
                        new_todo.create_inappnotifications(self.user, inappnotification_type)
                    multiple_todos.append(new_todo)
                if todolist and todolist.post:
                    post = todolist.post
                    post.summarized['todolist'] = post.get_todolist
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

                inappnotification_type = InAppNotificationType.objects.get(slug='new-todo')
                for p in multiple_todos:
                    if todolist.visible:
                        if not p.assignee:
                            p.create_inappnotifications(self.user, inappnotification_type)
                serializer = ToDoSerializer(instance=todo)
                response = serializer.data
                response['multiple_todos'] = multiple_todos_uids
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

    serializer_class = ToDoSerializer

    def get(self, request, todo_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            todo = ToDo.objects.filter(uid=todo_uid).first()
            if not todo:
                raise ErrorNotFound()
            # if todo.user == self.user:
            #     serializer = ToDoSerializer(instance=todo)
            #     return Response(serializer.data, status=status.HTTP_200_OK)
            queryset = ToDo.objects.filter(uid=todo_uid, visible_users__id=self.user.id).annotate_for_user(self.user)
            todo = queryset.first()
            if not todo:
                raise ErrorPermissions()
            serializer = ToDoSerializer(instance=todo).data
            if 'project' in serializer and todo.project:
                serializer['project']['custom_privacy'] = todo.project.formatted_custom_privacy
                serializer['project']['content_privacy'] = todo.project.content_privacy
                serializer['project']['channel'] = todo.project.channel.simplified if todo.project.channel else None
                serializer['comment_count'] = todo.comments.count()
            return Response(serializer, status=status.HTTP_200_OK)

    def put(self, request, todo_uid):
        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)
        todo.delete_from_cache()
        todolist = None
        assigned_user = None
        old_status = ToDo.Status.to_slug(todo.status)
        # self.check_resource_ownership(todo)
        data = self.data
        todo_status = data.get('status')
        # outcome = data.get('outcome')

        elapsed_time = data.get('elapsed_time', None)
        if not todo_status:
            raise ErrorBadRequest('Please include status')
        if 'products' in data:
            data.pop('products')
        member = Member.objects.filter(user=self.user, network=todo.network).first()

        content_privacy = data.get('content_privacy', None)
        custom_privacy = data.get('custom_privacy', None)
        parent_content_type = data.get('parent_content_type', None)
        parent_content_uid = data.get('parent_content_uid', None)
        if parent_content_type and not ContentType.objects.filter(model=parent_content_type).exists():
            raise ErrorBadRequest('Invalid parent_content_type sent')

        images = data.getlist('images', [])
        channel = data.get('channel', None)
        data['channel'] = channel
        todolist_uid = data.get('todolist_uid', None)
        project = data.get('project')
        estimate = data.get('estimate', 0)
        if estimate and len(estimate) > 5:
            if "." in estimate:
                a, b = estimate.split(".")
                estimate = "%s.%s" % (a[:3], b[:2])
            else:
                estimate = estimate[:3]
        data["estimate"] = estimate

        if todolist_uid:
            archived = request.GET.get('archived', False)
            if archived:
                todolists = ToDoList.archived_objects
            else:
                todolists = ToDoList.active_objects

            if todolist_uid:
                if not todolists.filter(uid=todolist_uid).exists():
                    raise ErrorBadRequest('Invalid todolistUid')
                else:
                    todolist = todolists.filter(uid=todolist_uid).first()
        if len(images) == 1 and '|' in images[0]:
            images = images[0].split('|')
            data.pop("images")
            data.setlist('images', images)
        attachment_type = self.data.get('attachment_type', None)
        if 'assigned_user' in data:
            if not User.objects.filter(username=data.get('assigned_user')).exists():
                raise ErrorBadRequest('Invalid assignedUser')
            else:
                assigned_user = User.objects.filter(username=data.get('assigned_user')).first()
        if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
        if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
            raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
        if attachment_type:
            if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.URL.value and not data.get('url'):
                raise ErrorBadRequest('url should be specified')
            elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                raise ErrorBadRequest('location should be specified')
            elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                    Attachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                raise ErrorBadRequest('member should be specified')

        form = ToDoForm(data, instance=todo)
        if form.is_valid():
            todo = form.save()
            todo.content_privacy = content_privacy
            todo.custom_privacy = custom_privacy
            if not channel:
                todo.channel = None
            if elapsed_time:
                todo.elapsed_time = elapsed_time
            todo.assignee = assigned_user
            if data.get('closed_date'):
                closed_date = dparser.parse(data.get('closed_date'), fuzzy=True)
                todo.closed_date = closed_date

            if todo.status == ToDo.Status.OPEN.value:
                # todo.update_due_time
                todo.closed_date = None
            if todo.repeat_freequency:
                todo.set_one_off
            else:
                todo.repeat_time = None
            if not project:
                todo.project = None
            if not data.get('estimated_time') and not todo.status == ToDo.Status.CLOSED.value:
                # fix estimated time gets none while closing task
                todo.estimated_time = None
            if not data.get('start_time'):
                todo.start_time = None
            if parent_content_type and parent_content_uid:
                todo.content_type = ContentType.objects.get(model=parent_content_type)
                todo.content_uid = parent_content_uid
                todo.type = ToDo.Types.SUB_TASK.value
            if todo_status == 'closed':
                todo.status = ToDo.Status.CLOSED.value
                todo.closed_date = datetime.now()
                if todo.in_progress_date:
                    in_progress_date = todo.in_progress_date
                    elapsed = todo.closed_date - in_progress_date
                    if todo.paused_time:
                        elapsed = elapsed - todo.paused_time
                    todo.elapsed_time = '%s.%s' % (elapsed.seconds // 3600, (elapsed.seconds // 60) % 60)
                if not todo.estimate and todo.elapsed_time:
                    todo.estimate = todo.elapsed_time
            # todo.saved_from = 'issues/views/todos/ln:681'
            if todo.status == ToDo.Status.IN_PROGRESS.value:
                if old_status == 'open':
                    todo.in_progress_date = datetime.now()
                elif old_status == 'paused' and todo.paused_date:
                    if todo.paused_time:
                        todo.paused_time += datetime.now() - todo.paused_date
                    else:
                        todo.paused_time = datetime.now() - todo.paused_date
            elif todo.status == ToDo.Status.PAUSED.value:
                todo.paused_date = datetime.now()
            todo.tags.remove()
            if 'hashtags' in data:
                for hashtag in data['hashtags'].split(','):
                    hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=todo.network)[0]
                    if hashtag not in todo.tags.all():
                        todo.tags.add(hashtag)
            if 'mentioned_users' in data:
                for mentioned_user in data.get('mentioned_users').split(','):
                    mentioned_user = mentioned_user.strip()
                    if User.objects.filter(username=mentioned_user).exists():
                        user = User.objects.get(username=mentioned_user)
                        if user not in todo.mentioned_users.all():
                            todo.mentioned_users.add(user)
            if 'number_of_opens' in data and data['number_of_opens'].isdigit():
                todo.number_of_opens = data.get('number_of_opens')
            todolist = todolist or todo.folder
            todo.folder = todolist

            todo.save()
            image_saved = False
            if self.data.get('images', None):
                image_saved = True
                form.save_m2m(todo)

            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.PHOTO.value:
                    if not image_saved:
                        form.save_m2m(todo)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.URL.value:
                    form.save_url(todo)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) ==\
                        Attachment.AttachmentTypes.LOCATION.value:
                    form.save_location(todo)
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == Attachment.AttachmentTypes.MEMBER.value:
                    form.save_member(todo)
                else:
                    form.save_attachment(todo, attachment_type)
            update_todo_relations.delay(todo_uid, image_saved, attachment_type, str(member.uid))
            todo.delete_from_cache()
            serializer = ToDoSerializer(instance=todo)

            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, todo):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if todo.network:
            member = Member.objects.filter(user=self.user, network=todo.network).first()

        if todo.channel and self.user == todo.channel.moderator:
            return True

        if self.user == todo.user or (todo.network and self.user == todo.network.admin) or\
                (member and member.type == Member.Types.Admin.value):
            return
        raise ErrorPermissions()

    def delete(self, request, todo_uid):
        todo = get_object_or_404(ToDo.all_objects.all(), pk=todo_uid)

        self.check_access(todo)
        if request.GET.get('delete_all'):
            ToDo.objects.filter(
                already_repeated=True, title=todo.title,
                user=todo.user, network=todo.network).delete()
        if request.GET.get('delete_future'):
            ToDo.objects.filter(
                title=todo.title,
                user=todo.user, network=todo.network).delete()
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
        user = get_object_or_404(User, username=username)
        params = self.request.GET
        query = params.get('query', '')
        if query and len(query) < 3:
            return self.paginate(ToDo.objects.none())

        # todolists = None
        network = params.get('network', None)
        if network:
            try:
                network = get_object_or_404(Network, uid=network)
            except:
                raise ErrorBadRequest('Invalid network uid')
        else:
            network = self.network
        if not network:
            raise ErrorBadRequest('network should be included')
        member = Member.objects.filter(user=user, network=network).first()
        if not member:
            raise ErrorPermissions()
        three_months = datetime.now() - timedelta(days=90)
        if 'assigned_to' not in params:
            queryset = ToDo.objects.filter(
                network=network, created__gte=three_months).filter(
                Q(folder__archived=False) | Q(folder__isnull=True)).filter(
                Q(user=user) | Q(assignee=user)).exclude(
                ~Q(assignee=user) & Q(assignee__isnull=False))
        else:
            queryset = ToDo.objects.filter(
                network=network, created__gte=three_months).filter(
                Q(folder__archived=False) | Q(folder__isnull=True)).filter(
                Q(user=user) | Q(assignee=user))
        # channel_uid = params.get("channel", None)

        # queryset = get_privacy_filtered_results(member, queryset, self.user, channel_uid)
        if 'role' in params:
            search_pattern = '"role": "%s"' % (params['role'])
            queryset = queryset.filter(content_privacy__icontains=search_pattern)

        queryset = queryset.distinct()
        queryset = self.filter_results(queryset=queryset)

        if 'assigned' in params:
            sub_tasks = ToDo.sub_tasks.filter(
                assignee=self.user, network=network)
            sub_tasks = self.filter_results(queryset=sub_tasks)
            parent_uids = sub_tasks.values_list('content_uid', flat=True)
            uids = chain(parent_uids, queryset.values_list('uid', flat=True))
            queryset = ToDo.objects.filter(network=network, uid__in=uids)
            queryset = queryset.distinct()
            if 'date' in params:
                queryset = queryset.order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')

        queryset = queryset.annotate_for_user(user)
        return self.paginate(queryset)

    # def filter_results(self, queryset):

    #     params = self.request.GET
    #     sorting = False
    #     today = date.today()

    #     filter_name = params.get('type', None)
    #     filter_conditions = []
    #     if filter_name:
    #         filter_conditions.append(Q(type=ToDo.Types.from_slug(filter_name)))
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
    #         weekday = today.weekday()
    #         start_delta = timedelta(days=weekday, weeks=1)
    #         start_of_week = today - start_delta
    #         end_of_week = start_of_week + timedelta(days=5)

    #         end_of_month = today - timedelta(days=today.day)
    #         filter_conditions.append(
    #             Q(status=ToDo.Status.OPEN.value) &
    #             Q(repeat_cycle=ToDo.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
    #             Q(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
    #             Q(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
    #             Q(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))

    #         # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
    #         #     Q(repeat_cycle=ToDo.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
    #         #     Q(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
    #         #     Q(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
    #         #     Q(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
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
    #         filter_conditions.append(Q(priority=ToDo.PriorityType.from_slug(priority)))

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
    #     if 'start_day' in params:
    #         # Add additional conditions here
    #         filter_conditions.append(Q(Q(one_off__isnull=True) | Q(one_off__date__lte=today)))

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
    #             Q(open_date__range=[start_of_month, end_of_month], status=ToDo.Status.OPEN.value,
    #               repeat_cycle=Issue.RepeatCycles.MONTHLY.value) |
    #             Q(open_date__range=[start_of_week, end_of_week],
    #               status=ToDo.Status.OPEN.value,
    #               repeat_cycle=Issue.RepeatCycles.WEEKLY.value) |
    #             Q(closed_date__date=created_date.date()))
    #        queryset = queryset.filter(
    #            reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
    #         queryset = queryset.distinct().order_by('status', 'estimated_time', 'one_off', 'repeat_cycle', 'folder')
    #         return queryset
    #     queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
    #     if 'reminder' in params:
    #         uids = Reminder.objects.filter(
    #             user=self.user, content_uid__in=queryset.values_list('uid', flat=True),
    #             content_type=ContentType.objects.get_for_model(ToDo)).values_list('content_uid', flat=True)
    #         queryset = ToDo.objects.filter(uid__in=uids).annotate_for_user(self.user)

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
    #         queryset = queryset.distinct().order_by('repeat_cycle', 'folder', 'status')
    #     return queryset

    def post(self, request, username):

        valid_content_types = ['post', 'issue', 'customer']

        linked_issue = linked_post = None
        assigned_users = []
        if self.user.is_authenticated:
            data = self.data.copy()
            images = data.getlist('images', [])
            parent = data.get('parent', None)

            parent_content_type = data.get('parent_content_type', None)
            parent_content_uid = data.get('parent_content_uid', None)
            if parent_content_type and not ContentType.objects.filter(model=parent_content_type).exists():
                raise ErrorBadRequest('Invalid parent_content_type sent')

            if parent:
                if not ToDo.objects.filter(uid=parent).exists():
                    raise ErrorBadRequest('Invalid parent uid sent')
                else:
                    parent = ToDo.objects.filter(uid=parent).first()
            if len(images) == 1 and '|' in images[0]:
                images = images[0].split('|')
                data.pop("images")
                data.setlist('images', images)
            if not data.get('network'):
                raise ErrorBadRequest('Network uid not in params')

            try:
                assigned_users = data.getlist('assigned_user')
            except:
                assigned_users = data.get('assigned_user', None)
            if isinstance(assigned_users, str):
                assigned_users = assigned_users.split(',')
            if len(assigned_users) == 1:
                assigned_users = assigned_users[0].split(',')
            if 'content_type' in data and data.get('content_type') not in valid_content_types:
                raise ErrorBadRequest('Invalid content_type, only post and issue allowed now.')
            if data.get('content_type') and not data.get('content_uid'):
                raise ErrorBadRequest('content_uid should be sent')
            if data.get('content_type') == 'post':
                if not Post.objects.filter(uid=data.get('content_uid')).exists():
                    raise ErrorBadRequest('Invalid content_type, content_uid pairs')
                else:
                    linked_post = Post.objects.filter(uid=data.get('content_uid')).first()
            if data.get('content_type') == 'issue':
                if not Issue.objects.filter(uid=data.get('content_uid')).exists():
                    raise ErrorBadRequest('Invalid content_type, content_uid pairs')
                else:
                    linked_issue = Issue.objects.filter(uid=data.get('content_uid')).first()

            valid_assigned_users = []
            for username in assigned_users:
                username = username.strip()
                if not User.objects.filter(username=username).exists():
                    raise ErrorBadRequest('Invalid username %s in assigned_user' % username)
                else:
                    valid_assigned_users.append(User.objects.filter(username=username).first())

            data['assigned_user'] = None
            custom_privacy = data.get('custom_privacy', None)
            if data.get('network') and not Network.objects.filter(uid=data.get('network')).first():
                raise ErrorBadRequest('Invalid Network')

            form = ToDoForm(data)
            attachment_type = data.get('attachment_type', None)

            if 'location' in data and not NetworkLocation.objects.filter(uid=data.get('location')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid location") % data.get('location'))
            if 'member' in data and not Member.objects.filter(uid=data.get('member')).exists():
                raise ErrorBadRequest(_("'%s' is not a valid member uid") % data.get('member'))
            if attachment_type:
                if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.URL.value and not data.get('url'):
                    raise ErrorBadRequest('url should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.LOCATION.value and not data.get('location'):
                    raise ErrorBadRequest('location should be specified')
                elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                        Attachment.AttachmentTypes.MEMBER.value and not data.get('member'):
                    raise ErrorBadRequest('member should be specified')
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

                if data.get('network'):
                    network = Network.objects.filter(uid=data.get('network')).first()
                    todo.network = network
                    self.network = network
                if not data.get('status', None):
                    todo.status = ToDo.Status.OPEN.value
                if data.get('closed_date'):
                    closed_date = dparser.parse(data.get('closed_date'), fuzzy=True)
                    todo.closed_date = closed_date
                if 'priority' not in data:
                    todo.priority = ToDo.PriorityType.NONE.value
                if 'number_of_opens' in data and data['number_of_opens'].isdigit():
                    todo.number_of_opens = data.get('number_of_opens')
                if parent_content_type and parent_content_uid:
                    todo.content_type = ContentType.objects.get(model=parent_content_type)
                    todo.content_uid = parent_content_uid
                    todo.type = ToDo.Types.SUB_TASK.value
                todo.saved_from = 'issues/views/todos/ln:1171'
                todo.save()
                image_saved = False
                if data.get('images', None):
                    image_saved = True
                    form.save_m2m(todo)

                if attachment_type:
                    if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.PHOTO.value:
                        if not image_saved:
                            form.save_m2m(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.URL.value:
                        form.save_url(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.LOCATION.value:
                        form.save_location(todo)
                    elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                            Attachment.AttachmentTypes.MEMBER.value:
                        form.save_member(todo)
                    else:
                        form.save_attachment(todo, attachment_type)

                if custom_privacy:
                    todo.custom_privacy = custom_privacy

                if self.data.get('content_privacy', None):
                    todo.content_privacy = self.data.get('content_privacy')
                if 'hashtags' in data:
                    for hashtag in data['hashtags'].split(','):
                        hashtag = HashTag.objects.get_or_create(name=hashtag.strip(), network=todo.network)[0]
                        if hashtag not in todo.tags.all():
                            todo.tags.add(hashtag)

                if 'mentioned_users' in data:
                    for mentioned_user in data.get('mentioned_users').split(','):
                        mentioned_user = mentioned_user.strip()
                        if User.objects.filter(username=mentioned_user).exists():
                            user = User.objects.get(username=mentioned_user)
                            if user not in todo.mentioned_users.all():
                                todo.mentioned_users.add(user)

                multiple_todos = [todo]
                multiple_todos_uids = [todo.uid]
                if valid_assigned_users:
                    assigned_user = valid_assigned_users.pop()
                    todo.assignee = assigned_user
                    todo.saved_from = 'issues/views/todos/ln:1218'
                    todo.save()
                    if todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(slug='todo-assigned')
                        todo.create_inappnotifications(self.user, inappnotification_type)

                todo.share_url = generate_branch_io_share_url(todo)
                member_id = self.member.uid if self.member else None
                validate_assign_reward.delay(instance_id=todo.uid, instance_type='ToDo', slug='add-todo',
                                             member_id=member_id, user_id=self.user.id,
                                             network_id=todo.network_id)
                todo.saved_from = 'issues/views/todos/ln:1229'
                todo.save()

                for assigned_user in valid_assigned_users:
                    new_todo = todo
                    new_todo.pk = None
                    new_todo.assignee = assigned_user
                    new_todo.save()
                    new_todo.share_url = generate_branch_io_share_url(new_todo)
                    new_todo.saved_from = 'issues/views/todos/ln:1238'
                    new_todo.save()
                    multiple_todos_uids.append(new_todo.uid)
                    image_saved = False
                    attachment_type = data.get('attachment_type', None)
                    if data.get('images', None):
                        image_saved = True
                        form.save_m2m(new_todo)

                    if attachment_type:
                        if Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.PHOTO.value:
                            if not image_saved:
                                form.save_m2m(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.URL.value:
                            form.save_url(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.LOCATION.value:
                            form.save_location(new_todo)
                        elif Attachment.AttachmentTypes.from_slug(attachment_type) == \
                                Attachment.AttachmentTypes.MEMBER.value:
                            form.save_member(new_todo)
                        else:
                            form.save_attachment(new_todo, attachment_type)

                    if new_todo.assignee != self.user:
                        inappnotification_type = InAppNotificationType.objects.get(slug='todo-assigned')
                        new_todo.create_inappnotifications(self.user, inappnotification_type)
                    multiple_todos.append(new_todo)

                if todo.project:
                    todo.project.delete_from_cache()
                    for post in todo.project.post_set.all():
                        post.delete_from_cache()

                inappnotification_type = InAppNotificationType.objects.get(slug='new-todo')
                for p in multiple_todos:
                    if not p.assignee:
                        p.create_inappnotifications(self.user, inappnotification_type)
                serializer = ToDoSerializer(instance=todo)
                response = serializer.data
                response['multiple_todos'] = multiple_todos_uids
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

        from_date = request.GET.get('from_date', None)
        end_date = request.GET.get('end_date', None)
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
        # today = date.today()
        # end_of_month = today + relativedelta(day=1, months=+1, days=-1)
        # start_of_month = today + relativedelta(day=1)

        # weekday = today.weekday()
        # start_delta = timedelta(days=weekday)
        # start_of_week = today - start_delta
        # end_of_week = start_of_week + timedelta(days=5)

        archived = request.GET.get('archived', False)
        if archived:
            todolists = ToDoList.archived_objects
        else:
            todolists = ToDoList.active_objects

        todolist = get_object_or_404(todolists, pk=todolist_uid)

        tasks = ToDo.objects.filter(folder=todolist, status=ToDo.Status.OPEN.value)
        daily_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.DAILY.value,
                                   created__date__range=[from_date, end_date]).annotate(
            date=TruncDay('created')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        one_off_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
                                     one_off__date__range=[from_date, end_date]).annotate(
            date=TruncDay('one_off')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")

        monthly_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value,
                                     open_date__date__range=[from_date, end_date]).annotate(
            date=TruncDay('open_date')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        weekly_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value,
                                    open_date__date__range=[from_date, end_date]).annotate(
            date=TruncDay('open_date')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")

        daily_tasks = list(daily_tasks)
        daily_tasks.extend(list(one_off_tasks))

        new_dict = {}
        for item in daily_tasks:
            if new_dict.get(item['date']):
                new_dict[item['date']] = new_dict.get(item['date']) + item['created_count']
            else:
                new_dict[item['date']] = item['created_count']
        if weekly_tasks:
            for task in weekly_tasks:
                today = task['date']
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
                today = task['date']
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

        return JsonResponse({
            "data": [{'date': date, 'created_count': count} for date, count in new_dict.items()]},
            status=200)


class ProjectToDoCountForDatesView(CountForDatesMixin):
        """
        Lists all the todolists associated with the user.

        url: alpha/projects/<project_uid>/todocounts/


        """

        serializer_class = ToDoSerializer

        def get(self, request, project_uid):
            if not self.user.is_authenticated:
                raise ErrorPermissions()
            archived = request.GET.get('archived', False)
            if archived:
                projects = Project.archived_objects
            else:
                projects = Project.active_objects
            project = get_object_or_404(projects, pk=project_uid)
            issue_status = request.GET.get('status', 'open')
            try:
                issue_status = ToDo.Status.from_slug(issue_status)
            except KeyError:
                raise ErrorBadRequest("Status must be in {0}".format(",".join(ToDo.Status.as_slugs())))
            from_date, end_date = self.get_dates(request)
            tasks = ToDo.objects.filter(project=project, status=issue_status)
            daily_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.DAILY.value,
                                       created__date__range=[from_date, end_date]).annotate(
                date=TruncDay('created')).values("date").annotate(
                created_count=Count('uid')).order_by("-date")
            one_off_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
                                         one_off__date__range=[from_date, end_date]).annotate(
                date=TruncDay('one_off')).values("date").annotate(
                created_count=Count('uid')).order_by("-date")
            monthly_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.MONTHLY.value,
                                         open_date__date__range=[from_date, end_date]).annotate(
                date=TruncDay('open_date')).values("date").annotate(
                created_count=Count('uid')).order_by("-date")
            weekly_tasks = tasks.filter(repeat_cycle=ToDo.RepeatCycles.WEEKLY.value,
                                        open_date__date__range=[from_date, end_date]).annotate(
                date=TruncDay('open_date')).values("date").annotate(
                created_count=Count('uid')).order_by("-date")

            extra_lists = []
            if daily_tasks:
                for dtask in daily_tasks:
                    for otask in one_off_tasks:
                        if otask['date'] == dtask['date']:
                            dtask['created_count'] += otask['created_count']
                        else:
                            extra_lists.append({'date': otask['date'], 'created_count': otask['created_count']})
            elif one_off_tasks:
                for otask in one_off_tasks:
                    extra_lists.append({'date': otask['date'], 'created_count': otask['created_count']})

            daily_tasks = list(daily_tasks)
            daily_tasks.extend(extra_lists)
            dates = [i['date'].date() for i in daily_tasks]
            if weekly_tasks:
                for task in weekly_tasks:
                    today = task['date']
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
                            daily_tasks.append({'date': week_day, 'created_count': 1})
            if monthly_tasks:
                for task in monthly_tasks:
                    today = task['date']
                    end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                    start_of_month = today + relativedelta(day=1)
                    if start_of_month.date() < from_date:
                        start_of_month = from_date
                    if end_of_month.date() > end_date:
                        end_of_month = end_date
                    for i in range((end_of_month - start_of_month).days):
                        week_day = start_of_month + timedelta(days=i)
                        if week_day not in dates:
                            daily_tasks.append({'date': week_day, 'created_count': 1})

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
            visible_users__id=self.user.id,
            content_type=ContentType.objects.get_for_model(todo),
            content_uid=todo_uid)
        if request.GET.get('remove_section_tasks'):
            sections = Section.objects.filter(todo=todo)
            section_sub_tasks_uids = SectionAttachments.objects.filter(
                section__in=sections).values_list('todo_id', flat=True)
            queryset = queryset.exclude(uid__in=section_sub_tasks_uids)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = self.filter_results(queryset).select_related(
            'assignee', 'folder', 'user', 'user__profile', 'channel', "network").prefetch_related(
            'user__profile__image', 'assignee__profile__image')
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset.order_by('order'))


class SectionToDosListView(ToDoListView):

    serializer_class = ToDoSerializer

    def get(self, request, section_uid):
        section = get_object_or_404(Section, pk=section_uid)
        params = request.GET
        queryset = []
        # filter_conditions = []
        # items = ['assigned_user', 'status', 'assigned']

        todo_uids = SectionAttachments.objects.filter(
            section=section).order_by('order').values_list('todo_id', flat=True)
        queryset = ToDo.all_objects.filter(uid__in=todo_uids)
        queryset = self.filter_results(queryset=queryset)

        if not any(x for x in params.keys() if x.startswith('sort')):
            queryset = [ToDo.all_objects.filter(
                uid=i.todo_id).annotate_for_user(
                self.user).first() for i in SectionAttachments.objects.filter(
                section=section,
                todo_id__in=queryset.values_list(
                    'uid', flat=True)).order_by('order') if i.todo]
        else:
            queryset = queryset.annotate_for_user(self.user)

        return self.paginate(queryset)


class ToDoSubTasksOrderView(BaseView):

    def post(self, request, todo_uid):
        todo = get_object_or_404(ToDo, pk=todo_uid)
        data = self.data.copy()
        contents = data.get('contents', '{}')
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest('Invalid contents')
        if contents:
            for item in contents:
                if ToDo.sub_tasks.filter(uid=item['uid']).exists():
                    sub_task = ToDo.sub_tasks.get(uid=item['uid'])
                    if sub_task.content == todo:
                        sub_task.order = int(item['order'])
                        sub_task.saved_from = 'networks/views/networks/ln:310'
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
            section.name = section.name + '(Copy)'
            section.slug = section.slug + '-copy'
            section.save()
            section_uid_maps[old_uid] = section.uid

        for sub_task in ToDo.sub_tasks.filter(content_uid=todo.uid):
            old_sub_task_id = sub_task.uid
            sub_task.pk = None
            sub_task.status = ToDo.Status.OPEN.value
            sub_task.title = sub_task.title + '(Copy)'
            sub_task.reset
            sub_task.save()
            sub_task_uids.append(sub_task.uid)
            for sa in SectionAttachments.objects.filter(section__todo=todo, todo_id=old_sub_task_id):
                if sa.section_id in section_uid_maps:
                    sa.section_id = section_uid_maps[sa.section_id]
                    sa.todo = sub_task
                    sa.pk = None
                    sa.save()
        section_attachments = SectionAttachments.objects.filter(todo=todo)

        todo.pk = None
        todo.title = todo.title + '(Copy)'
        todo.status = ToDo.Status.OPEN.value
        todo.reset
        todo.save()
        for attachment in section_attachments:
            attachment.pk = None
            attachment.todo = todo
            attachment.save()
        todo = ToDo.all_objects.get(uid=todo.uid)
        ToDo.sub_tasks.filter(content_uid=todo_uid, uid__in=sub_task_uids).update(content_uid=todo.uid)
        Section.objects.filter(uid__in=section_uid_maps.values()).update(todo=todo)

        serializer = ToDoSerializer(instance=todo)

        return Response(serializer.data, status=status.HTTP_200_OK)


class ToDoCountsForStartDay(BaseView):

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        all_todos = ToDo.objects.filter(
            network = network).filter(
            Q(user=self.user) | Q(assignee=self.user)).exclude(
            ~Q(assignee=self.user) & Q(assignee__isnull=False))
        queryset = all_todos.filter(status=ToDo.Status.OPEN.value)

        created_date = datetime.now()
        end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
        start_of_month = created_date + relativedelta(day=1)

        weekday = created_date.weekday()
        start_delta = timedelta(days=weekday)
        start_of_week = created_date - start_delta
        end_of_week = start_of_week + timedelta(days=5)

        current_tasks = queryset.filter(
            Q(created__date=created_date.date(), repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            Q(one_off__date=created_date.date(), repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            Q(open_date__range=[start_of_month, end_of_month],
              repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            Q(open_date__range=[start_of_week, end_of_week], repeat_cycle=ToDo.RepeatCycles.WEEKLY.value)).count()

        last_month_end = start_of_month - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)

        start_of_last_week = created_date - start_delta - timedelta(days=7)
        end_of_last_week = start_of_last_week + timedelta(days=5)

        past_tasks = queryset.filter(
            Q(created__date__lt=created_date.date(), repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            Q(one_off__date__lt=created_date.date(), repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            Q(open_date__range=[last_month_start, last_month_end],
              repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            Q(open_date__range=[start_of_last_week, end_of_last_week],
              repeat_cycle=ToDo.RepeatCycles.WEEKLY.value)).count()

        start_of_next_month = end_of_month + timedelta(days=1)
        end_of_next_month = start_of_next_month + relativedelta(day=1, months=+1, days=-1)

        start_of_next_week = start_of_week + timedelta(days=7)
        end_of_next_week = start_of_next_week + timedelta(days=5)

        future_tasks = queryset.filter(
            Q(created__date__gt=created_date.date(), repeat_cycle=ToDo.RepeatCycles.DAILY.value) |
            Q(one_off__date__gt=created_date.date(), repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value) |
            Q(open_date__range=[start_of_next_month, end_of_next_month],
              repeat_cycle=ToDo.RepeatCycles.MONTHLY.value) |
            Q(open_date__range=[start_of_next_week, end_of_next_week],
              repeat_cycle=ToDo.RepeatCycles.WEEKLY.value)).count()

        return Response({"past": past_tasks,
                         "today": current_tasks,
                         "future": future_tasks,
                         "closed": all_todos.filter(status=ToDo.Status.CLOSED.value,
                                                    closed_date__date=created_date.date()).count()})


class ZapToDosListView(BaseView):

    serializer_class = ToDoSerializer

    def get(self, request, network_uid):
        data = {'uid': 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx',
                'description': "Customer description goes here",
                'title': 'test customer',
                'created': '2021-06-01 06:53:16+0000',
                'status': 'fixed',
                'assigned_user': {
                    'username': 'username',
                    'first_name': 'John',
                    'last_name': 'Davis',
                    'userId': 123,
                    'name': 'John Davis',
                },
                'author': {
                    'username': 'username',
                    'first_name': 'John',
                    'last_name': 'Davis',
                    'userId': 123,
                    'name': 'John Davis',
                },
                'channel': {
                    'uid': 'xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx',
                    'name': 'UI/UX Team',
                },
                'priority': 'p1',
                'closed_date': '2021-06-01 06:53:16+0000',
                'open_date': '2021-06-01 06:53:16+0000',
                'repeat_cycle': 'daily',
                'one_off': None,
                'estimated_time': None,
                'start_time': '2022-09-12 15:00:00+0000',
                'repeat_freequency': None,
                'outcome': 'none',
                'estimate': 0.0,
                'elapsed_time': 0.0,
        }
        return Response([data], status=status.HTTP_201_CREATED)