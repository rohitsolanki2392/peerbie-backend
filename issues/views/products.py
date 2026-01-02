import ast
from functools import reduce
import coreapi
import coreschema
import pytz
from rest_framework.schemas import ManualSchema

from datetime import datetime, timedelta, date
import dateutil.parser as dparser
from django.utils import timezone
from dateutil.relativedelta import relativedelta

from django.template.defaultfilters import slugify
from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorCredentials
from api.views import BaseView

from networks.models import Network, Member, Channel
from generic.models import Reminder


# from utils.helpers import get_privacy_filtered_results

from ..models import Issue, Product
from ..serializers import IssueSerializer, ProductSerializer
from folders.models import Folder, FolderContents


class ProductsListView(BaseView):
    """
    Lists all the products of a network.

    url: alpha/network/<network_uid>/products/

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
            "name": "product",
            "required": True,
            "description": "Product",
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

    serializer_class = ProductSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)

        archived = request.GET.get("archived", False)
        if archived:
            products = Product.archived_objects
        else:
            products = Product.active_objects

        queryset = products.filter(network=network, visible_users__contains=[self.user.id])
        # author_queryset = queryset.filter(user=self.user)

        if self.member:
            member = self.member
        elif Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
            self.member = member
        else:
            raise ErrorPermissions()

        # queryset = get_privacy_filtered_results(member, queryset, self.user)

        # queryset = queryset | author_queryset
        queryset = queryset.select_related(
            "user", "user__profile", "user__profile__image"
        ).distinct()
        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)

        if self.user.is_authenticated:
            data = self.data.copy()
            channel = None
            name = data.get("product")
            archived = data.get("archived", False)

            slug = slugify(name)
            if data.get("channel"):
                if not Channel.objects.filter(uid=data.get("channel")).exists():
                    raise ErrorBadRequest("Invalid Channel")
                else:
                    channel = Channel.objects.filter(uid=data.get("channel")).first()
            product = Product(name=name, slug=slug)
            if data.get("custom_privacy"):
                product.custom_privacy = data.get("custom_privacy")

            if data.get("content_privacy", None):
                product.content_privacy = data.get("content_privacy")
            if archived in ["True", "true", True, 1, "1"]:
                product.archived = True
            else:
                product.archived = False
            product.channel = channel
            product.user = self.user
            product.network = network
            product.save()
            if not network.plan_quotas:
                network.plan_quotas = {}
            network.plan_quotas["number_of_products"] = Product.objects.filter(
                network=network
            ).count()
            network.save()
            serializer = ProductSerializer(instance=product, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)


class ProductDetailView(BaseView):
    """
    Provides the detail of product.

    url: alpha/network/<network_uid>/products/<product_uid>/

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
            "name": "product",
            "required": True,
            "description": "Product",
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

    serializer_class = ProductSerializer

    def get(self, request, network_uid, product_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            network = get_object_or_404(Network, pk=network_uid)
            products = Product.objects

            product = get_object_or_404(products, pk=product_uid)

            if product.network != network:
                raise ErrorBadRequest()
            queryset = products.filter(uid=product_uid, visible_users__contains=[self.user.id])
            # if network and Member.objects.filter(network=network, user=self.user).exists():
            #     member = Member.objects.filter(network=network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            product = queryset.first()
            if not product:
                raise ErrorPermissions()
            serializer = ProductSerializer(instance=product, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, product_uid):
        name = None
        channel = None
        network = get_object_or_404(Network, pk=network_uid)

        archived = request.GET.get("archived", False)
        products = Product.objects

        product = get_object_or_404(products, pk=product_uid)

        if product.network != network:
            raise ErrorBadRequest()
        data = self.data.copy()
        name = data.get("product")
        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        archived = data.get("archived", False)
        if data.get("channel"):
            if not Channel.objects.filter(uid=data.get("channel")).exists():
                raise ErrorBadRequest("Invalid Channel")
            else:
                channel = Channel.objects.filter(uid=data.get("channel")).first()
        if name:
            slug = slugify(name)

        product.custom_privacy = custom_privacy
        product.content_privacy = content_privacy
        if name:
            product.name = name
            product.slug = slug
        if archived in ["True", "true", True, 1, "1"]:
            product.archived = True
        else:
            product.archived = False
        product.channel = channel
        product.user = self.user
        product.network = network
        product.save()
        serializer = ProductSerializer(instance=product, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, product_uid):
        network = get_object_or_404(Network, pk=network_uid)
        product = get_object_or_404(Product.objects.all(), pk=product_uid)
        if product.network != network:
            raise ErrorBadRequest()
        folders = Folder.objects.filter(slug__startswith=product.slug, network=network)
        FolderContents.objects.filter(
            folder_id__in=folders.values_list("uid", flat=True)
        ).delete()
        Issue.objects.filter(product=product, network=network).delete()
        folders.delete()

        product.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductIssueListView(BaseView):

    serializer_class = IssueSerializer

    def get(self, request, product_uid):

        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            product = get_object_or_404(Product, pk=product_uid)
        member = Member.objects.filter(user=self.user, network=product.network).first()
        if not member:
            raise ErrorPermissions()

        queryset = Issue.objects.filter(
            product=product, network=product.network, visible_users__contains=[self.user.id]
        )

        # author_queryset = queryset.filter(user=self.user)

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset

        queryset = self.filter_results(queryset=queryset)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)

    def filter_results(self, queryset):

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        params = self.request.GET
        sorting = False

        filter_name = params.get("type", None)
        filter_conditions = []
        if filter_name:
            filter_conditions.append(Q(type=Issue.Types.from_slug(filter_name)))
            # queryset = queryset.filter(type=ToDo.Types.from_slug(filter_name))
        # queryset = queryset.filter(assignee=self.user)

        # Fulltext filter
        parent = params.get("parent", False)
        query = params.get("query", "")
        if query:
            if not parent:
                filter_conditions.append(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(tags__name__icontains=query)
                )

                # queryset = queryset.filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))
            else:
                filter_conditions.append(Q(parent__isnull=True))
                filter_conditions.append(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(tags__name__icontains=query)
                )
                # queryset = queryset.filter(parent__isnull=True).filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))

        if "today" in params:
            filter_conditions.append(
                Q(
                    status=Issue.Status.CLOSED.value,
                    closed_date__date=user_today,
                )
            )

            # queryset = queryset.filter(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date())
        if "past" in params:
            today = user_today
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)

            end_of_month = today - timedelta(days=today.day)
            filter_conditions.append(
                Q(status=Issue.Status.OPEN.value)
                & Q(
                    repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=user_today
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                    created__date__lt=end_of_week,
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                    created__date__lt=end_of_month,
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                    one_off__date__lt=today,
                )
            )

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
            #     Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
            #     Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
            #     Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
            #     Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
        if "open" in params:
            filter_conditions.append(Q(status=Issue.Status.OPEN.value))

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value)
        if "closed" in params:
            closed = params.get("closed")
            if closed == "Today":
                filter_conditions.append(Q(closed_date__date=user_today))

                # queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == "Yesterday":
                filter_date = user_today - timedelta(days=1)
                filter_conditions.append(Q(closed_date__date=filter_date))

                # queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == "Last Week":
                today = user_today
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
                today = user_today
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_month, end_of_month])
                )

                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_month, end_of_month])
            elif closed == "All Time":
                filter_conditions.append(Q(status=Issue.Status.CLOSED.value))

                # queryset = queryset.filter(status=ToDo.Status.CLOSED.value)

        if "priority" in params:
            priority = params.get("priority")
            filter_conditions.append(Q(priority=Issue.PriorityType.from_slug(priority)))

            # queryset = queryset.filter(priority=ToDo.PriorityType.from_slug(priority))

        if "closedDate" in params:
            closed_date = dparser.parse(params.get("closedDate"), fuzzy=True)
            filter_conditions.append(Q(closed_date__date=closed_date.date()))

            # queryset = queryset.filter(closed_date__date=closed_date.date())
        if "completed" in params:
            filter_conditions.append(Q(closed_date__isnull=False))

            # queryset = queryset.filter(closed_date__isnull=False)
        if "project" in params:
            filter_conditions.append(Q(project__slug=params.get("project")))

            # queryset = queryset.filter(project__slug=params.get('project'))

        channel = params.get("channel", None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))

            # queryset = queryset.filter(channel_id=channel)

        if "assigned" in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)

        if "assigned_user" in params:
            filter_conditions.append(
                Q(assignee__username=params.get("assigned_user"))
                | Q(assignee__profile__uid=params.get("assigned_user"))
            )

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if "status" in params:
            status = params.get("status")
            filter_conditions.append(Q(status=Issue.Status.from_slug(status)))

            # queryset = queryset.filter(status=Issue.Status.from_slug(status))

        if "date" in params:
            sorting = True
            created_date = dparser.parse(params.get("date"), fuzzy=True)
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(
                    created__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.DAILY.value,
                )
                | Q(
                    one_off__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                )
                | Q(
                    open_date__range=[start_of_month, end_of_month],
                    repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                )
                | Q(
                    open_date__range=[start_of_week, end_of_week],
                    repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                )
            )
            queryset = (
                queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
                if filter_conditions
                else queryset
            )
            queryset = queryset.distinct().order_by("repeat_cycle")
            return queryset
        queryset = (
            queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
            if filter_conditions
            else queryset
        )
        if "reminder" in params:
            uids = Reminder.objects.filter(
                user=self.user,
                content_uid__in=queryset.values_list("uid", flat=True),
                content_type=ContentType.objects.get_for_model(Issue),
            ).values_list("content_uid", flat=True)
            queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)

        due_date = params.get("due_date", None)
        sort_priority = params.get("sort_priority", None)
        sort_name = params.get("sort_title", None)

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
        if not sorting:
            queryset = queryset.distinct().order_by("repeat_cycle")
        return queryset


