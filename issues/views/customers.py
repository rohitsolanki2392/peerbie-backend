import math
import ast
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
from functools import reduce
import pytz
from decimal import Decimal
from django.http import JsonResponse
from rest_framework.permissions import AllowAny

from datetime import datetime, timedelta, date
import dateutil.parser as dparser
from django.utils import timezone

from dateutil.relativedelta import relativedelta
from dateutil.rrule import DAILY, rrule, MO, TU, WE, TH, FR

from django.utils.translation import ugettext as _

from django.shortcuts import get_object_or_404
from django.db.models import Q
from django.contrib.contenttypes.models import ContentType

from django.db.models.aggregates import Count
from django.contrib.auth.models import User
from networks.models import Network, Member
from network_settings.models import Location as NetworkLocation
from hashtags.models import HashTag
from generic.models import Reminder
from users.models import Profile

from api.views import BaseView
from api.exceptions import (
    ErrorPermissions,
    ErrorBadRequest,
    ErrorCredentials,
    ErrorNotFound,
)

from rest_framework.response import Response
from rest_framework import status

from ..models import Customer, Attachment, Product, ToDo
from ..forms import CustomerForm
from ..serializers import CustomerSerializer, ToDoSerializer

# from utils.helpers import get_privacy_filtered_results
from utils.views.branchio import generate_branch_io_share_url