class ProductListCountView(BaseView):
    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)

        queryset = Product.archived_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # author_queryset = queryset.filter(user=self.user)

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorPermissions()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()
        # queryset = get_privacy_filtered_results(member, queryset, self.user)

        # queryset = queryset | author_queryset
        queryset = queryset.distinct()
        data = {"archived_counts": queryset.count()}
        return Response(data, status=status.HTTP_200_OK)


class ProductIssueWithStatusListView(BaseView):

    serializer_class = IssueSerializer

    def get(self, request, product_uid, status):

        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            archived = request.GET.get("archived", False)
            if archived:
                products = Product.archived_objects
            else:
                products = Product.active_objects
            product = get_object_or_404(products, pk=product_uid)
        member = Member.objects.filter(user=self.user, network=product.network).first()
        if not member:
            raise ErrorPermissions()

        queryset = Issue.objects.filter(
            visible_users__contains=[self.user.id],
            product=product,
            network=product.network,
            status=Issue.Status.from_slug(status),
        )

        # author_queryset = queryset.filter(user=self.user)

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        # queryset = queryset | author_queryset

        queryset = self.filter_results(queryset=queryset)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset.order_by("-created", "order", "priority"))

    def filter_results(self, queryset):

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        params = self.request.GET
        sorting = False

        filter_name = params.get("type", None)
        filter_conditions = []
        if filter_name:
            filter_conditions.append(Q(type=Issue.Types.from_slug(filter_name)))
            # queryset = queryset.filter(type=ToDo.Types.from_slug(filter_name))
        # queryset = queryset.filter(assignee=self.user)

        # Fulltext filter
        parent = params.get("parent", False)
        query = params.get("query", "")
        if query:
            if not parent:
                filter_conditions.append(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(tags__name__icontains=query)
                )

                # queryset = queryset.filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))
            else:
                filter_conditions.append(Q(parent__isnull=True))
                filter_conditions.append(
                    Q(title__icontains=query)
                    | Q(description__icontains=query)
                    | Q(tags__name__icontains=query)
                )
                # queryset = queryset.filter(parent__isnull=True).filter(
                #     Q(title__icontains=query) |
                #     Q(description__icontains=query) |
                #     Q(tags__name__icontains=query))

        if "today" in params:
            filter_conditions.append(
                Q(
                    status=Issue.Status.CLOSED.value,
                    closed_date__date=user_today,
                )
            )

            # queryset = queryset.filter(status=ToDo.Status.CLOSED.value, closed_date__date=datetime.now().date())
        if "past" in params:
            today = user_today
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)

            end_of_month = today - timedelta(days=today.day)
            filter_conditions.append(
                Q(status=Issue.Status.OPEN.value)
                & Q(
                    repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=user_today
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                    created__date__lt=end_of_week,
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                    created__date__lt=end_of_month,
                )
                | Q(
                    repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                    one_off__date__lt=today,
                )
            )

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value).filter(
            #     Q(repeat_cycle=Issue.RepeatCycles.DAILY.value, created__date__lt=datetime.now().date()) |
            #     Q(repeat_cycle=Issue.RepeatCycles.WEEKLY.value, created__date__lt=end_of_week) |
            #     Q(repeat_cycle=Issue.RepeatCycles.MONTHLY.value, created__date__lt=end_of_month) |
            #     Q(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value, one_off__date__lt=today))
        if "open" in params:
            filter_conditions.append(Q(status=Issue.Status.OPEN.value))

            # queryset = queryset.filter(status=ToDo.Status.OPEN.value)
        if "closed" in params:
            closed = params.get("closed")
            if closed == "Today":
                filter_conditions.append(Q(closed_date__date=user_today))

                # queryset = queryset.filter(closed_date__date=datetime.now().date())
            elif closed == "Yesterday":
                filter_date = user_today - timedelta(days=1)
                filter_conditions.append(Q(closed_date__date=filter_date))

                # queryset = queryset.filter(closed_date__date=filter_date.date())
            elif closed == "Last Week":
                today = user_today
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
                today = user_today
                end_of_month = today - timedelta(days=today.day)
                start_of_month = end_of_month.replace(day=1)
                filter_conditions.append(
                    Q(closed_date__date__range=[start_of_month, end_of_month])
                )

                # queryset = queryset.filter(
                #     closed_date__date__range=[start_of_month, end_of_month])
            elif closed == "All Time":
                filter_conditions.append(Q(status=Issue.Status.CLOSED.value))

                # queryset = queryset.filter(status=ToDo.Status.CLOSED.value)

        if "priority" in params:
            priority = params.get("priority")
            filter_conditions.append(Q(priority=Issue.PriorityType.from_slug(priority)))

            # queryset = queryset.filter(priority=ToDo.PriorityType.from_slug(priority))

        if "closedDate" in params:
            closed_date = dparser.parse(params.get("closedDate"), fuzzy=True)
            filter_conditions.append(Q(closed_date__date=closed_date.date()))

            # queryset = queryset.filter(closed_date__date=closed_date.date())
        if "completed" in params:
            filter_conditions.append(Q(closed_date__isnull=False))

            # queryset = queryset.filter(closed_date__isnull=False)
        if "project" in params:
            filter_conditions.append(Q(project__slug=params.get("project")))

            # queryset = queryset.filter(project__slug=params.get('project'))

        channel = params.get("channel", None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))

            # queryset = queryset.filter(channel_id=channel)

        if "assigned" in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)

        if "assigned_user" in params:
            filter_conditions.append(
                Q(assignee__username=params.get("assigned_user"))
                | Q(assignee__profile__uid=params.get("assigned_user"))
            )

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if "status" in params:
            status = params.get("status")
            filter_conditions.append(Q(status=Issue.Status.from_slug(status)))

            # queryset = queryset.filter(status=Issue.Status.from_slug(status))

        if "date" in params:
            sorting = True
            created_date = dparser.parse(params.get("date"), fuzzy=True)
            end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
            start_of_month = created_date + relativedelta(day=1)

            weekday = created_date.weekday()
            start_delta = timedelta(days=weekday)
            start_of_week = created_date - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            filter_conditions.append(
                Q(
                    created__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.DAILY.value,
                )
                | Q(
                    one_off__date=created_date.date(),
                    repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                )
                | Q(
                    open_date__range=[start_of_month, end_of_month],
                    repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                )
                | Q(
                    open_date__range=[start_of_week, end_of_week],
                    repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                )
            )
            queryset = (
                queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
                if filter_conditions
                else queryset
            )
            queryset = queryset.distinct().order_by("repeat_cycle")
            return queryset
        queryset = (
            queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
            if filter_conditions
            else queryset
        )
        if "reminder" in params:
            uids = Reminder.objects.filter(
                user=self.user,
                content_uid__in=queryset.values_list("uid", flat=True),
                content_type=ContentType.objects.get_for_model(Issue),
            ).values_list("content_uid", flat=True)
            queryset = Issue.objects.filter(uid__in=uids).annotate_for_user(self.user)

        due_date = params.get("due_date", None)
        sort_priority = params.get("sort_priority", None)
        sort_name = params.get("sort_title", None)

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
        if not sorting:
            queryset = queryset.distinct().order_by("repeat_cycle")
        return queryset