class CustomerListView(BaseView):
    """
    Lists all the customers.

    type -- Filter customers by type slug.
    query -- Filter customers matching given query.
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/customerlists/<customerlist_uid>/customers/

    form: customers.forms.CustomerForm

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
            "name": "member",
            "required": False,
            "description": "Member",
            "schema": coreschema.String(),
        },
        {
            "name": "location",
            "required": False,
            "description": "Lpcation",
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
            "name": "attachment_type",
            "required": False,
            "description": "Attachment Types",
            "schema": coreschema.String(),
        },
        {
            "name": "products",
            "required": True,
            "description": "Products",
            "schema": coreschema.String(),
        },
    ]
    for f in CustomerForm().fields:
        fields.append(
            {
                "name": f,
                "required": CustomerForm().fields[f].required,
                "description": CustomerForm().fields[f].help_text,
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

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        # params = self.request.GET

        # filter_keys = ['type', 'query', 'channel', 'today', 'past', 'open', 'priority',
        #                'reminder', 'assigned', 'closedDate', 'completed', 'project', 'product',
        #                'assigned_user', 'closed_date', 'status', 'date', 'closed', 'due_date']

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        # contents_from = datetime.now() - timedelta(days=network.show_contents_from_period)
        # if member.posts_last_seen:
        #     contents_from = contents_from if contents_from < member.posts_last_seen else member.posts_last_seen

        # limit = params.get('limit')
        # offset = params.get('offset')

        # if not any(name in params for name in filter_keys):
        #     filtered_query = True
        #     self.paginator.filtered_query = True
        #     queryset = Customer.objects.filter(network=network, modified__gte=contents_from)
        # else:
        #     filtered_query = False
        #     self.paginator.filtered_query = False
        queryset = Customer.objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )

        # if limit and offset and int(limit) + int(offset) >= queryset.count() and \
        #         filtered_query or not queryset:
        #     self.paginator.filtered_query = False
        #     queryset = Customer.objects.filter(network=network, modified__lte=contents_from)
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = self.filter_results(queryset)
        queryset = queryset.annotate_for_user(self.user).order_by("order")
        return self.paginate(queryset)

    def filter_results(self, queryset):
        "Apply filter to the queryset"

        params = self.request.GET
        sorting = False
        filter_conditions = []

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        # Fulltext filter
        if params.get("query", ""):
            query = params.get("query", "")

            filter_conditions.append(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(tags__name__icontains=query)
            )

            # queryset = queryset.filter(
            #     Q(title__icontains=query) |
            #     Q(description__icontains=query) |
            #     Q(tags__name__icontains=query))

        channel = params.get("channel", None)
        if channel:
            filter_conditions.append(Q(channel_id=channel))
            # queryset = queryset.filter(channel_id=channel)

        if "priority" in params:
            priority = params.get("priority")
            filter_conditions.append(
                Q(priority=Customer.PriorityType.from_slug(priority))
            )

            # queryset = queryset.filter(priority=Customer.PriorityType.from_slug(priority))

        if "assigned" in params:
            filter_conditions.append(Q(assignee=self.user))

            # queryset = queryset.filter(assignee=self.user)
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
        if "product" in params:
            filter_conditions.append(Q(products__slug=params.get("product")))

        if "deal_type" in params:
            deal_type = params.get("deal_type")
            filter_conditions.append(
                Q(deal_type=Customer.DealTypes.from_slug(deal_type))
            )

        if "customer_type" in params:
            customer_type = params.get("customer_type")
            filter_conditions.append(
                Q(customer_type=Customer.CustomerTypes.from_slug(customer_type))
            )
        if "sales_channel" in params:
            sales_channel = params.get("sales_channel")
            filter_conditions.append(
                Q(sales_channel=Customer.SalesChannels.from_slug(sales_channel))
            )

        if "assigned_user" in params:
            filter_conditions.append(
                Q(assignee__username=params.get("assigned_user"))
                | Q(assignee__profile__uid=params.get("assigned_user"))
            )

            # queryset = queryset.filter(assignee__username=params.get('assigned_user'))

        if "status" in params:
            status = params.get("status")
            filter_conditions.append(Q(status=Customer.Status.from_slug(status)))

            # queryset = queryset.filter(status=Customer.States.from_slug(status))

        if "date" in params:
            sorting = True
            created_date = dparser.parse(params.get("date"), fuzzy=True)
            filter_conditions.append(Q(created__date=created_date.date()))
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
                filter_conditions.append(Q(status=Customer.Status.CLOSED.value))
                # queryset = queryset.filter(status=Customer.States.CLOSED.value)
        queryset = (
            queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
            if filter_conditions
            else queryset
        )

        if "reminder" in params:
            uids = Reminder.objects.filter(
                user=self.user,
                content_uid__in=queryset.values_list("uid", flat=True),
                content_type=ContentType.objects.get_for_model(Customer),
            ).values_list("content_uid", flat=True)
            queryset = Customer.objects.filter(uid__in=uids).annotate_for_user(
                self.user
            )

        due_date = params.get("due_date", None)
        sort_priority = params.get("sort_priority", None)
        sort_name = params.get("sort_title", None)

        if due_date:
            sorting = True
            queryset = queryset.order_by("-created")

        if sort_priority:
            sorting = True
            queryset = queryset.order_by("-created")

        if "assignee" in params:
            sorting = True
            queryset = queryset.order_by("assignee__first_name")

        if sort_name:
            sorting = True
            queryset = queryset.order_by("title")
        if not sorting:
            queryset = queryset.distinct().order_by("-created")
        return queryset

    def post(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        if self.user.is_authenticated:
            data = self.data.copy()
            images = []
            if not request.META.get("HTTP_USER_AGENT", "") == "Zapier":
                images = data.getlist("images", [])
                if len(images) == 1 and "|" in images[0]:
                    images = images[0].split("|")
                    data.pop("images")
                    data.setlist("images", images)

            custom_privacy = data.get("custom_privacy", None)
            if (
                data.get("network")
                and not Network.objects.filter(uid=data.get("network")).first()
            ):
                raise ErrorBadRequest("Invalid Network")

            try:
                products = self.data.getlist("products")
            except:
                products = self.data.get("products", [])
            if isinstance(products, str):
                products = products.split(",")
            if len(products) == 1:
                products = products[0].split(",")

            # remove duplication without altering order
            products = [
                x.strip() for i, x in enumerate(products) if x not in products[i + 1 :]
            ]
            # If there's nothing to do, ignore
            valid_products = []
            for item in products:
                item = item.strip()
                if not Product.active_objects.filter(
                    network=network, slug=item
                ).exists():
                    raise ErrorBadRequest("Invalid product %s in products" % item)
                else:
                    valid_products.append(
                        Product.active_objects.filter(
                            network=network, slug=item
                        ).first()
                    )

            if products and not valid_products:
                raise ErrorBadRequest("Invalid products")

            form = CustomerForm(data)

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
            if form.is_valid():
                customer = form.save()
                customer.user = self.user
                customer.open_date = timezone.now()
                customer.network = network
                if not data.get("status", None):
                    customer.status = Customer.Status.OPEN.value
                customer.save()
                image_saved = False
                attachment_type = data.get("attachment_type", None)
                if data.get("images", None):
                    image_saved = True
                    form.save_m2m(customer)

                if attachment_type:
                    if (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.PHOTO.value
                    ):
                        if not image_saved:
                            form.save_m2m(customer)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.URL.value
                    ):
                        form.save_url(customer)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.LOCATION.value
                    ):
                        form.save_location(customer)
                    elif (
                        Attachment.AttachmentTypes.from_slug(attachment_type)
                        == Attachment.AttachmentTypes.MEMBER.value
                    ):
                        form.save_member(customer)
                    else:
                        form.save_attachment(customer, attachment_type)

                if custom_privacy:
                    customer.custom_privacy = custom_privacy

                if self.data.get("content_privacy", None):
                    customer.content_privacy = self.data.get("content_privacy")
                customer.share_url = generate_branch_io_share_url(customer)
                customer.save()
                # multiple_customers = [customer]

                if "hashtags" in data:
                    for hashtag in data["hashtags"].split(","):
                        if hashtag.strip():
                            hashtag = HashTag.objects.get_or_create(
                                name=hashtag.strip(), network=customer.network
                            )[0]
                            if hashtag not in customer.tags.all():
                                customer.tags.add(hashtag)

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
                            if user not in customer.mentioned_users.all():
                                customer.mentioned_users.add(user)
                for product in valid_products:
                    customer.products.add(product)

                customer = (
                    Customer.objects.filter(uid=customer.uid)
                    .annotate_for_user(self.user)
                    .first()
                )
                serializer = CustomerSerializer(
                    instance=customer, network=self.network, user=self.user
                ).data
                from users.models import ZapierSubscription

                if ZapierSubscription.objects.filter(
                    user_id__in=customer.visible_users, network=customer.network
                ).exists():
                    ZapierSubscription.fetch_push_to_zapier(customer, serializer)
                if not network.plan_quotas:
                    network.plan_quotas = {}
                network.plan_quotas["number_of_customers"] = ToDo.all_objects.filter(
                    network=network
                ).count()
                network.save()
                return Response(serializer, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            raise ErrorPermissions()


class CustomerDetailView(CustomerListView):
    """
    Provides the detail of customer.

    url: alpha/customers/<customer_uid>/

    form: customers.forms.CustomerChangeForm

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
            "name": "member",
            "required": False,
            "description": "Member",
            "schema": coreschema.String(),
        },
        {
            "name": "location",
            "required": False,
            "description": "Lpcation",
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
            "name": "product",
            "required": True,
            "description": "Product",
            "schema": coreschema.String(),
        },
        {
            "name": "number_of_opens",
            "required": True,
            "description": "Number of Opens",
            "schema": coreschema.String(),
        },
    ]
    for f in CustomerForm().fields:
        fields.append(
            {
                "name": f,
                "required": CustomerForm().fields[f].required,
                "description": CustomerForm().fields[f].help_text,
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

    serializer_class = CustomerSerializer

    def get(self, request, customer_uid):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        else:
            queryset = Customer.objects.filter(
                uid=customer_uid, visible_users__contains=[self.user.id]
            ).annotate_for_user(self.user)
            customer = queryset.first()
            if not customer:
                raise ErrorNotFound()
            # if customer.user != self.user and customer.network and Member.objects.filter(
            #         network=customer.network, user=self.user).exists():
            #     member = Member.objects.filter(network=customer.network, user=self.user).first()
            #     queryset = get_privacy_filtered_results(member, queryset, self.user)
            # customer = queryset.first()
            # if not customer:
            #     raise ErrorPermissions()
            serializer = CustomerSerializer(instance=customer)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, customer_uid):
        customer = get_object_or_404(Customer, pk=customer_uid)
        old_status = customer.status
        data = self.data

        content_privacy = data.get("content_privacy", None)
        custom_privacy = data.get("custom_privacy", None)
        images = data.getlist("images", [])
        channel = data.get("channel", None)
        data["channel"] = channel
        product = data.get("product")

        if len(images) == 1 and "|" in images[0]:
            images = images[0].split("|")
            data.pop("images")
            data.setlist("images", images)

        form = CustomerForm(data, instance=customer)
        if form.is_valid():
            customer = form.save()
            customer.content_privacy = content_privacy
            customer.custom_privacy = custom_privacy
            if not channel:
                customer.channel = None
            if data.get("closed_date"):
                closed_date = dparser.parse(data.get("closed_date"), fuzzy=True)
                customer.closed_date = closed_date
            customer.save()
            customer.tags.remove()
            if "hashtags" in data:
                for hashtag in data["hashtags"].split(","):
                    if hashtag.strip():
                        hashtag = HashTag.objects.get_or_create(
                            name=hashtag.strip(), network=customer.network
                        )[0]
                        if hashtag not in customer.tags.all():
                            customer.tags.add(hashtag)
            if "mentioned_users" in data:
                for mentioned_user in data.get("mentioned_users").split(","):
                    mentioned_user = mentioned_user.strip()
                    if (
                        mentioned_user
                        and User.objects.filter(profile__uid=mentioned_user).exists()
                    ):
                        user = User.objects.get(profile__uid=mentioned_user)
                        if user not in customer.mentioned_users.all():
                            customer.mentioned_users.add(user)
            if "number_of_opens" in data:
                customer.number_of_opens = data.get("number_of_opens")
            if (
                product
                and Product.active_objects.filter(
                    network=customer.network, slug=product
                ).exists()
            ):
                customer.products.add(
                    Product.active_objects.filter(
                        network=customer.network, slug=product
                    ).first()
                )
            customer.save()

            image_saved = False
            if self.data.get("images", None):
                image_saved = True
                form.save_m2m(customer)

            attachment_type = self.data.get("attachment_type", None)
            if attachment_type:
                if (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.PHOTO.value
                ):
                    if not image_saved:
                        form.save_m2m(customer)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.URL.value
                ):
                    form.save_url(customer)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.LOCATION.value
                ):
                    form.save_location(customer)
                elif (
                    Attachment.AttachmentTypes.from_slug(attachment_type)
                    == Attachment.AttachmentTypes.MEMBER.value
                ):
                    form.save_member(customer)
                else:
                    form.save_attachment(customer, attachment_type)
            if not image_saved and not attachment_type:
                Attachment.objects.filter(customer=customer).delete()
            customer.save()

            if old_status != customer.status:
                if customer.status == Customer.Status.IN_PROGRESS.value:
                    customer.assignee = self.user
                    customer.in_progress_date = timezone.now()
                if customer.status == Customer.Status.OPEN.value:
                    customer.open_date = timezone.now()
                    # remove_reward.delay(customer.uid, 'customer')
                    # customer.number_of_opens += 1

                if customer.status == Customer.Status.CLOSED.value:
                    customer.closed_date = timezone.now()
                    diff = customer.closed_date - customer.open_date
                    customer.elapsed_time += diff.days

                if customer.status == Customer.Status.FIXED.value:
                    customer.fix_date = timezone.now()
                    diff = relativedelta(customer.fix_date, customer.in_progress_date)
                    hours, minutes = diff.hours, diff.minutes
                    working_days = len(
                        list(
                            rrule(
                                DAILY,
                                dtstart=customer.in_progress_date,
                                until=customer.fix_date,
                                byweekday=(MO, TU, WE, TH, FR),
                            )
                        )
                    )
                    if working_days:
                        working_days -= 1
                    total_hours = working_days * 8
                    if hours > 8:
                        total_hours += 8
                    else:
                        total_hours += hours
                    minutes = "0%s" % minutes if minutes <= 9 else minutes
                    development_time = Decimal(customer.development_time) + Decimal(
                        "%s.%s" % (total_hours, minutes)
                    )
                    frac, whole = math.modf(development_time)
                    if frac > 0.60:
                        customer.development_time = round(whole + 1 + frac - 0.60, 2)
                    else:
                        customer.development_time = development_time
            customer.save()
            customer.delete_from_cache()
            customer = (
                Customer.objects.filter(uid=customer.uid)
                .annotate_for_user(self.user)
                .first()
            )

            serializer = CustomerSerializer(instance=customer)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            raise ErrorBadRequest(form.errors)

    def check_access(self, customer):
        if not self.user.is_authenticated:
            raise ErrorCredentials()
        member = None
        if customer.network:
            member = Member.objects.filter(
                user=self.user, network=customer.network
            ).first()

        if customer.channel and self.user == customer.channel.moderator:
            return True
        if (
            self.user == customer.user
            or (customer.network and self.user == customer.network.admin)
            or (member and member.type == Member.Types.Admin.value)
        ):
            return
        raise ErrorPermissions()

    def delete(self, request, customer_uid):
        customer = get_object_or_404(Customer, pk=customer_uid)

        self.check_access(customer)

        customer.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class CustomerStautsListView(CustomerListView):

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = Customer.objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = (
            queryset.values("status").order_by("status").annotate(todos=Count("uid"))
        )
        resp = []
        states = Customer.Status.as_values()
        for i in queryset:
            if i["status"] in states:
                states.remove(i["status"])
            resp.append(
                {
                    "customerCount": i["todos"],
                    "status": Customer.Status(i["status"]).name,
                    "slug": Customer.Status.to_slug(i["status"]),
                }
            )
        for k in states:
            resp.append(
                {
                    "customerCount": 0,
                    "status": Customer.Status(k).name,
                    "slug": Customer.Status.to_slug(k),
                }
            )
        return JsonResponse({"data": resp}, status=200)


class CustomerDealTypeListView(CustomerListView):

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = Customer.objects.filter(
            network=network, visible_users__contains=[self.user.id]
        )
        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = (
            queryset.values("deal_type")
            .order_by("deal_type")
            .annotate(todos=Count("uid"))
        )
        resp = []
        states = Customer.DealTypes.as_values()
        for i in queryset:
            if i["deal_type"] in states:
                states.remove(i["deal_type"])
            resp.append(
                {
                    "customerCount": i["todos"],
                    "deal_type": Customer.DealTypes(i["deal_type"]).name,
                    "slug": Customer.DealTypes.to_slug(i["deal_type"]),
                }
            )
        for k in states:
            resp.append(
                {
                    "customerCount": 0,
                    "deal_type": Customer.DealTypes(k).name,
                    "slug": Customer.DealTypes.to_slug(k),
                }
            )
        return JsonResponse({"data": resp}, status=200)


class CustomersGroupedByStatusListView(CustomerListView):

    serializer_class = CustomerSerializer

    def get(self, request, network_uid, status):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = Customer.objects.filter(network=network)
        base_queryset = queryset.filter(visible_users__contains=[self.user.id])

        resp = []
        if status == "deal_type":
            types = Customer.DealTypes
            states = Customer.DealTypes.as_values()
            queryset = (
                base_queryset.values(status)
                .order_by(status)
                .annotate(todos=Count("uid"))
            )

        elif status == "status":
            types = Customer.Status
            states = Customer.Status.as_values()
            queryset = (
                base_queryset.values(status)
                .order_by(status)
                .annotate(todos=Count("uid"))
            )

        elif status == "priority":
            types = Customer.PriorityType
            states = Customer.PriorityType.as_values()
            queryset = (
                base_queryset.values(status)
                .order_by(status)
                .annotate(todos=Count("uid"))
            )

        elif status == "sales_channel":
            types = Customer.SalesChannels
            states = Customer.SalesChannels.as_values()
            queryset = (
                base_queryset.values(status)
                .order_by(status)
                .annotate(todos=Count("uid"))
            )

        elif status == "customer_type":
            types = Customer.CustomerTypes
            states = Customer.CustomerTypes.as_values()
            queryset = (
                base_queryset.values(status)
                .order_by(status)
                .annotate(todos=Count("uid"))
            )

        elif status == "assignee":
            queryset = (
                base_queryset.values("assignee__profile__uid")
                .order_by("assignee__username")
                .annotate(todos=Count("uid"))
            )
            for i in queryset:
                resp.append(
                    {
                        "customerCount": i["todos"],
                        "username": i["assignee__profile__uid"],
                        "name": Profile.objects.get(
                            uid=i["assignee__profile__uid"]
                        ).get_full_name
                        if i["assignee__profile__uid"]
                        else None,
                    }
                )
            return JsonResponse({"data": resp}, status=200)
        elif status == "closed_time_frame":
            user_today = date.today()
            if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
                try:
                    user_tz = pytz.timezone(self.user.profile.timezone)
                    user_today = timezone.now().astimezone(user_tz).date()
                except pytz.UnknownTimeZoneError:
                    pass

            filter_date = user_today - timedelta(days=1)
            today = user_today
            weekday = today.weekday()
            start_delta = timedelta(days=weekday, weeks=1)
            start_of_week = today - start_delta
            end_of_week = start_of_week + timedelta(days=5)
            end_of_month = today - timedelta(days=today.day)
            start_of_month = end_of_month.replace(day=1)
            resp.append(
                {
                    "range": "Today",
                    "customerCount": base_queryset.filter(
                        closed_date__date=user_today
                    ).count(),
                }
            )
            resp.append(
                {
                    "range": "Yesterday",
                    "customerCount": base_queryset.filter(
                        closed_date__date=filter_date
                    ).count(),
                }
            )
            resp.append(
                {
                    "range": "Last Week",
                    "customerCount": base_queryset.filter(
                        closed_date__date__range=[start_of_week, end_of_week]
                    ).count(),
                }
            )
            resp.append(
                {
                    "range": "Last Month",
                    "customerCount": base_queryset.filter(
                        closed_date__date__range=[start_of_month, end_of_month]
                    ).count(),
                }
            )
            resp.append(
                {
                    "range": "All Time",
                    "customerCount": base_queryset.filter(
                        status=Customer.Status.CLOSED.value
                    ).count(),
                }
            )
            return JsonResponse({"data": resp}, status=200)

        elif status == "product":
            for i in (
                queryset.values("products__slug")
                .order_by("products__slug")
                .annotate(todos=Count("uid"))
            ):
                resp.append(
                    {"customerCount": i["todos"], "product": i["products__slug"]}
                )
            return JsonResponse({"data": resp}, status=200)
        for i in queryset:
            if i[status] in states:
                states.remove(i[status])
            resp.append(
                {
                    "customerCount": i["todos"],
                    status: types(i[status]).name,
                    "slug": types.to_slug(i[status]),
                }
            )
        for k in states:
            resp.append(
                {"customerCount": 0, status: types(k).name, "slug": types.to_slug(k)}
            )
        return JsonResponse({"data": resp}, status=200)