class ProductCountsView(BaseView):
    """
    Provides the detail of product.

    url: alpha/products/<product_uid>/counts/

    """

    serializer_class = ProductSerializer

    def get(self, request, product_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            products = Product.objects

            product = get_object_or_404(products, pk=product_uid)

            # network = product.network
            queryset = products.filter(uid=product_uid, visible_users__contains=[self.user.id])
            # if network and Member.objects.filter(network=network, user=self.user).exists():
            #     member = Member.objects.filter(network=network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            product = queryset.first()
            if not product:
                raise ErrorPermissions()

            issues = Issue.objects.filter(
                visible_users__contains=[self.user.id], product=product, network=product.network
            )

            open_issues = issues.filter(status=Issue.Status.OPEN.value)

            in_progress_issues = issues.filter(status=Issue.Status.IN_PROGRESS.value)

            fixed_issues = issues.filter(status=Issue.Status.FIXED.value)
            # fixed_issues = get_privacy_filtered_results(member, fixed_issues, self.user)

            closed_issues = issues.filter(status=Issue.Status.CLOSED.value)
            # closed_issues = get_privacy_filtered_results(member, closed_issues, self.user)

            pool_issues = issues.filter(status=Issue.Status.POOL.value)
            # pool_issues = get_privacy_filtered_results(member, pool_issues, self.user)

            released_issues = issues.filter(status=Issue.Status.RELEASED.value)
            # released_issues = get_privacy_filtered_results(member, released_issues, self.user)

            data = {
                "open_count": open_issues.count(),
                "in_progress_count": in_progress_issues.count(),
                "fixed_count": fixed_issues.count(),
                "closed_count": closed_issues.count(),
                "pool_count": pool_issues.count(),
                "released_count": released_issues.count(),
            }

            return Response(data, status=status.HTTP_200_OK)


class ProductIssuesOrderingView(BaseView):

    serializer_class = IssueSerializer

    def post(self, request, product_uid):
        product = get_object_or_404(Product, pk=product_uid)
        data = self.data.copy()
        contents = data.get("contents", "{}")
        try:
            contents = ast.literal_eval(contents)
        except:
            raise ErrorBadRequest("Invalid contents")
        if contents:
            for item in contents:
                if Issue.objects.filter(uid=item["uid"]).exists():
                    issue = Issue.objects.get(uid=item["uid"])
                    if issue.product == product:
                        issue.order = int(item["order"])
                        issue.save()
        return Response(status=status.HTTP_200_OK)


class ProductsBaseListView(BaseView):
    """
    Lists all the products of a network.

    url: alpha/network/<network_uid>/products-list/

    """

    serializer_class = ProductSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)

        queryset = Product.active_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )

        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).first()
            self.member = member

            queryset = queryset.distinct()
            return Response(
                [{"slug": product.slug, "name": product.name} for product in queryset],
                status=status.HTTP_200_OK,
            )

        return Response({}, status=status.HTTP_200_OK)