class CustomerSubTasksView(BaseView):

    serializer_class = ToDoSerializer

    def get(self, request, customer_uid):
        customer = get_object_or_404(Customer, pk=customer_uid)
        network = customer.network

        if not Member.objects.filter(network=network, user=self.user).exists():
            raise ErrorCredentials()
        # else:
        #     member = Member.objects.filter(network=network, user=self.user).first()

        queryset = ToDo.sub_tasks.filter(
            visible_users__contains=[self.user.id],
            content_type=ContentType.objects.get_for_model(customer),
            content_uid=customer_uid,
        )

        # queryset = get_privacy_filtered_results(member, queryset, self.user)
        queryset = queryset.annotate_for_user(self.user)
        return self.paginate(queryset)


class CustomersOrderView(BaseView):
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
                if Customer.objects.filter(uid=item["uid"]).exists():
                    customer = Customer.objects.get(uid=item["uid"])
                    customer.order = int(item["order"])
                    customer.save()
        return Response(status=status.HTTP_200_OK)


class ZapCustomersListView(BaseView):
    permission_classes = (AllowAny,)

    serializer_class = CustomerSerializer

    def get(self, request, network_uid):
        data = {
            "uid": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
            "description": "Customer description goes here",
            "title": "test customer",
            "created": "2021-06-01 06:53:16+0000",
            "status": "fixed",
            "closed_date": None,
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
            "comment_count": 0,
            "deal_size": 0.0,
            "currency": "USD",
            "deal_type": None,
            "sales_channel": None,
            "customer_type": None,
            "address": {
                "building_number": 123,
                "state": "State Name",
                "city": "City Name",
                "point": "lat, lng",
                "unit": "unit",
                "street1": "street address 1",
                "street2": "street address 2",
                "postcode": "pincode",
                "contact_number": "contact number",
                "email": "email",
                "contact_name": "country",
            },
            "development_time": 0.0,
            "elapsed_time": 0.0,
            "open_date": "2021-06-01 06:53:16+0000",
        }
        return Response([data], status=status.HTTP_201_CREATED)