import ast
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

import pytz
import json
import re
from functools import reduce

import whois
import requests
import dateutil.parser as dparser

from urllib.parse import urlparse

from django.views.decorators.csrf import csrf_protect
from django.core.exceptions import ValidationError
from rest_framework import generics
from django.db.models import Sum, Prefetch

from datetime import datetime, timedelta, date
from django.utils import timezone
from django.db.models.functions.datetime import TruncDay
from django.core.cache import cache
from dateutil.relativedelta import relativedelta

from django.utils.translation import ugettext as _
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.decorators import user_passes_test
from django.contrib.gis.geos import Point
from rest_framework.permissions import AllowAny

from django.shortcuts import get_object_or_404, render
from django.db.models import Q, Count, OuterRef
from django.conf import settings
from django.template.defaultfilters import slugify

from validate_email import validate_email

from payments.serializers import (
    NetworkRewardSerializer,
    NetworkMemberRewardSerializer,
    NetworkCurrentPlanBaseSerializer,
)
from utils.constants import BONUS_REWARD_SLUG
from utils.helpers import validate_assign_reward
from utils.webhooks import post_to_albato_web_hook

from django.http import HttpResponse, JsonResponse
from django.views.generic import TemplateView
from django.views.generic import View as GenericView
from django.contrib.auth.tokens import default_token_generator

from rest_framework.response import Response
from rest_framework import status

from users.models import get_user_full_name, ActivityLog, IdentityProvider
from notifications.models import (
    InAppNotificationType,
    UserNetworkNotificationSetting,
    InAppNotifications,
    UserNotification,
)

from posts.models import Post, Category
from ..models import DigitalTwin, Network, Member, ChannelMember, Channel, UserActivityLog
from network_settings.models import NetworkRole, MemberRole, Role
from ..forms import NetworkForm, NetworkCreateForm, LocationForm

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView

from uuid import UUID, uuid4, uuid1
from ..decorators import network_edit_required

from geo.models import City, Country, Timezone

#  Address, GeoDataSource
from generic.models import Request, Invite, RequestType, Like, Comment, RSVP
from generic.serializers import CommentSerializer

from uploads.views.uploads import GalleryListView
from folders.models import Folder, ToDoList
from issues.models import Product, Project, ToDo, Issue, Customer
from payments.models import DailyPoints, MonthlyPoints, NetworkCurrentPlan, WeeklyPoints

from networks.serializers import (
    NetworkSerializer,
    MemberBaseSerializer,
    ExternalChannelMemberSerializer,
)
from network_settings.serializers import SubscriptionTemplateSerializer
from posts.serializers import CategorySerializer
from issues.serializers import ProductBaseSerializer, ProjectBaseSerializer
from notifications.serializers import UserNetworkNotificationSettingSerializer
from generic.serializers import RequestSerializer
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import get_tokens_for_user, update_visible_users_with_member_creation
from issues.serializers import ToDoSerializer
from payments.serializers import (
    CurrentPlanSerializer,
    CurrentPlanSerializerForNormalUser,
)
from ..tasks import send_new_network_mail
from users.forms import PeerPasswordResetForm
from users.models import Profile
from personal_ai.views import APIViewMixin

CONFIGURATIONS = settings.CONFIGURATIONS
api_key = getattr(settings, "GOOGLE_API_KEY")

BACKEND = "registration.backends.simple.SimpleBackend"


ALL_TIME = 0
TODAY = 1
YESTERDAY = 2
LASTWEEK = 3
THISWEEK = 4
LASTMONTH = 5
THISMONTH = 6
TIMEFRAMECHOICES = [
    ("All Time", ALL_TIME),
    ("Today", TODAY),
    ("Yesterday", YESTERDAY),
    ("Last WeeK", LASTWEEK),
    ("Last Month", LASTMONTH),
    ("This WeeK", LASTMONTH),
    ("This Month", THISMONTH),
]


#
# Simplified views to hang as subresources (only support GET)
#


def validate_uuid4(uuid_string):
    try:
        UUID(uuid_string, version=4)
    except ValueError:
        return False
    except TypeError:
        return False
    return True


class ParseError(Exception):
    pass


class NetworkListView(generics.GenericAPIView):
    """
    Lists all the networks.

    near -- Filter Networks within the radius limit
    query -- Filter Networks matching the query provided
    filter -- Filter networks with network_type

    url: alpha/networks/

    form: networks.forms.NetworkCreateForm
    """

    fields = [
        {
            "name": "type",
            "required": True,
            "description": "Network type",
            "schema": coreschema.String(),
        },
        {
            "name": "name",
            "required": False,
            "description": "Name",
            "schema": coreschema.String(),
        },
        {
            "name": "phone_number",
            "required": False,
            "description": "Phone Number",
            "schema": coreschema.String(),
        },
        {
            "name": "first_name",
            "required": False,
            "description": "First Name",
            "schema": coreschema.String(),
        },
        {
            "name": "last_name",
            "required": False,
            "description": "Last Name",
            "schema": coreschema.String(),
        },
        {
            "name": "state",
            "required": True,
            "description": "State",
            "schema": coreschema.String(),
        },
        {
            "name": "sub_type",
            "required": True,
            "description": "Network Sub Type",
            "schema": coreschema.String(),
        },
        {
            "name": "verify",
            "required": True,
            "description": "Verify",
            "schema": coreschema.String(),
        },
    ]
    for f in NetworkCreateForm().fields:
        fields.append(
            {
                "name": f,
                "required": NetworkCreateForm().fields[f].required,
                "description": NetworkCreateForm().fields[f].help_text,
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

    serializer_class = NetworkSerializer

    def paginate(self, queryset):
        """Paginator for all views."""

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(page, many=True, user=self.user)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(queryset, many=True, user=self.user)
        return Response(serializer.data)

    def get(self, request):
        """Returns a list of networks associated with a account"""

        params = request.GET
        self.user = request.user
        self.point = None

        queryset = Network.objects.filter(
            state=Network.States.Active.value, verified=True
        )
        # queryset = queryset.filter(Q(expires__gte=datetime.utcnow()) | Q(expires__isnull=True))
        filter_type = params.get("filter", None)
        network_type = params.get("network_type")
        country = params.get("country")
        if network_type and network_type in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[network_type]["value"]
            queryset = queryset.filter(network_type=network_type)
        if country and Country.objects.filter(uid=country).exists():
            queryset = queryset.filter(country_id=country)

        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        if filter_type is not None:
            queryset = queryset.filter(network_type=filter_type)

        queryset = queryset.select_related()
        if network_type:
            queryset = queryset.order_by("name")
        else:
            queryset = queryset.order_by("coverage")
        return self.paginate(queryset)

    def post(self, request):

        # user_agent = request.META.get('HTTP_USER_AGENT', '')
        data = request.POST.copy()
        self.data = data
        network_type = data.get("type", "")
        if not network_type:
            raise ErrorBadRequest("type needs to be specified")
        user_credentials = {}
        name = data.get("name")
        user = self.user = request.user
        if Network.objects.filter(Q(name=name) | Q(name_tr=name)).exists():
            raise ErrorBadRequest(
                _("Network with name %(name)s exists") % {"name": name}
            )

        if data.get("phone_number"):
            phone_number = data.get("phone_number")
            if phone_number:
                country_code = phone_number.split("-")[0]
                country = Country.objects.filter(country_code=country_code).first()
                phone_number = phone_number.replace("-", "")
                if User.objects.filter(username=phone_number).exists():
                    user = User.objects.get(username=phone_number)
                    self.user = user
                    data["admin"] = user.id
                else:
                    user = User.objects.create(username=phone_number)
                    user.set_password(data.get("password"))
                    user.save()
                    self.user = user
                    data["admin"] = user.id
                    profile = user.profile
                    if country:
                        profile.country = country
                        profile.phone_number = phone_number
                        city = City.objects.filter(
                            country=country, timezone__isnull=False
                        ).first()
                        if city:
                            profile.timezone = city.timezone.name
                        profile.save()
                if data.get("first_name"):
                    user.first_name = data.get("first_name")
                if data.get("last_name"):
                    user.last_name = data.get("last_name")
                user.save()
                user_credentials = get_tokens_for_user(user)
        else:
            if not request.user.is_authenticated:
                raise ErrorPermissions()
            data["admin"] = request.user.id
        state = data.get("state", None)
        if state and state == "invite_only":
            data.pop("state")
        type_resp = CONFIGURATIONS.get(network_type, None)
        # search_sub_type = False

        sub_type_resp = {}
        # if type_resp is None:
        sub_type = data.get("sub_type", "")
        channel_type = sub_type.upper()
        if network_type and sub_type:
            for k, j in CONFIGURATIONS[network_type].items():
                if k == "sub_type":
                    for sub_type in j:
                        if sub_type == channel_type:
                            sub_type_resp = j[sub_type]

        data["networkType"] = type_resp["value"]
        if sub_type_resp:
            data["subType"] = sub_type_resp["value"]
        else:
            data["subType"] = "5.0"
        data["verify"] = (
            True
            if data.get("verify") and data["verify"] in ["True", "true", 1, "1"]
            else False
        )
        form = NetworkCreateForm(data)

        if form.is_valid():
            network = form.save()
            network.country = self.user.profile.country
            network.network_type = int(network.network_type)
            network.state = Network.States.Active.value
            # Uncomment me
            # if state and state == 'invite_only':
            #     network.api_request_state = Network.ApiRequestStates.Invite_Only.value
            if not network.name_en and network.name_tr:
                network.name = network.name_tr
            network.coverage = Network.CoverageTypes.Global.value
            network.save()
            network.share_url = generate_branch_io_share_url(network)
            network.save()
            form.save_m2m_relations(network)
            network.delete_from_cache()

            member = Member(user=user, network=network)
            if network.api_request_state == Network.ApiRequestStates.Invite_Only.value:
                member.state = Member.States.Pending.value
            elif state and state.isdigit() and int(state) in Member.States.as_values():
                member.state = int(state)
            member.save()
            update_visible_users_with_member_creation.delay(
                str(member.uid), channel_uid=None
            )

            folder = Folder.objects.get_or_create(
                name=_("My Favorites"),
                network=member.network,
                user=member.user,
                collaboration=False,
                visible=False,
            )[0]
            folder.save()
            member.folder = folder
            todolist = Folder.objects.get_or_create(
                name=_("My Todo List"),
                network=member.network,
                status_post=False,
                repeat_cycle=Folder.RepeatCycles.DAILY.value,
                user=member.user,
                collaboration=False,
                visible=False,
                issue_collection=True,
                collection_type=Folder.CollectionTypes.TODOLIST.value,
            )[0]
            todolist.save()
            # Post.create_todolist_post(todolist)
            todo_uids = [
                "78dddd27-58d6-410e-824d-7add58aa1cf7",
                "b92b9ac9-6911-44fd-a72b-cfe7a168b872",
                "c3755416-f8b0-4c02-89ae-a1b5cf8aa93c",
                "ac0032c6-81ef-495b-87a7-1d2e8608cc89",
            ]
            for todo in ToDo.objects.filter(uid__in=todo_uids):
                todo.pk = None
                todo.save()
                todo.folder = todolist
                todo.saved_from = "networks/views/networks/ln:310"
                todo.save()
            member.todolist = todolist
            network_availability_statuses = (
                member.network.availability_choices.all().first()
            )
            default_availability = _(getattr(network_availability_statuses, "name", ""))
            member.availability_status = self.data.get(
                "availabilityStatus", default_availability
            )
            member.save()

            network.create_default_apps()
            network.delete_from_cache()
            data = NetworkSerializer(instance=network, user=user).data
            if not data["membership_uid"]:
                data["membership_uid"] = str(member.uid)
            #  create a subscription for network
            try:
                if network.admin:
                    send_new_network_mail.delay(
                        network_name=network.name,
                        admin_name=network.admin.get_full_name(),
                        admin_phone=network.admin.username,
                        admin_email=network.admin.email,
                    )
            except AttributeError as e:
                print("Failed Sending email", e)
            try:
                network.create_trial_subscription()
            except:
                print(
                    "Failed to create subscription for {0}-{1}".format(
                        network.name, network.uid
                    )
                )
            #  create a subscription for network ends
            if user_credentials:
                # data.update(user_credentials)
                from users.serializers import ProfileSerializer

                serializer = ProfileSerializer(instance=self.user.profile)
                user_data = serializer.data
                user_data.update(user_credentials)
                udid = uuid4().hex
                user_data["device_token"] = udid
                data.update({"user": user_data})

            return Response(data, status=status.HTTP_201_CREATED)
        else:
            raise ErrorBadRequest(form.errors)


class NetworkDetailView(BaseView):
    """
    Displays the details of the network with provided <uid>.
    Allows to modify/update network details if the requesting user is the admin of network.

    url: alpha/networks/<network_uid>/

    form: networks.forms.NetworkForm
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
            "name": "send_weekly_report",
            "required": False,
            "description": "send Weekly Report",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "privacy_settings",
            "required": True,
            "description": "Privacy Settings",
            "schema": coreschema.Object(),
        },
    ]

    for f in NetworkForm().fields:
        fields.append(
            {
                "name": f,
                "required": NetworkForm().fields[f].required,
                "description": NetworkForm().fields[f].help_text,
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

    serializer_class = NetworkSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(",")
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest(_("Invalid near parameter"))

    def load_and_check_ownership(self, network_uid):
        """
        Loads database objects and checks ownership.
        """
        network = get_object_or_404(Network, pk=network_uid)
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(
                network=network, type=Member.Types.Admin.value, user=self.user
            ).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()
        # # First check the user owns the account
        # if not self.user.id == network.admin_id:
        #     raise ErrorPermissions()
        return network

    def get(self, request, network_uid):
        result = {}
        network = self.network

        active_member_count = Member.objects.filter(
            network=network, state=Member.States.Active.value
        ).count()
        pending_member_count = Member.objects.filter(
            network=network, state=Member.States.Pending.value
        ).count()

        network.pending_memberships_count = pending_member_count
        network.active_memberships_count = active_member_count

        if not (self.user.is_authenticated and self.member):
            result = NetworkSerializer(instance=network, user=self.user).data
            result["channels"] = []
            result["membership"] = None
            return Response(result, status=status.HTTP_200_OK)

        if (
            network.state
            not in [Network.States.Draft.value, Network.States.Inactive.value]
        ) and network.verified:

            result = NetworkSerializer(instance=network, user=self.user).data

            result["channels"] = []
            for item in (
                ChannelMember.objects.filter(
                    channel__archived=False,
                    channel__network_id=network.uid,
                    member__user_id=self.user.id,
                    state=ChannelMember.States.Active.value,
                )
                .select_related("channel", "member")
                .only(
                    "channel_id",
                    "channel__name",
                    "channel__access",
                    "member__user_id",
                    "member__state",
                    "type",
                    "channel__moderator_id",
                )
            ):
                result["channels"].append(
                    {
                        "uid": item.channel_id,
                        "name": item.channel.name,
                        "channelMemberType": item.member_type,
                        "access": item.channel.access,
                    }
                )

            result["membership"] = None
            if self.user and self.member:
                issues = Issue.objects.filter(user=OuterRef("user"), network=network)
                todos = ToDo.objects.filter(user=OuterRef("user"), network=network)
                customers = Customer.objects.filter(
                    user=OuterRef("user"), network=network
                )
                member = self.member
                member_status = (
                    Member.objects.filter(uid=member.uid)
                    .annotate(
                        **{
                            "tasksExists": Count(todos.only("pk")[:1]),
                            "issuesExists": Count(issues.only("pk")[:1]),
                            "customerExists": Count(customers.only("pk")[:1]),
                        }
                    )
                    .values("tasksExists", "issuesExists", "customerExists")
                    .order_by("?")
                    .first()
                )

                member_type = Member.Types.to_slug(member.type)
                if network.admin_id == member.user_id:
                    member_type = "admin"

                result["membership"] = {
                    "uid": str(member.uid),
                    "state": member.state,
                    "memberType": member_type,
                    "is_manager": member.is_manager,
                    "userItems": {
                        "tasksExists": bool(member_status["tasksExists"]),
                        "issuesExists": bool(member_status["issuesExists"]),
                        "customerExists": bool(member_status["customerExists"]),
                    },
                    "favorite_id": member.folder_id,
                    "activity_notification_count": member.activity_notification_count,
                    "privacy_settings": member.privacy_settings,
                    "muted": UserNotification.objects.filter(
                        user=member.user, network=member.network
                    )
                    .first()
                    .uid
                    if UserNotification.objects.filter(
                        user=member.user, network=member.network
                    ).exists()
                    else None,
                    "manager": {
                        "uid": member.manager_id,
                        "user_id": member.manager.user_id,
                    }
                    if member.manager_id
                    else {},
                }

                result["membership"]["start_day"] = member.start_day
                result["membership"]["end_day"] = member.end_day

                if member.member_role_id:
                    result["membership"]["memberRole"] = member.get_member_role_info(
                        self.user
                    )
                    services = member.get_member_based_services(self.network)
                    if services is not None:
                        result["services"] = services

            plan_data = cache.get(f"{network.uid}-plan")
            if plan_data:
                result["subscription"] = plan_data
            else:
                current_plan = (
                    NetworkCurrentPlan.objects.filter(network=network)
                    .select_related("network", "user")
                    .prefetch_related("subscription_template")
                    .first()
                )
                result["subscription"] = {}
                if current_plan:
                    plan_data = NetworkCurrentPlanBaseSerializer(
                        instance=current_plan
                    ).data
                    cache.set(f"{network.uid}-plan", plan_data, 14400)
                    result["subscription"] = plan_data
            return Response(result, status=status.HTTP_200_OK)

    def put(self, request, network_uid):

        network = self.load_and_check_ownership(network_uid)
        form = NetworkForm(self.data, instance=network)
        privacy_settings = self.data.get("privacy_settings", None)

        if form.is_valid():
            network = form.save()

            false_list = [False, "false", "False", "FALSE", 0, "0"]
            true_list = [True, "true", "True", "TRUE", 1, "1"]
            if (
                "send_weekly_report" in self.data
                and self.data["send_weekly_report"] in true_list
            ):
                network.send_weekly_report = True
            elif (
                "send_weekly_report" in self.data
                and self.data["send_weekly_report"] in false_list
            ):
                network.send_weekly_report = False

            if privacy_settings:
                network.privacy_settings = privacy_settings
            else:
                network.privacy_settings = None
            network.save()
            form.save_m2m(network)
            network.delete_from_cache()
            serializer = NetworkSerializer(instance=network, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)
        if "points_table_privacy" in form.errors:
            form.errors[
                "points_table_privacy"
            ] += Network.PointsTablePrivacyChoices.EveryOne.as_slugs()
        raise ErrorBadRequest(form.errors)

    def delete(self, request, network_uid):
        network = self.load_and_check_ownership(network_uid)
        if network.admin != self.user:
            raise ErrorPermissions()
        Member.objects.filter(network=network).delete()
        Post.objects.filter(network=network).delete()
        ToDo.objects.filter(network=network).delete()
        Issue.objects.filter(network=network).delete()
        network.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class GalleryForNetworkListView(GalleryListView):
    PARENT_CLASS = Network


class PostCategoryListViewBase(BaseView):

    serializer_class = CategorySerializer

    fields = [
        {
            "name": "name",
            "required": False,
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

    def get(self, request, network_uid):
        network = self.network
        data = cache.get(f"{self.user.id}-post-cats")

        if data:
            return Response(data)

        queryset = (
            network.post_category.all()
            .only("service_category", "name", "slug")
            .distinct()
        )

        if not self.member:
            raise ErrorPermissions()

        products = Product.active_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        ).only("name", "slug")
        projects = Project.active_objects.filter(
            network=network, visible_users__contains=[self.user.id]
        ).only("name", "slug")

        data = {
            "meta": {"total_count": queryset.count()},
            "objects": CategorySerializer(queryset, many=True).data,
            "offerCategories": CategorySerializer(
                queryset.filter(type=Post.Types.OFFER.value).order_by("name"), many=True
            ).data,
            "eventCategories": CategorySerializer(
                queryset.filter(type=Post.Types.EVENT.value).order_by("name"), many=True
            ).data,
            "postCategories": CategorySerializer(
                queryset.filter(type=Post.Types.POST.value).order_by("name"), many=True
            ).data,
            "issueProducts": ProductBaseSerializer(products, many=True).data,
            "issueProjects": ProjectBaseSerializer(projects, many=True).data,
        }

        cache.set(f"{self.user.id}-post-cats", data, 82800)
        return Response(data)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        name = self.data.get("name")
        slug = slugify(name)
        if network.post_category.filter(slug=slug).exists():
            raise ErrorBadRequest("Category with same slug already exists")
        category = Category(name=name, slug=slug, type=Post.Types.POST.value)
        category.save()
        network.post_category.add(category)
        serializer = CategorySerializer(
            instance=category, network=network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class NetworkCategoryDetailView(BaseView):
    def delete(self, request, network_uid, slug):
        network = get_object_or_404(Network, pk=network_uid)
        category = network.post_category.filter(slug=slug).first()
        if not category:
            raise ErrorBadRequest("Invalid slug")
        network.post_category.remove(category)
        return Response(status=status.HTTP_204_NO_CONTENT)


class NetworksSearchListView(BaseView):

    """
    Endpoint to search networks and to create networks or requests according to settings.
    If network type is enabled for country and verified data is there in target table, network is created
    with network type template and the data from target table.
    If network type is restricted for country, a request for network creation is created.
    If network type given is not found in main networks type, it is searched in sub networks and searching is
    done accordingly.

    query -- query with which the network is to be searched. This can be name, website or post code.
    type -- network type of network to be searched.

    url: alpha/networks/search
    """

    serializer_class = NetworkSerializer

    def check_and_validate_email(self, email):
        validated = False

        def check_valid(email):
            if re.search(r".+@.+\.+", email):
                return (
                    (re.findall(r".+@(.+\..+)", email))[0]
                    if re.findall(r".+@(.+\..+)", email)
                    else False
                )
            else:
                return False

        def check_public_domain(domain):
            if domain in settings.DOMAINS:
                return False
            else:
                return domain

        public_domain = check_public_domain(check_valid(email))
        if public_domain:
            validated = validate_email(email, verify=True)
        return public_domain, validated

    # @use_master
    def get(self, request):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        result = {"requests": None}
        domain_details = {}
        network_type = request.GET.get("type", "")
        request_type = RequestType.objects.get_or_create(slug="network-request")[0]
        search_query = query = request.GET.get("query", "")
        country = self.user.profile.country
        type_resp = CONFIGURATIONS.get(network_type, None)
        search_sub_type = False
        network = None
        filter_conditions = []
        self.network = None
        sub_type_resp = {}
        if type_resp is None:
            channel_type = network_type.upper()
            search_sub_type = True
            for item in CONFIGURATIONS:
                for k, j in CONFIGURATIONS[item].items():
                    if k == "sub_type":
                        for sub_type in j:
                            if sub_type == channel_type:
                                network_type = item
                                sub_type_resp = j[sub_type]
                                type_resp = CONFIGURATIONS[item]
        if not country and network_type != "enterprise":
            raise ErrorBadRequest(_("User must have a country enabled"))
        if (
            country
            and type_resp["volunteer"] in country.get_network_service
            and country.get_network_service[type_resp["volunteer"]]
        ):
            type_resp["discovery"] = "List"
        if not network_type:
            raise ErrorBadRequest(_("Please specify a network type."))
        if type_resp["discovery"] == "Search" and not query:
            raise ErrorBadRequest(_("You must provide a query."))

        qs = Network.objects.filter(
            verified=True,
            network_type=type_resp["value"],
            state=Network.States.Active.value,
        )
        if search_sub_type:
            qs = Network.objects.filter(
                verified=True,
                sub_type=sub_type_resp["value"],
                network_type=type_resp["value"],
                state=Network.States.Active.value,
            )
        if query.endswith("@"):
            query = query.split("@")[0]

        if "@" in query:
            search_query = query.split("@")[1].split(".")[0]
        if urlparse(query).netloc:
            uris = urlparse(query).netloc.split(".")
            if len(uris) > 2:
                search_query = uris[1]
            else:
                search_query = uris[0]
        if "." in search_query:
            search_query = search_query.split(".")[0]

        if not search_sub_type and sub_type_resp:
            filter_conditions.append(Q(sub_type=sub_type_resp["value"]))
        if country and network_type != "enterprise":
            filter_conditions.append(
                Q(country__isnull=True)
                | Q(country=country)
                | Q(coverage=Network.CoverageTypes.Global.value)
            )
            if (
                not query
                and type_resp["volunteer"] in country.get_network_service
                and country.get_network_service[type_resp["volunteer"]]
            ):
                filter_conditions.append(Q(volunteer_network=True))
        qs = (
            qs.filter(reduce(lambda a, b: a & b, filter_conditions))
            if filter_conditions
            else qs
        )
        qs = qs.fulltext(search_query)
        # serializer = NetworkSerializer(qs, network=self.network, user=self.user, many=True)
        for i in qs:
            i.delete_from_cache()
        result["objects"] = NetworkSerializer(qs, user=self.user, many=True).data
        if not qs.exists():
            if (
                network_type != "enterprise"
                and country.get_network_permission(network_type)
                == Country.NetworkPermissions.Disabled.value
            ):
                return Response(result)
            if not search_sub_type and type_resp["target"] == "CompanySearch":
                domain_details = None
                if not query:
                    raise ErrorBadRequest(_("You must provide a email."))
                if "@" in query:
                    domain, valid_email = self.check_and_validate_email(query)
                else:
                    domain = query
                    if not len(query.split(".")) >= 1:
                        domain = domain + ".com"
                try:
                    domain_details = whois.whois(domain)
                except:
                    domain_details = {}
                result["search_query"] = search_query
                result["domain_details"] = domain_details

            elif not search_sub_type and type_resp["target"] == "GoogleSearch":
                url = (
                    "https://maps.googleapis.com/maps/api/place/textsearch/json?query=%s&key=%s&types=school"
                    % (query, api_key)
                )
                resp = requests.get(url).json()
                if "results" in resp and len(resp["results"]):
                    resp = resp["results"][0]
                    result["search_results"] = resp
            else:
                if sub_type_resp.get("target"):
                    content_type = ContentType.objects.get(
                        model=sub_type_resp.get("target").lower()
                    )
                else:
                    content_type = ContentType.objects.get(
                        model=type_resp["target"].lower()
                    )
                content_request = None
                content = None
                target = (
                    sub_type_resp.get("target")
                    if sub_type_resp
                    else type_resp["target"]
                )
                content_types = content_type.model_class().objects.filter(
                    country=country
                )
                filter_conditions = [Q(name__icontains=query)]
                content_types = (
                    content_types.filter(reduce(lambda a, b: a & b, filter_conditions))
                    if filter_conditions
                    else content_types
                )
                if content_types.exists():
                    content = content_types[0]
                    if isinstance(content, Network) and content.verified:
                        network.delete_from_cache()
                        result["objects"] = [
                            NetworkSerializer(instance=network, user=self.user).data
                        ]
                else:
                    if (
                        country
                        and target != "City"
                        and (
                            country
                            and country.get_network_permission(network_type)
                            in [
                                Country.NetworkPermissions.Restricted.value,
                                Country.NetworkPermissions.Enabled.value,
                            ]
                            or network_type == "enterprise"
                        )
                    ):
                        content = content_type.model_class()()
                        content.name = query
                        if target == "Network":
                            content.admin = self.user
                            content.name = content.validation_value = query
                        content.country = country
                        content.verified = False
                        content.save()
                        if (
                            country.get_network_permission(network_type)
                            == Country.NetworkPermissions.Restricted.value
                        ):
                            content_request = Request.objects.filter(
                                content_type=ContentType.objects.get_for_model(content),
                                content_uid=content.pk,
                                state=Request.States.ACTIVE.value,
                            ).first()
                            if not content_request:
                                content_request = Request.create(content, request_type)
                                if isinstance(content, Network):
                                    inappnotification_type = (
                                        InAppNotificationType.objects.get(
                                            slug="network-request"
                                        )
                                    )
                                    content.create_inappnotifications(
                                        inappnotification_type, user=self.user
                                    )
                result["requests"] = (
                    RequestSerializer(
                        instance=content_request,
                        network=self.network,
                        user=self.user,
                        many=True,
                    ).data
                    if content_request
                    else {}
                )
                result["search_query"] = search_query
        return Response(result)


class NetworkLocations(GenericView):
    initial = {"key": "value"}
    template_name = "networks_location_add.html"

    @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(NetworkLocations, self).dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        # from django.http import HttpResponseForbidden
        network_uid = kwargs.get("network_uid")
        network = get_object_or_404(Network, pk=network_uid)
        success = True
        # if network.admin == request.user or request.user.is_staff:
        #     success = True
        return render(
            request,
            self.template_name,
            {
                "success": success,
                "network": network,
                "venue_ids": list(
                    network.locations.all().values_list("venue_id", flat=True)
                ),
                "venue_list": network.locations.all(),
                "client_id": settings.FOUR_SQ_CLIENT_ID,
                "client_secret": settings.FOUR_SQ_CLIENT_SECRET,
            },
        )

    def post(self, request, *args, **kwargs):
        network_uid = kwargs.get("network_uid")
        network = get_object_or_404(Network, pk=network_uid)
        data = ast.literal_eval(request.POST.get("data"))
        data = data[0] if data else None
        form = LocationForm(data)
        if form.is_valid():
            location = form.save()
            location.save()
            form.save_m2m(location, user=request.user)
            form.save_details(location)
            location.delete_from_cache()
            member = Member.objects.filter(user=request.user, network=network).first()
            if not network.static_locations:
                network.locations.add(location)
            elif (request.user == network.admin) or (
                member and (member.type == Member.Types.Admin.value)
            ):
                network.locations.add(location)
            if request.is_ajax():
                return HttpResponse(
                    json.dumps({"success": True}), content_type="application/json"
                )
        return render(
            request,
            self.template_name,
            {
                "success": True,
                "network": network,
                "client_id": settings.FOUR_SQ_CLIENT_ID,
                "client_secret": settings.FOUR_SQ_CLIENT_SECRET,
            },
        )

    def delete(self, request, *args, **kwargs):
        network_uid = self.kwargs.get("network_uid")
        received_json_data = json.loads(request.body.decode("utf-8"))
        network = get_object_or_404(Network, pk=network_uid)
        venue_id = received_json_data[0]["venueId"]
        network.locations.filter(venue_id=venue_id).delete()
        network.delete_from_cache()
        if request.is_ajax():
            return HttpResponse(
                json.dumps({"success": True}), content_type="application/json"
            )

        return render(
            request,
            self.template_name,
            {
                "success": True,
                "network": network,
                "client_id": settings.FOUR_SQ_CLIENT_ID,
                "venue_id": venue_id,
                "client_secret": settings.FOUR_SQ_CLIENT_SECRET,
            },
        )


class NetworkCreateToken(GenericView):
    initial = {"key": "value"}
    template_name = "network_token_generate.html"

    @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(NetworkCreateToken, self).dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        # from django.http import HttpResponseForbidden
        network_uid = kwargs.get("network_uid")
        network = get_object_or_404(Network, pk=network_uid)
        success = True
        return render(
            request, self.template_name, {"success": success, "network": network}
        )

    def post(self, request, *args, **kwargs):
        network_uid = kwargs.get("network_uid")
        network = get_object_or_404(Network, pk=network_uid)
        if not network.external_link_key:
            network.external_link_key = str(uuid1())
            network.save()
        return HttpResponse(
            json.dumps({"success": True, "key": network.external_link_key}),
            content_type="application/json",
        )


def get_time_filter(time_frame):
    """Get a time frame based on selected time option."""
    yesterday = datetime.now() - timedelta(days=2)
    today = datetime.now() - timedelta(days=1)
    last_week = datetime.now() - timedelta(days=15)
    this_week = datetime.now() - timedelta(days=8)
    last_month = datetime.now() - timedelta(days=62)
    this_month = datetime.now() - timedelta(days=32)
    date_filter = None
    end_time_filter = datetime.now()
    if time_frame == str(ALL_TIME):
        date_filter = datetime.now() - timedelta(days=9999)
    if time_frame == str(TODAY):
        date_filter = today
    elif time_frame == str(YESTERDAY):
        date_filter = yesterday
    elif time_frame == str(LASTWEEK):
        date_filter = last_week
        end_time_filter = this_week
    elif time_frame == str(THISWEEK):
        date_filter = this_week
    elif time_frame == str(LASTMONTH):
        date_filter = last_month
        end_time_filter = this_month
    elif time_frame == str(THISMONTH):
        date_filter = this_month
    return date_filter, end_time_filter


def staff_group_check(user):
    """Check if a user can access staff page."""
    if user.is_staff:
        return True
    return user.groups.filter(name__in=["Admin", "Staff"]).exists()


@csrf_protect
def get_network_report(request):
    """Filter Networks based on given params and return report."""
    success = False
    if not staff_group_check(request.user):
        return JsonResponse({"success": success})

    if request.method == "GET":
        network_type = request.GET.get("network_type")
        country = request.GET.get("country")
        time_frame = request.GET.get("time_frame")
        if network_type:
            result = []
            qs = Network.objects.filter(
                network_type=network_type,
                state=Network.States.Active.value,
                verified=True,
            )
            if country and country != "all":
                qs = qs.filter(country_id=country)
            for network in qs:
                member_qs = Member.objects.filter(network=network)
                new_member_qs = Member.objects.filter(network=network)
                sign_in_qs = Member.objects.filter(network=network)
                post_qs = Post.objects.filter(
                    network=network, type=Post.Types.POST.value
                )
                buy_sell_qs = Post.objects.filter(
                    network=network, type=Post.Types.OFFER.value
                )
                event_qs = Post.objects.filter(
                    network=network, type=Post.Types.EVENT.value
                )
                comment_qs = Comment.objects.filter(
                    content_uid__in=post_qs.values_list("pk")
                )
                likes_qs = Like.objects.filter(
                    Q(content_uid__in=post_qs.values_list("pk"))
                    | Q(content_uid__in=comment_qs.values_list("pk"))
                )
                todo_qs = ToDo.objects.filter(network=network)
                issue_qs = Issue.objects.filter(network=network)
                date_filter = None
                date_filter, end_time_filter = get_time_filter(time_frame)
                if date_filter:
                    # member_qs = member_qs.filter(joined__gte=date_filter)
                    new_member_qs = new_member_qs.filter(
                        joined__gte=date_filter, joined__lte=end_time_filter
                    )
                    # sign_in_qs = sign_in_qs.filter(network=network).filter(
                    #     posts_last_seen__gte=date_filter, posts_last_seen__lte=end_time_filter)
                    sign_in_qs = sign_in_qs.filter(network=network).filter(
                        user__last_login__gte=date_filter
                    )
                    post_qs = post_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    buy_sell_qs = buy_sell_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    event_qs = event_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    likes_qs = likes_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    comment_qs = comment_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    todo_qs = todo_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                    issue_qs = issue_qs.filter(
                        created__gte=date_filter, created__lte=end_time_filter
                    )
                result.append(
                    {
                        "name": network.name,
                        "members": member_qs.count(),
                        "new_members": new_member_qs.count(),
                        "sign_in": sign_in_qs.count(),
                        "posts": post_qs.count(),
                        "comments": comment_qs.count(),
                        "likes": likes_qs.count(),
                        "buy_sell": buy_sell_qs.count(),
                        "events": event_qs.count(),
                        "issues": issue_qs.count(),
                        "todo": todo_qs.count(),
                    }
                )
            success = True
            return JsonResponse({"success": success, "result": result})

        return JsonResponse({"success": success})


class NetworksReportView(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = "reports.html"

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworksReportView, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworksReportView, self).get_context_data(**kwargs)
        network_types = [
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ]
        countries = Country.objects.all().values("name", "code", "pk")

        context.update(
            {
                "network_types": network_types,
                "countries": countries,
                "time_frame_choices": TIMEFRAMECHOICES,
            }
        )
        return context


class UniversityInvitesReport(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = "university_stats.html"

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(UniversityInvitesReport, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(UniversityInvitesReport, self).get_context_data(**kwargs)
        network_type_university = 1
        universities = Network.objects.filter(
            network_type=network_type_university,
            state=Network.States.Active.value,
            verified=True,
        ).values("name", "pk")
        context.update(
            {
                "universities": universities,
                # 'invites': invites,
            }
        )
        return context


@csrf_protect
def get_user_network_engagement_report(request):
    """Filter Networks based on given params and return report."""
    if not staff_group_check(request.user):
        return JsonResponse({"success": False})
    if request.method == "GET":
        network_uid = request.GET.get("network_uid")
        network = Network.objects.get(uid=network_uid)
        d = datetime(day=16, month=10, year=2018)
        context = {}
        invites = []
        success = False
        user_data = {}
        for i in (
            Invite.objects.filter(created__gte=d)
            .values("invited_user", "user", "context_id")
            .annotate(dcount=Count("invited_user"))
            .order_by("-dcount")
        ):
            invites.append(
                {
                    "invited_user": User.objects.get(
                        id=i["invited_user"]
                    ).profile.get_full_name,
                    "user": User.objects.get(id=i["user"]).profile.get_full_name
                    if i["user"]
                    else None,
                    "network": getattr(
                        Network.objects.filter(uid=network_uid).first(), "name", ""
                    ),
                    "count": i["dcount"],
                }
            )

        for post in (
            network.posts_network.filter(created__gte=d)
            .values("author", "type")
            .annotate(dcount=Count("author"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=post["author"])
            post_type = Post.Types.to_slug(post["type"])
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )

                user_data[author]["count"] += post["dcount"]
            else:
                user_data[author] = {
                    post_type: post["dcount"],
                    "user": author.profile.get_full_name,
                    "count": post["dcount"],
                }

        for folder in (
            network.folders.filter(created__gte=d)
            .values("name", "user")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=folder["user"])
            post_type = "collection"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += folder["dcount"]

            else:
                user_data[author] = {
                    post_type: folder["dcount"],
                    "user": author.profile.get_full_name,
                    "count": folder["dcount"],
                }

        for channel in (
            Channel.objects.filter(network=network)
            .filter(created__gte=d)
            .values("network", "moderator")
            .annotate(dcount=Count("moderator"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=channel["moderator"])
            post_type = "channel"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += channel["dcount"]

            else:
                user_data[author] = {
                    post_type: channel["dcount"],
                    "user": author.profile.get_full_name,
                    "count": channel["dcount"],
                }

        for like in (
            Like.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=d
                ).values_list("uid", flat=True)
            )
            .values("user", "content_uid")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=like["user"])
            post_type = "like"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += like["dcount"]

            else:
                user_data[author] = {
                    post_type: like["dcount"],
                    "user": author.profile.get_full_name,
                    "count": like["dcount"],
                }

        for comment in (
            Comment.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=d
                ).values_list("uid", flat=True)
            )
            .values("user", "content_uid")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=comment["user"])
            post_type = "comment"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += comment["dcount"]

            else:
                user_data[author] = {
                    post_type: comment["dcount"],
                    "user": author.profile.get_full_name,
                    "count": comment["dcount"],
                }
        for todo in (
            ToDo.objects.filter(network=network, created__gte=d)
            .values("assignee", "type")
            .annotate(dcount=Count("assignee"))
            .order_by("-dcount")
        ):
            author = User.objects.filter(id=todo["assignee"]).first()
            if not author:
                continue
            post_type = "todo"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += todo["dcount"]
            else:
                user_data[author] = {
                    post_type: todo["dcount"],
                    "user": author.profile.get_full_name,
                    "count": todo["dcount"],
                }
        for issue in (
            Issue.objects.filter(network=network, created__gte=d)
            .values("assignee", "type")
            .annotate(dcount=Count("assignee"))
            .order_by("-dcount")
        ):
            author = User.objects.filter(id=issue["assignee"]).first()
            if not author:
                continue
            post_type = "issue"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += issue["dcount"]
            else:
                user_data[author] = {
                    post_type: issue["dcount"],
                    "user": author.profile.get_full_name,
                    "count": issue["dcount"],
                }
        context.update({"invites": list(invites), "stats": list(user_data.values())})

        success = True
        return JsonResponse({"success": success, "result": context})

    return JsonResponse({"success": False})


class NetworkReferalReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = "referals.html"

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworkReferalReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworkReferalReports, self).get_context_data(**kwargs)
        network_types = [
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ]
        countries = Country.objects.all().values("name", "code", "pk")

        context.update(
            {
                "network_types": network_types,
                "countries": countries,
                "time_frame_choices": TIMEFRAMECHOICES,
            }
        )

        return context


# @method_decorator(staff_group_check)
@csrf_protect
def get_networks_for_type(request):
    """Filter Networks based on given params and return report."""
    success = False
    if not staff_group_check(request.user):
        return JsonResponse({"success": success})
    if request.method == "GET":
        network_type = request.GET.get("network_type")
        country = request.GET.get("country")
        qs = Network.objects.filter(
            state=Network.States.Active.value, verified=True
        ).order_by("name")
        if not country == "all":
            qs = qs.filter(country_id=country)
        if not network_type == "all":
            qs = qs.filter(network_type=network_type)
        if qs.exists():
            success = True
            result = list(qs.values("uid", "name"))
            return JsonResponse({"success": success, "result": result})
        return JsonResponse({"success": success})


@csrf_protect
def get_network_referrals(request):
    """Referals report."""

    if not staff_group_check(request.user):
        return JsonResponse({"success": False})
    time_frame = request.GET.get("time_frame")
    network_uid = request.GET.get("network_uid")
    date_filter, end_time_filter = get_time_filter(time_frame)
    qs = Invite.objects.all()
    if date_filter:
        qs = qs.filter(created__gte=date_filter, created__lte=end_time_filter)
    if network_uid:
        qs = qs.filter(context_id=network_uid)

    invites = []
    # user_networks_list = []
    # referal_data = {}
    data = {}
    for i in qs:
        network = i.network.uid if i.network else ""
        user_networks = "{0}{1}".format(i.invited_user.pk, str(network))
        if not data.get(user_networks):
            data[user_networks] = {
                "invited_user": i.invited_user.profile.get_full_name,
                "accepted": 1 if i.user else 0,
                "count": 1,
                "network": i.network.name if i.network else "",
            }
        else:
            current = data.get(user_networks)
            accepted = current["accepted"]
            accepted = accepted + 1 if i.user else accepted
            count = current["count"] + 1
            network_name = current["network"]
            data[user_networks] = {
                "invited_user": i.invited_user.profile.get_full_name,
                "count": count,
                "accepted": accepted,
                "network": network_name,
            }
    invites = data.values()
    return JsonResponse({"invites": list(invites)})


class NetworkEngagementsReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = "engagement_reports.html"

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworkEngagementsReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworkEngagementsReports, self).get_context_data(**kwargs)
        network_types = [
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ]
        countries = Country.objects.all().values("name", "code", "pk")

        context.update(
            {
                "network_types": network_types,
                "countries": countries,
                "time_frame_choices": TIMEFRAMECHOICES,
            }
        )

        return context


@csrf_protect
def get_engagements_for_network(request):
    """Engagement report."""

    if not staff_group_check(request.user):
        return JsonResponse({"success": False})
    time_frame = request.GET.get("time_frame")
    network_uid = request.GET.get("network_uid")
    date_filter, end_time_filter = get_time_filter(time_frame)
    context = {}
    invites = []
    success = False
    user_data = {}
    network = Network.objects.filter(uid=network_uid).first()
    if network:
        for post in (
            network.posts_network.filter(
                created__gte=date_filter, created__lte=end_time_filter
            )
            .values("author", "type")
            .annotate(dcount=Count("author"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=post["author"])
            # post_type = Post.Types.to_slug(post['type'])
            post_type = Post.Types.to_slug(post["type"])
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += post["dcount"]
            else:
                user_data[author] = {
                    post_type: post["dcount"],
                    "user": author.profile.get_full_name,
                    "count": post["dcount"],
                }

        for folder in (
            network.folders.filter(
                created__gte=date_filter, created__lte=end_time_filter
            )
            .values("name", "user")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=folder["user"])
            post_type = "collection"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += folder["dcount"]

            else:
                user_data[author] = {
                    post_type: folder["dcount"],
                    "user": author.profile.get_full_name,
                    "count": folder["dcount"],
                }

        for channel in (
            Channel.objects.filter(network=network)
            .filter(created__gte=date_filter, created__lte=end_time_filter)
            .values("network", "moderator")
            .annotate(dcount=Count("moderator"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=channel["moderator"])
            post_type = "channel"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += channel["dcount"]

            else:
                user_data[author] = {
                    post_type: channel["dcount"],
                    "user": author.profile.get_full_name,
                    "count": channel["dcount"],
                }

        for like in (
            Like.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=date_filter, created__lte=end_time_filter
                ).values_list("uid", flat=True)
            )
            .values("user", "content_uid")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=like["user"])
            post_type = "like"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += like["dcount"]

            else:
                user_data[author] = {
                    post_type: like["dcount"],
                    "user": author.profile.get_full_name,
                    "count": like["dcount"],
                }

        for comment in (
            Comment.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=date_filter, created__lte=end_time_filter
                ).values_list("uid", flat=True)
            )
            .values("user", "content_uid")
            .annotate(dcount=Count("user"))
            .order_by("-dcount")
        ):
            author = User.objects.get(id=comment["user"])
            post_type = "comment"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += comment["dcount"]

            else:
                user_data[author] = {
                    post_type: comment["dcount"],
                    "user": author.profile.get_full_name,
                    "count": comment["dcount"],
                }
        for todo in (
            ToDo.objects.filter(
                network=network, created__gte=date_filter, created__lte=end_time_filter
            )
            .values("assignee", "type")
            .annotate(dcount=Count("assignee"))
            .order_by("-dcount")
        ):
            author = User.objects.filter(id=todo["assignee"]).first()
            if not author:
                continue
            post_type = "todo"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += todo["dcount"]
            else:
                user_data[author] = {
                    post_type: todo["dcount"],
                    "user": author.profile.get_full_name,
                    "count": todo["dcount"],
                }
        for issue in (
            Issue.objects.filter(
                network=network, created__gte=date_filter, created__lte=end_time_filter
            )
            .values("assignee", "type")
            .annotate(dcount=Count("assignee"))
            .order_by("-dcount")
        ):
            author = User.objects.filter(id=issue["assignee"]).first()
            if not author:
                continue
            post_type = "issue"
            if author in user_data:
                user_data[author][post_type] = (
                    user_data[author][post_type] + 1
                    if post_type in user_data[author]
                    else 1
                )
                user_data[author]["count"] += issue["dcount"]
            else:
                user_data[author] = {
                    post_type: issue["dcount"],
                    "user": author.profile.get_full_name,
                    "count": issue["dcount"],
                }
        context.update({"invites": list(invites), "stats": list(user_data.values())})

        success = True
        return JsonResponse({"success": success, "result": context})

    return JsonResponse({"success": success})


class UserReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = "user_report.html"

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(UserReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(UserReports, self).get_context_data(**kwargs)
        context.update(
            {
                "time_frame_choices": TIMEFRAMECHOICES,
            }
        )

        return context


@csrf_protect
def get_user_details(request):
    """Engagement report."""
    if not staff_group_check(request.user):
        return JsonResponse({"success": False})
    query = request.GET.get("query")
    users = User.objects.filter(
        Q(username__icontains=query)
        | Q(profile__uid=query)
        | Q(first_name__icontains=query)
        | Q(last_name__icontains=query)
        | Q(email__icontains=query)
    )
    data = []
    for user in users:
        memberships = Member.objects.filter(user=user)
        data.append(
            {
                "uid": user.id,
                "name": user.profile.get_full_name,
                "username": user.profile.uid,
                "city": user.profile.city.name if user.profile.city else "",
                "country": user.profile.country.name if user.profile.country else "",
                "sex": user.profile.gender,
                "email": user.email,
                "last_sign": user.last_login.strftime("%d %B %Y, %H:%M:%S %p")
                if user.last_login
                else None,
                "joined": user.date_joined.strftime("%d %B %Y, %H:%M:%S %p"),
                "membership": memberships.count(),
            }
        )

    return JsonResponse({"data": data})


@csrf_protect
def get_user_membership_engagement_details(request):
    """Engagement report."""
    if not staff_group_check(request.user):
        return JsonResponse({"success": False})

    time_frame = request.GET.get("time_frame")
    user_id = request.GET.get("user_id")
    date_filter, end_time_filter = get_time_filter(time_frame)
    user_data = {}
    memberships = Member.objects.filter(user__id=user_id)

    for member in memberships.select_related("network"):
        network = member.network
        network_posts = network.posts_network.filter(
            created__gte=date_filter, created__lte=end_time_filter, author=member.user
        )
        for post_type_id, post_type_name in Post.Types.as_user_friendly():
            posts_count = network_posts.filter(type=post_type_id).count()
            post_type = post_type_name.lower()

            if member in user_data:
                user_data[member][post_type] = (
                    user_data[member][post_type] + posts_count
                    if post_type in user_data[member]
                    else posts_count
                )
                user_data[member]["count"] += posts_count
            else:
                user_data[member] = {
                    post_type: posts_count,
                    "user": get_user_full_name(member.user),
                    "count": posts_count,
                }

        folder_count = network.folders.filter(
            created__gte=date_filter, created__lte=end_time_filter, user=member.user
        ).count()
        post_type = "collection"
        if member in user_data:
            user_data[member][post_type] = (
                user_data[member][post_type] + folder_count
                if post_type in user_data[member]
                else folder_count
            )
            user_data[member]["count"] += folder_count

        else:
            user_data[member] = {
                post_type: folder_count,
                "user": member.user.profile.get_full_name,
                "count": folder_count,
            }

        moderated_channel_count = Channel.objects.filter(
            network=network,
            created__gte=date_filter,
            created__lte=end_time_filter,
            moderator=member.user,
        ).count()

        if member in user_data:
            user_data[member]["channel"] = (
                user_data[member]["channel"] + moderated_channel_count
                if "channel" in user_data[member]
                else moderated_channel_count
            )
            user_data[member]["count"] += moderated_channel_count

        else:
            user_data[member] = {
                "channel": moderated_channel_count,
                "user": get_user_full_name(member.user),
                "count": moderated_channel_count,
            }
        joined_channel_count = ChannelMember.objects.filter(
            member=member, created__gte=date_filter, created__lte=end_time_filter
        ).count()

        if member in user_data:
            user_data[member]["member_channel"] = (
                user_data[member]["member_channel"] + joined_channel_count
                if "member_channel" in user_data[member]
                else joined_channel_count
            )
            user_data[member]["count"] += joined_channel_count

        else:
            user_data[member] = {
                "member_channel": moderated_channel_count,
                "user": get_user_full_name(member.user),
                "count": moderated_channel_count,
            }
        posts_uid = network.posts_network.filter(
            created__gte=date_filter, created__lte=end_time_filter
        ).values_list("uid", flat=True)
        comments_uid = Comment.objects.filter(content_uid__in=posts_uid).values_list(
            "uid", flat=True
        )
        like_counted_tobe_list = list(posts_uid) + list(comments_uid)
        like_count = Like.objects.filter(
            user=member.user, content_uid__in=like_counted_tobe_list
        ).count()
        if member in user_data:
            user_data[member]["like"] = (
                user_data[member]["like"] + like_count
                if "like" in user_data[member]
                else like_count
            )
            user_data[member]["count"] += like_count

        else:
            user_data[member] = {
                "like": like_count,
                "user": get_user_full_name(member.user),
                "count": like_count,
            }

        comment_count = Comment.objects.filter(
            user=member.user,
            content_uid__in=network.posts_network.filter(
                created__gte=date_filter, created__lte=end_time_filter
            ).values_list("uid", flat=True),
        ).count()
        if member in user_data:
            user_data[member]["comment"] = (
                user_data[member]["comment"] + comment_count
                if "comment" in user_data[member]
                else comment_count
            )
            user_data[member]["count"] += comment_count

        else:
            user_data[member] = {
                "comment": comment_count,
                "user": get_user_full_name(member.user),
                "count": comment_count,
            }
        network_role_data = {
            "network": member.network.name,
            "role": member.member_role.role.name if member.member_role else "",
        }
        if user_data.get(member):
            user_data.get(member).update(network_role_data)
        else:
            user_data[member] = network_role_data

    return JsonResponse({"stats": list(user_data.values())})


class SubscriptionTemplateListViewBase(BaseView):
    # Lists all network departments.

    serializer_class = SubscriptionTemplateSerializer

    def get(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)
            queryset = network.membership_levels.all().order_by("name")
            query = self.request.GET.get("query", None)
            if query is None:
                resp = {
                    "meta": {"total_count": queryset.count()},
                    "objects": [obj.summarized for obj in queryset],
                }
                return Response(resp)
            else:
                queryset = queryset.filter(name__icontains=query)
                return self.paginate(queryset)
        except ParseError as e:
            raise ErrorBadRequest(e.message)


class NetworkMutesView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/mutes/

    """

    fields = [
        {
            "name": "mute_period",
            "required": False,
            "description": "Mute Period",
            "schema": coreschema.String(),
        },
        {
            "name": "notification_type",
            "required": False,
            "description": "Notification Type",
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

    serializer_class = UserNetworkNotificationSettingSerializer

    def get(self, request, network_uid):
        """Returns a list of networks associated with a account"""

        params = request.GET

        network = get_object_or_404(Network, pk=network_uid)

        queryset = UserNetworkNotificationSetting.objects.filter(
            network=network, user=self.user
        )
        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        return self.paginate(queryset)

    def post(self, request, network_uid):

        # user_agent = request.META.get('HTTP_USER_AGENT', '')
        network = get_object_or_404(Network, pk=network_uid)
        mute = UserNetworkNotificationSetting.objects.get_or_create(
            network=network, user=self.user
        )[0]
        mute_period = self.data.get("mute_period")
        if mute_period:
            mute.mute_period = UserNetworkNotificationSetting.MutePeriod.from_slug(
                mute_period
            )
        notification_type = self.data.get("notification_type")
        if notification_type:
            mute.notification_type = (
                UserNetworkNotificationSetting.NotificationType.from_slug(
                    notification_type
                )
            )
        mute.mute_from = datetime.utcnow()
        mute.save()
        network.delete_from_cache()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)


class NetworkMuteDetailView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/mute/<mute_uid>/

    """

    fields = [
        {
            "name": "mute_period",
            "required": False,
            "description": "Mute Period",
            "schema": coreschema.String(),
        },
        {
            "name": "notification_type",
            "required": False,
            "description": "Notification Type",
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

    serializer_class = UserNetworkNotificationSettingSerializer

    def get(self, request, network_uid, mute_uid):
        """Returns a list of networks associated with a account"""

        network = get_object_or_404(Network, pk=network_uid)
        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        if (
            mute.user != self.user
            and not Member.objects.filter(user=self.user, network=network).exists()
        ):
            raise ErrorPermissions()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, mute_uid):

        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        network = get_object_or_404(Network, pk=network_uid)
        if (
            mute.user != self.user
            and not Member.objects.filter(user=self.user, network=network).exists()
        ):
            raise ErrorPermissions()
        mute_period = self.data.get("mute_period")
        if mute_period:
            mute.mute_period = UserNetworkNotificationSetting.MutePeriod.from_slug(
                mute_period
            )
        notification_type = self.data.get("notification_type")
        if notification_type:
            mute.notification_type = (
                UserNetworkNotificationSetting.NotificationType.from_slug(
                    notification_type
                )
            )
        mute.mute_from = datetime.utcnow()
        mute.save()
        network.delete_from_cache()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, mute_uid):
        network = get_object_or_404(Network, pk=network_uid)
        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        if (
            mute.user != self.user
            and not Member.objects.filter(user=self.user, network=network).exists()
        ):
            raise ErrorPermissions()
        mute.delete()
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UsersForNetworkView(BaseView):

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        admin_member = False
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        query = request.GET.get("query", None)
        if query and len(query) < 3:
            return self.paginate(Member.objects.none())
        member = Member.objects.filter(user=self.user, network=network).first()
        if query:
            queryset = Member.objects.filter(
                network=network, state=Member.States.Active.value
            ).filter(
                Q(user__username__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
            )
        else:
            queryset = Member.objects.filter(
                network=network, state=Member.States.Active.value
            )
        channel = request.GET.get("channel", None)
        if member.role and member.role.slug == "external" and not channel:
            channel_uids = ChannelMember.objects.filter(member=member).values_list(
                "channel_id", flat=True
            )
            moderator_ids = Channel.objects.filter(uid__in=channel_uids).values_list(
                "moderator_id", flat=True
            )
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids
            ).values_list("member_id", flat=True)
            queryset = queryset.filter(
                uid__in=member_uids, member_role__role__slug="external"
            ) | Member.objects.filter(network=network, user_id__in=moderator_ids)

        if channel:
            channel = Channel.objects.filter(uid=channel).first()
            if channel:
                if channel.moderator == self.user:
                    admin_member = True
                # else:
                #     admin_member = False
                member_uids = ChannelMember.objects.filter(channel=channel).values_list(
                    "member_id", flat=True
                )
                queryset = queryset.filter(uid__in=member_uids)
            else:
                raise ErrorBadRequest(_("Please provide a valid channel"))
        if not admin_member and member.role.slug != "external" and not channel:
            queryset = queryset.exclude(member_role__role__slug="external")
        if request.GET.get("custom_privacy"):
            custom_privacy = ast.literal_eval(request.GET["custom_privacy"].strip())
            queryset = queryset.filter(user_id__in=custom_privacy)
        if request.GET.get("content_privacy"):
            content_privacy = ast.literal_eval(request.GET["content_privacy"].strip())
            queryset = queryset.filter(role_details__contains=content_privacy)
        return self.paginate(queryset)


class ActiveMembersListView(BaseView):
    """docstring for ActiveMembersListView"""

    fields = [
        {
            "name": "no_task_uid",
            "required": False,
            "description": "No tasks uids",
            "schema": coreschema.Array(),
        },
        {
            "name": "data",
            "required": False,
            "description": "Data",
            "schema": coreschema.Object(),
        },
        {
            "name": "end",
            "required": False,
            "description": "end day",
            "schema": coreschema.Boolean(),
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

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        post = None
        all_users = request.GET.get("all", None)
        post_uid = request.GET.get("post", None)
        if post_uid and not Post.objects.filter(network=network, uid=post_uid).exists():
            raise ErrorBadRequest("Invalid Post")
        else:
            post = Post.objects.filter(uid=post_uid).first()
        if all_users:
            active_users = UserActivityLog.objects.filter(
                network=network, post=post, start_time__date=user_today
            ).values_list("user", flat=True)
        else:
            active_users = UserActivityLog.objects.filter(
                end_time__isnull=True,
                network=network,
                post=post,
                start_time__date=user_today,
            ).values_list("user", flat=True)
        queryset = Member.objects.filter(network=network, user__in=active_users)
        return self.paginate(queryset)

    @method_decorator(ratelimit(key="ip", rate="1/s", method="GET"))
    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        else:
            member = Member.objects.filter(user=self.user, network=network).first()

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        member_id = member.uid
        tasks_uids = []
        todos_uid = []
        total_worked_hours = timedelta(seconds=0)
        workplace_today = self.data.get("workplace_today", None)
        start_time = None
        total_task_hours = 0
        data = self.data.get("data")
        no_task_uids = self.data.get("no_task_uid", [])
        end_time = None
        day_end = self.data.get("end")
        if self.data.get("end"):
            member.end_day = True
            member.start_day = False
        else:
            member.end_day = False
            member.start_day = True
        member.save()
        if not data:
            raise ErrorBadRequest("Invalid request")
        if workplace_today:
            member.workplace_today = workplace_today
            member.save()
            member.delete_from_cache()
        data = ast.literal_eval(data)
        if no_task_uids:
            no_task_uids = ast.literal_eval(no_task_uids)
        if day_end:
            today = user_today
            paused_tasks = ToDo.objects.filter(
                paused_date__date=today,
                network=network,
                status=ToDo.Status.PAUSED.value
            ).filter(
                Q(user=self.user) | Q(assignee=self.user)
            ).exclude(
                ~Q(assignee=self.user) & Q(assignee__isnull=False)
            )

            # List where folder is null
            paused_tasks_without_todolist = paused_tasks.filter(folder__isnull=True)
            no_task_uids.extend([str(t.uid) for t in paused_tasks_without_todolist])

            # List where folder is not null
            for todo in paused_tasks.filter(folder__isnull=False):
                if str(todo.folder_id) in data:
                    data[str(todo.folder_id)].append(str(todo.uid))
                else:
                    data[str(todo.folder_id)] = [str(todo.uid)]

        if no_task_uids:
            if UserActivityLog.objects.filter(
                network=network,
                post=None,
                end_time__isnull=True,
                start_time__date=user_today,
                user=self.user,
            ).exists():
                user_log = UserActivityLog.objects.filter(
                    network=network,
                    post=None,
                    end_time__isnull=True,
                    start_time__date=user_today,
                    user=self.user,
                ).first()
            else:
                # if self.data.get('end'):
                #     raise ErrorBadRequest("User had not done start day")
                user_log = UserActivityLog(post=None, network=network, user=self.user)
                user_log.start_time = timezone.now()
                user_log.save()
            if self.data.get("end"):
                user_log.end_time = timezone.now()
                end_time = user_log.end_time
                user_log.save()
            if not start_time:
                start_time = user_log.start_time
            elif start_time > user_log.start_time:
                start_time = user_log.start_time

            todos_uid = [str(uid) for uid in no_task_uids]

            for todo in ToDo.all_objects.filter(uid__in=todos_uid):
                tasks_uids.append(str(todo.uid))
                if self.data.get("end"):
                    if todo.status != ToDo.Status.CLOSED.value:
                        todo.status = ToDo.Status.CLOSED.value
                        todo.closed_date = timezone.now()
                        todo.saved_from = "networks/views/networks/ln:1695"
                        todo.save()
                        slug = "closed-todo"
                        validate_assign_reward(
                            instance_id=str(todo.uid),
                            instance_type="ToDo",
                            slug=slug,
                            user_id=str(todo.user_id),
                            network_id=str(network.uid),
                        )
                if todos_uid:
                    user_log.tasks_uids = todos_uid
                user_log.save()

        if not data:
            if UserActivityLog.objects.filter(
                network=network,
                post=None,
                end_time__isnull=True,
                start_time__date=user_today,
                user=self.user,
            ).exists():
                user_log = UserActivityLog.objects.filter(
                    network=network,
                    post=None,
                    end_time__isnull=True,
                    start_time__date=user_today,
                    user=self.user,
                ).first()
            else:
                # if self.data.get('end'):
                #     raise ErrorBadRequest("User had not done start day")
                user_log = UserActivityLog(post=None, network=network, user=self.user)
                user_log.start_time = timezone.now()
                user_log.save()

            if self.data.get("end"):
                for user_log in UserActivityLog.objects.filter(
                    network=network,
                    end_time__isnull=True,
                    start_time__date=user_today,
                    user=self.user,
                ):

                    user_log.end_time = timezone.now()
                    end_time = user_log.end_time
                    user_log.save()

                    if not start_time:
                        start_time = user_log.start_time
                    elif start_time > user_log.start_time:
                        start_time = user_log.start_time

                    if user_log.post:
                        time_diff = end_time - user_log.start_time
                        total_worked_hours += time_diff
                        total_hours = time_diff.seconds // 3600
                        total_minutes = (time_diff.seconds // 60) % 60
                        total_time = "%s.%s hours" % (total_hours, total_minutes)
                        if total_hours == 0:
                            total_time = "%s minutes" % total_minutes
                        if todos_uid:
                            task_hours = ToDo.all_objects.filter(uid__in=todos_uid).aggregate(
                                Sum("elapsed_time")
                            )["elapsed_time__sum"]
                        else:
                            task_hours = 0

                        comment_text = _(
                            "Good Bye! I worked %(total_time)s total today and completed %(task_hours)s hours of tasks. I have completed following tasks:"
                        ) % {"total_time": total_time, "task_hours": task_hours if task_hours else "0"}
                        comment = Comment(
                            text=comment_text,
                            user=self.user,
                            network=network,
                            content=user_log.post,
                            post=user_log.post,
                        )
                        comment.save()

        for item in data:
            if ToDoList.objects.filter(uid=item).exists():
                post = None
                todolist = ToDoList.objects.get(uid=item)
                if todolist.repeat_cycle == ToDoList.RepeatCycles.DAILY.value:
                    if Post.objects.filter(
                        folder=todolist, created__date=date.today()
                    ).exists():
                        post = Post.objects.filter(
                            folder=todolist, created__date=date.today()
                        ).first()
                elif todolist.repeat_cycle == ToDoList.RepeatCycles.WEEKLY.value:
                    today = date.today()
                    weekday = today.weekday()
                    start_delta = timedelta(days=weekday)
                    start_of_week = today - start_delta
                    if Post.objects.filter(
                        folder=todolist, created__date__range=[start_of_week, today]
                    ).exists():
                        post = Post.objects.filter(
                            folder=todolist, created__date__range=[start_of_week, today]
                        ).first()
                elif todolist.repeat_cycle == ToDoList.RepeatCycles.MONTHLY.value:
                    today = date.today()
                    start_of_month = today - timedelta(days=today.day - 1)
                    if Post.objects.filter(
                        folder=todolist, created__date__range=[start_of_month, today]
                    ).exists():
                        post = Post.objects.filter(
                            folder=todolist,
                            created__date__range=[start_of_month, today],
                        ).first()
                else:
                    post = Post.objects.filter(folder=todolist).first()
                if not post and todolist.status_post:
                    post = Post.create_todolist_post(todolist)

                if UserActivityLog.objects.filter(
                    network=network,
                    post=post,
                    end_time__isnull=True,
                    start_time__date=user_today,
                    user=self.user,
                ).exists():
                    user_log = UserActivityLog.objects.filter(
                        network=network,
                        post=post,
                        end_time__isnull=True,
                        start_time__date=user_today,
                        user=self.user,
                    ).first()
                else:
                    # if self.data.get('end'):
                    #     raise ErrorBadRequest("User had not done start day")
                    user_log = UserActivityLog(
                        post=post, network=network, user=self.user
                    )
                    user_log.start_time = timezone.now()
                    user_log.save()
                if self.data.get("end"):
                    user_log.end_time = timezone.now()
                    end_time = user_log.end_time
                    user_log.save()
                if not start_time:
                    start_time = user_log.start_time
                elif start_time > user_log.start_time:
                    start_time = user_log.start_time

                todos_uid = [str(uid) for uid in data[item]]
                if not self.data.get("end"):
                    comment_text = _("Good Morning! My todays tasks are:")
                else:
                    time_diff = end_time - user_log.start_time
                    total_worked_hours += time_diff

                    total_hours = time_diff.seconds // 3600
                    total_minutes = (time_diff.seconds // 60) % 60
                    total_time = "%s.%s hours" % (total_hours, total_minutes)
                    if total_hours == 0:
                        total_time = "%s minutes" % total_minutes
                    task_hours = ToDo.all_objects.filter(uid__in=todos_uid).aggregate(
                        Sum("elapsed_time")
                    )["elapsed_time__sum"]
                    comment_text = _(
                        "Good Bye! I worked %(total_time)s total today and completed %(task_hours)s hours of tasks. I have completed following tasks:"
                    ) % {
                        "total_time": total_time,
                        "task_hours": "{:0.2f}".format(task_hours)
                        if task_hours
                        else "0",
                    }
                    total_task_hours += task_hours
                for todo in ToDo.all_objects.filter(uid__in=todos_uid):
                    tasks_uids.append(str(todo.uid))
                    if self.data.get("end"):
                        if todo.status != ToDo.Status.CLOSED.value:
                            todo.status = ToDo.Status.CLOSED.value
                            todo.closed_date = datetime.now()
                            todo.saved_from = "networks/views/networks/ln:1798"
                            todo.save()
                            slug = "closed-todo"
                            validate_assign_reward(
                                instance_id=str(todo.uid),
                                instance_type="ToDo",
                                slug=slug,
                                user_id=todo.user_id,
                                network_id=str(network.uid),
                            )
                    if todos_uid:
                        user_log.tasks_uids = todos_uid
                    user_log.save()
                    todo_title = todo.title
                    if todo.status == ToDo.Status.PAUSED.value:
                        todo_title += "(Paused)"
                    comment_text += "\n • %s" % todo_title
                user_log.save()
                comment = Comment(
                    text=comment_text,
                    user=self.user,
                    network=network,
                    content=post,
                    post=post,
                )
                member_id = member.uid if member else None
                if post:
                    comment.save()
                    if not post.summarized:
                        post.summarized = post.get_serialized_data
                    post.summarized["active_members"] = UserActivityLog.objects.filter(
                        post=post,
                        start_time__date=post.created.date(),
                        network=network,
                        end_time__isnull=True,
                    ).count()
                    post.summarized["total_members"] = UserActivityLog.objects.filter(
                        post=post, start_time__date=post.created.date(), network=network
                    ).count()
                    post.summarized["last_comments"] = CommentSerializer(
                        instance=comment
                    ).data
                    post.summarized["comment_count"] = post.comments.count()
                    post.update_related_counts
                    post.save()
                    post.delete_from_cache()
                    todolist.delete_from_cache()

                validate_assign_reward(
                    instance_id=str(comment.uid),
                    instance_type="Comment",
                    slug="start-end-day",
                    member_id=str(member_id),
                    user_id=self.user.id,
                    network_id=str(network.uid),
                )

            else:
                raise ErrorBadRequest("Invalid todolist uid %s" % item)

        serializer = MemberBaseSerializer(
            instance=member, network=network, user=self.user
        )
        response = serializer.data
        response["start_day"] = False
        response["end_day"] = False
        if end_time:
            response["total_hours"] = (
                end_time - user_log.start_time
            ).total_seconds() // 3600
            response["end_day"] = True
        else:
            response["start_day"] = True

        if self.data.get("end"):
            action_type = "end-day"
            inappnotification_type = InAppNotificationType.objects.get(slug="end-day")
            type_slug = "end_day"

            total_worked_hours = timezone.now() - start_time

            total_hours = total_worked_hours.seconds // 3600
            total_minutes = (total_worked_hours.seconds // 60) % 60
            total_time = "%s.%s hours" % (total_hours, total_minutes)
            total_task_hours = ToDo.all_objects.filter(uid__in=tasks_uids).aggregate(
                Sum("elapsed_time")
            )["elapsed_time__sum"]
            if total_hours == 0:
                total_time = "%s minutes" % total_minutes

            log_text = _(
                "%(total_tasks)s tasks--Day: %(total_time)s--Tasks: %(task_hours)s hours"
            ) % {
                "total_tasks": len(tasks_uids),
                "total_time": total_time,
                "task_hours": "{:0.2f}".format(total_task_hours)
                if total_task_hours
                else "0",
            }
        else:
            action_type = "start-day"
            type_slug = "start_day"
            inappnotification_type = InAppNotificationType.objects.get(slug="start-day")
            log_text = "Day's tasks: %s" % (len(tasks_uids))
            post_to_albato_web_hook.delay("member", str(member.uid))

        ActivityLog.create(member, tasks_uids, type_slug=type_slug, text=log_text)

        import pika
        from django.conf import settings

        # Start the connection
        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()

        body = json.dumps(
            {
                "type": action_type,
                "memberId": str(member_id),
                "networkId": str(network.uid),
            }
        )
        # channel.exchange_declare(exchange=uri, exchange_type='direct')
        channel.queue_declare(
            queue="socketio-queue", durable=True, exclusive=False, auto_delete=False
        )
        channel.basic_publish(exchange="", routing_key="socketio-queue", body=body)

        connection.close()

        if network.notification_settings != Network.NotificationSettings.NONE.value:
            user_log.create_inappnotifications(inappnotification_type)
        return Response(response, status=status.HTTP_200_OK)


class MemberRewardsView(BaseView):
    """docstring for MemberRewardsView"""

    serializer_class = NetworkRewardSerializer

    def custom_paginate(self, queryset):
        """Paginator for all views."""
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page,
                many=True,
                network=self.network,
                user=self.user,
                request_data=self.request.GET,
            )
            d = serializer.data
            return self.get_paginated_response(d)
        else:
            serializer = self.serializer_class(
                queryset,
                many=True,
                network=self.network,
                user=self.user,
                request_data=self.request.GET,
            )
        return Response(serializer.data)

    def get(self, request, network_uid):
        network = self.network
        queryset = (
            Member.objects.filter(network=network, state=Member.States.Active.value)
            .exclude(member_role__role__slug="external")
            .select_related("user", "user__profile")
        )

        filter_by = request.GET.get("filter_by", "Daily")

        user_today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                user_today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

        if filter_by == "Daily":
            day = user_today
        elif filter_by == "Yesterday":
            day = user_today - timedelta(days=1)
        else:
            day = None
        if day:
            prefetch = Prefetch(
                "member_daily_reward",
                queryset=DailyPoints.objects.filter(date=day.date(), network=network),
            )
            queryset = queryset.prefetch_related(prefetch)

        sorted_members_current_rank = network.sort_member_by_points(
            filter_by=filter_by, year=request.GET.get("year", None), today=user_today
        )
        sorted_members_prev_rank = network.sort_member_by_points(
            filter_by=filter_by,
            year=request.GET.get("year", None),
            rank_type="previous", today=user_today
        )

        serializer = NetworkRewardSerializer(
            queryset,
            many=True,
            network=network,
            request_data=request.GET,
            user=self.user,
            sorted_members_current_rank=sorted_members_current_rank,
            sorted_members_prev_rank=sorted_members_prev_rank,
        )
        serializer_data = sorted(serializer.data, key=lambda k: k["current_rank"])
        data = {
            "count": len(serializer_data),
            "next": None,
            "previous": None,
            "offset": 0,
            "objects": serializer_data,
        }
        return Response(data)


class UserStartDayTasks(BaseView):
    """docstring for MemberRewardsView"""

    serializer_class = ToDoSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        member = Member.objects.get(user=self.user, network=network)

        last_end_time = UserActivityLog.objects.filter(
            network=network,
            end_time__isnull=False,
            user=self.user,
        ).order_by("-end_time")[0].end_time
        tasks_uids = []
        for user_log in UserActivityLog.objects.filter(
            network=network,
            end_time__isnull=True,
            start_time__date=member.member_localized_time.date(),
            user=self.user,
        ):
            if user_log.tasks_uids:
                tasks_uids.extend(user_log.tasks_uids)
        if not member.start_day:
            raise ErrorBadRequest("User has not started day")
        queryset = ToDo.all_objects.filter(
            network=network, open_date__lte=timezone.now()
        ).filter(Q(assignee=self.user) | Q(assignee__isnull=True))
        queryset = queryset.filter(
            Q(uid__in=tasks_uids) | Q(closed_date__gte=last_end_time)
        )
        queryset = queryset.order_by("folder", "status")
        # resp = []
        # for i in queryset:
        #     if i.content and i.content not in resp:
        #         resp.append(i.content)
        #     if not i.content:
        #         resp.append(i)
        # # resp = [i for i in resp if not i.content]
        return self.paginate(queryset)


class UserItemsCountForDatesListView(BaseView):
    def get_dates(self, request):
        """Get start date and end date from request."""
        today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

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

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        from_date, end_date = self.get_dates(request)

        tasks = (
            ToDo.objects.filter(Q(user=self.user) | Q(assignee=self.user))
            .filter(
                status__in=[
                    ToDo.Status.OPEN.value,
                    ToDo.Status.IN_PROGRESS.value,
                    ToDo.Status.PAUSED.value,
                ],
                network=network,
            )
            .exclude(~Q(assignee=self.user) & Q(assignee__isnull=False))
        )
        daily_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.DAILY.value,
                created__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("created"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        one_off_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                one_off__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("one_off"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        monthly_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                open_date__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        weekly_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                open_date__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        event_uids = RSVP.objects.filter(
            network=network,
            user=self.user,
            content_type=ContentType.objects.get_for_model(Post),
        ).values_list("content_uid", flat=True)

        queryset = Post.objects.filter(
            network=network, author=self.user
        ) | Post.objects.filter(uid__in=event_uids)

        posts = (
            queryset.filter(
                network=network,
                author=self.user,
                type__in=[Post.Types.MEETING.value, Post.Types.EVENT.value],
                starts__date__range=[from_date, end_date],
                state=Post.States.ACTIVE.value,
            )
            .annotate(date=TruncDay("starts"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        tmp_list = []
        for task in daily_tasks:
            task["type"] = ["task"]
            tmp_list.append(task)
        daily_tasks = tmp_list
        one_off_tmp = []
        for task in one_off_tasks:
            task["type"] = ["task"]
            one_off_tmp.append(task)

        extra_lists = []
        for dtask in daily_tasks:
            for otask in one_off_tasks:
                if otask["date"] == dtask["date"]:
                    dtask["created_count"] += otask["created_count"]
                else:
                    extra_lists.append(
                        {
                            "date": otask["date"],
                            "created_count": otask["created_count"],
                            "type": ["task"],
                        }
                    )

        if not daily_tasks:
            extra_lists = one_off_tmp

        daily_tasks.extend(extra_lists)
        dates = [i["date"].date() for i in daily_tasks]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task["date"].date()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                if start_of_week < from_date:
                    start_of_week = from_date
                if end_of_week > end_date:
                    end_of_week = end_date
                for i in range((end_of_week - start_of_week).days):
                    week_day = start_of_week + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append(
                            {"date": week_day, "created_count": 1, "type": ["task"]}
                        )
        if monthly_tasks:
            for task in monthly_tasks:
                today = task["date"].date()
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month < from_date:
                    start_of_month = from_date
                if end_of_month > end_date:
                    end_of_month = end_date
                for i in range((end_of_month - start_of_month).days):
                    week_day = start_of_month + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append(
                            {"date": week_day, "created_count": 1, "type": ["task"]}
                        )
        if posts:
            for post in posts:
                week_day = post["date"].date()
                if week_day not in dates:
                    daily_tasks.append(
                        {"date": week_day, "created_count": 1, "type": ["post"]}
                    )
                else:
                    for i in daily_tasks:
                        if i["date"] == week_day:
                            i["type"].append("post")

        return JsonResponse({"data": daily_tasks}, status=200)


class TeamMemberListView(BaseView):
    """Get all members managed by the logged-in user"""

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()

        team_members = Member.objects.filter(network=network, manager=member)

        query = request.GET.get("query", None)
        if query:
            team_members = team_members.filter(
                Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
            )

        team_members = MemberBaseSerializer(team_members, many=True).data

        return JsonResponse({"teamMembers": team_members}, status=200)


class UserCalenderCountsListView(BaseView):
    def get_dates(self, request):
        """Get start date and end date from request."""
        today = date.today()
        if self.user.is_authenticated and hasattr(self.user, "profile") and self.user.profile.timezone:
            try:
                user_tz = pytz.timezone(self.user.profile.timezone)
                today = timezone.now().astimezone(user_tz).date()
            except pytz.UnknownTimeZoneError:
                pass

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

    def get(self, request, network_uid, username):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        member = Member.objects.filter(network=network, user=user).first()
        if not member:
            raise ErrorPermissions()
        from_date, end_date = self.get_dates(request)

        tasks = (
            ToDo.objects.filter(Q(user=user) | Q(assignee=user))
            .filter(
                status__in=[
                    ToDo.Status.OPEN.value,
                    ToDo.Status.IN_PROGRESS.value,
                    ToDo.Status.PAUSED.value,
                ],
                network=network,
            )
            .exclude(~Q(assignee=user) & Q(assignee__isnull=False))
        )
        daily_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.DAILY.value,
                created__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("created"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        one_off_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                one_off__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("one_off"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        monthly_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                open_date__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        weekly_tasks = (
            tasks.filter(
                repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                open_date__date__range=[from_date, end_date],
            )
            .annotate(date=TruncDay("open_date"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        event_uids = RSVP.objects.filter(
            network=network,
            user=user,
            content_type=ContentType.objects.get_for_model(Post),
        ).values_list("content_uid", flat=True)

        queryset = Post.objects.filter(
            network=network, author=user
        ) | Post.objects.filter(uid__in=event_uids)

        posts = (
            queryset.filter(
                network=network,
                author=user,
                type__in=[Post.Types.MEETING.value, Post.Types.EVENT.value],
                starts__date__range=[from_date, end_date],
                state=Post.States.ACTIVE.value,
            )
            .annotate(date=TruncDay("starts"))
            .values("date")
            .annotate(created_count=Count("uid"))
            .order_by("-date")
        )
        tmp_list = []
        for task in daily_tasks:
            task["type"] = ["task"]
            tmp_list.append(task)
        daily_tasks = tmp_list
        one_off_tmp = []
        for task in one_off_tasks:
            task["type"] = ["task"]
            one_off_tmp.append(task)

        extra_lists = []
        for dtask in daily_tasks:
            for otask in one_off_tasks:
                if otask["date"] == dtask["date"]:
                    dtask["created_count"] += otask["created_count"]
                else:
                    extra_lists.append(
                        {
                            "date": otask["date"],
                            "created_count": otask["created_count"],
                            "type": ["task"],
                        }
                    )

        if not daily_tasks:
            extra_lists = one_off_tmp

        daily_tasks.extend(extra_lists)
        dates = [i["date"].date() for i in daily_tasks]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task["date"].date()
                weekday = today.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = today - start_delta
                end_of_week = start_of_week + timedelta(days=5)
                if start_of_week < from_date:
                    start_of_week = from_date
                if end_of_week > end_date:
                    end_of_week = end_date
                for i in range((end_of_week - start_of_week).days):
                    week_day = start_of_week + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append(
                            {"date": week_day, "created_count": 1, "type": ["task"]}
                        )
        if monthly_tasks:
            for task in monthly_tasks:
                today = task["date"].date()
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month < from_date:
                    start_of_month = from_date
                if end_of_month > end_date:
                    end_of_month = end_date
                for i in range((end_of_month - start_of_month).days):
                    week_day = start_of_month + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append(
                            {"date": week_day, "created_count": 1, "type": ["task"]}
                        )
        if posts:
            for post in posts:
                week_day = post["date"].date()
                if week_day not in dates:
                    daily_tasks.append(
                        {"date": week_day, "created_count": 1, "type": ["post"]}
                    )
                else:
                    for i in daily_tasks:
                        if i["date"] == week_day:
                            i["type"].append("post")

        return JsonResponse({"data": daily_tasks}, status=200)


class AwardRewardToTeamMemberView(BaseView):
    """Endpoint for manager to award extra points."""

    fields = [
        {
            "name": "member_uid",
            "required": True,
            "description": "Member uid",
            "schema": coreschema.String(),
        },
        {
            "name": "description",
            "required": True,
            "description": "Description",
            "schema": coreschema.String(),
        },
        {
            "name": "points",
            "required": True,
            "description": "Reward Points",
            "schema": coreschema.Integer(),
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

    def post(self, request, network_uid):
        """Override default post method."""
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        member_id = request.POST.get("member_uid")
        description = request.POST.get("description", "")
        try:
            member = Member.objects.filter(
                uid=member_id, network_id=self.network.id
            ).first()
        except ValueError:
            member = None
        except ValidationError:
            member = None

        points = request.POST.get("points", 0)
        try:
            if isinstance(points, str):
                points = int(float(points))
        except:
            points = 0
        if points <= 0:
            raise ErrorBadRequest(
                _("Points is required and must be a number greater than Zero")
            )
        if member:
            if member.manager_id != self.member.uid:
                raise ErrorPermissions()

            from payments.models import Reward, RewardTrigger

            reward_trigger = RewardTrigger.objects.filter(
                slug=BONUS_REWARD_SLUG
            ).first()
            if reward_trigger and points:
                reward = Reward.assign_to_user(
                    user=member.user,
                    reward_trigger=reward_trigger,
                    network=self.network,
                    member=member,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    condition_table=self.member,
                    extra_points=points,
                    description=description,
                    awarded_by=self.user,
                )
                if reward:
                    in_app_notification_type = InAppNotificationType.objects.filter(
                        slug=BONUS_REWARD_SLUG
                    ).first()
                    InAppNotifications.objects.create(
                        inappnotification_type=in_app_notification_type,
                        content=reward,
                        user=self.user,
                    )
                return JsonResponse(
                    status=200,
                    data={"success": True, "message": "Bonus reward granted to user"},
                )
            else:
                return JsonResponse(
                    status=400,
                    data={"success": False, "message": "Bonus reward is not supported"},
                )

        raise ErrorBadRequest(_("memberUid is not found"))


class NetworkPointsTableView(BaseView):
    """docstring for MemberRewardsView"""

    fields = [
        {
            "name": "member_uid",
            "required": True,
            "description": "Member uid",
            "schema": coreschema.String(),
        },
        {
            "name": "description",
            "required": True,
            "description": "Description",
            "schema": coreschema.String(),
        },
        {
            "name": "points",
            "required": True,
            "description": "Reward Points",
            "schema": coreschema.Integer(),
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

    serializer_class = NetworkMemberRewardSerializer

    def get(self, request, network_uid):
        network = self.network
        member = self.member

        if (
            network.points_table_privacy
            == Network.PointsTablePrivacyChoices.Department.value
        ):
            queryset = member.get_department_members()
        elif (
            network.points_table_privacy == Network.PointsTablePrivacyChoices.Team.value
        ):
            queryset = member.get_team_members()
        else:
            queryset = (
                Member.objects.filter(network=network, state=Member.States.Active.value)
                .exclude(member_role__role__slug="external")
                .select_related("user", "user__profile")
            )
        query = request.GET.get("query", None)

        filter_by = request.GET.get("filter_by", "Daily")
        year = request.GET.get("year", None)

        prefetch = day = week_date = month_date = None
        if filter_by == "Daily":
            day = datetime.today()
        elif filter_by == "Yesterday":
            day = datetime.today() - timedelta(days=1)
        elif filter_by == "Weekly":
            week_date = WeeklyPoints.get_week_starting_day()
        elif filter_by == "Monthly":
            month_date = MonthlyPoints.get_month_starting_day()
        elif filter_by == "Yearly":
            if year is None:
                year = datetime.now().year

        filtered_qs = queryset

        if day:
            prefetch = Prefetch(
                "member_daily_reward",
                queryset=DailyPoints.objects.filter(date=day.date(), network=network),
            )
        if week_date:
            prefetch = Prefetch(
                "member_weekly_reward",
                queryset=WeeklyPoints.objects.filter(date=week_date, network=network),
            )
        if month_date:
            prefetch = Prefetch(
                "member_monthly_reward",
                queryset=MonthlyPoints.objects.filter(date=month_date, network=network),
            )
        if year:
            prefetch = Prefetch(
                "member_monthly_reward",
                queryset=MonthlyPoints.objects.filter(
                    date__year=year, network=network
                ).order_by("date"),
            )

        if prefetch:
            filtered_qs = filtered_qs.prefetch_related(prefetch)

        if query:
            filtered_qs = filtered_qs.filter(
                Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
            )

        members_id = list(queryset.values_list("uid", flat=True))
        sorted_members_current_rank = network.sort_member_by_points(
            filter_by=filter_by, year=year, members=members_id
        )
        sorted_members_prev_rank = network.sort_member_by_points(
            filter_by=filter_by, year=year, members=members_id, rank_type="previous"
        )

        serializer = NetworkMemberRewardSerializer(
            filtered_qs,
            many=True,
            network=network,
            request_data=request.GET,
            user=self.user,
            queryset=queryset,
            members_id=members_id,
            sorted_members_current_rank=sorted_members_current_rank,
            sorted_members_prev_rank=sorted_members_prev_rank,
        )
        serializer_data = sorted(serializer.data, key=lambda k: k["current_rank"])
        data = {
            "count": len(serializer_data),
            "next": None,
            "previous": None,
            "offset": 0,
            "objects": serializer_data,
        }
        return Response(data)

    def post(self, request, network_uid):
        """Override default post method."""
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        manager = self.member
        if not manager:
            raise ErrorPermissions()
        member_id = request.POST.get("member_uid")
        description = request.POST.get("description", "")
        try:
            member = (
                Member.objects.filter(uid=member_id, network_id=self.network.uid)
                .select_related("user")
                .first()
            )
        except ValueError:
            member = None
        except ValidationError:
            member = None

        points = request.POST.get("points", 0)
        try:
            if isinstance(points, str):
                points = int(float(points))
        except:
            points = 0
        if points <= 0:
            raise ErrorBadRequest(
                _("Points is required and must be a number greater than Zero")
            )
        if member:
            if member.manager_id != manager.uid:
                raise ErrorPermissions()

            from payments.models import Reward, RewardTrigger

            reward_trigger = RewardTrigger.objects.filter(
                slug=BONUS_REWARD_SLUG
            ).first()
            if reward_trigger and points:
                reward = Reward.assign_to_user(
                    user=member.user,
                    reward_trigger=reward_trigger,
                    network=self.network,
                    member=member,
                    context=RewardTrigger.Contexts.NETWORK.value,
                    condition_table=manager,
                    extra_points=points,
                    description=description,
                    awarded_by=self.user,
                )
                if reward:
                    in_app_notification_type = InAppNotificationType.objects.filter(
                        slug=BONUS_REWARD_SLUG
                    ).first()
                    InAppNotifications.objects.create(
                        inappnotification_type=in_app_notification_type,
                        content=reward,
                        user=self.user,
                    )
                return JsonResponse(
                    status=200,
                    data={"success": True, "message": "Bonus reward granted to user"},
                )
            else:
                return JsonResponse(
                    status=400,
                    data={"success": False, "message": "Bonus reward is not supported"},
                )

        raise ErrorBadRequest(_("memberUid is not found"))

class UserDailyMessageListView(BaseView,APIViewMixin):
    def post(self, request, network_uid, username):
        """:\nThis endpoints returns daily messages based on user activities. \
            Parameters: time=8|14|17|19 \
            If time parameter is send, along with the url
            Following are response format :\n
            If time == 8:\n
                if user had not done start day already and has open tasks:\n
                    {\n
                    "type": "custom-message", "message": "Good Morning %(user)s! Forgot to start your day?",\n
                        "message2": "",
                        "slug": "forgot-start-day"
                    }
                If not done start day and has no tasks:
                    {
                        "type": "custom-message", "message": "Good Morning %(user)s! Add some tasks?",
                        "message2": "",
                        "slug": "create-todo-tasks"
                    }
                If user had already done start day:
                    {
                        "type": "custom-message",
                        "message": "Good Morning %(user)s! Great start :-)",
                        "message2": "%(user)s, you have %(count)s tasks today",
                        "slug": "start-day-done",
                    }

            If time == 14:\n
                If user had done start day and no tasks has closed yet.
                    {
                        "type": "custom-message", "message": "Good Afternoon %(user)s! Forgot to complete tasks?",
                        "message2": "",
                        "slug": "pending-tasks-complete"
                    }
                Else user had already closed tasks:
                    {
                        "type": "custom-message",
                        "message": "Good Afternoon %(user)s! Going great so far!",
                        "message2": "%(user)s, you have %(count)s tasks today",
                        "slug": "tasks-completed"
                    }

            If time == 17:\n
                If user had not already done end day and has closed tasks:
                    {
                        "type": "custom-message",
                        "message": "Good Evening %(user)s! Forgot to End Day?",
                        "message2": "",
                        "slug": "forgot-end-day",
                    }
                If user had not end day and had open tasks:
                    {
                        "type": "custom-message",
                        "message": "Good Evening %(user)s! Forgot to complete tasks?",
                        "message2": "",
                        "slug": "pending-tasks-complete",
                    }
                If user had already done end day and no open tasks:
                    {
                        "type": "custom-message",
                        "message": "Good Evening %(user)s! Great Job!",
                        "message2": "",
                        "slug": "congrats-end-day"
                    }
                If user had already done end day and ther is open tasks:
                    {
                        "type": "custom-message",
                        "message": "Good Evening %(user)s! Forgot to complete tasks?",
                        "message2": "",
                        "slug": "pending-tasks-complete"
                    }
            If no time parameter is sent and user has any of these events:\n
                If any upcoming events:
                    {
                        "type": "custom-message",
                        "message": "%(user)s, you have %(task)s task(s) coming in 10 mins!",
                        "task_uid": upcoming_task_uid (if only one task),
                        "slug": "single-upcoming-tasks" or "multiple-upcoming-tasks",
                    }
                If user had closed task in last 10 minutes:
                    {
                        "type": "custom-message",
                        "message": "Well done with 2 hours continuous work. It is time to take a 5 min break and stretch those legs!",
                        "slug": "take-a-break",
                        "video_url": [
                            "https://www.youtube.com/watch?v=inpok4MKVLM",
                            "https://www.youtube.com/watch?v=tzIJfCMBBRs",
                            "https://www.youtube.com/watch?v=NMBuSMxrSaY",
                            "https://www.youtube.com/watch?v=xRH1To_xyr8",
                            "https://www.youtube.com/watch?v=drpNPMPqdtI",
                            "https://youtu.be/o7Ob4TDI2WE",
                            "https://www.youtube.com/watch?v=MTU4iCDntjs",
                            "https://youtu.be/6fnLKyRJsrs",
                            "https://www.youtube.com/watch?v=hLXQXbXsZdI",
                            "https://www.youtube.com/watch?v=nFIfv-jIgbI"
                        ],
                    }
                If user had not set up focus time already:
                    {
                        "type": "custom-message",
                        "message": "You can set your daily focus time up to 2 hours per day. Your notifications will be silenced during that time frame!",
                        "slug": focus-time,
                    }
                If user had done end day in 10 minutes:
                    {
                        "type": "custom-message",
                        "message": "Meditation time after a good day at work! Click below!",
                        "slug": "meditation",
                        "video_url": [
                            "https://www.youtube.com/watch?v=inpok4MKVLM",
                            "https://www.youtube.com/watch?v=syx3a1_LeFo",
                            "https://www.youtube.com/watch?v=sG7DBA-mgFY",
                            "https://www.youtube.com/watch?v=UV3TQViKSck",
                            "https://www.youtube.com/watch?v=p7Rfz3M0hIo",
                            "https://www.youtube.com/watch?v=QtE00VP4W3Y",
                        ]
                    }
                If user is already been working for more than 9 hours:
                    {
                        "type": "custom-message",
                        "message": "You are working hard today, don't get burned out! Time for 15 mins break!",
                        "slug": "burn-out",
                    }
                If user has no one to one meeting with manager in next 2 weeks:
                    {
                        "type": "custom-message",
                        "message": "Seems like you have no 1:1 meeting with %(manager)s next 2 weeks. Would you like to set one up? ",
                        "slug": "schedule-meeting",
                    }
                If user has not set a no meeting day in this week:
                    {
                        "type": "custom-message",
                        "message": "Would you like to setup a 'No Meeting' day this week? Your team's calendar will be blocked for an entire day once per week. ",
                        "slug": "no-meeting",
                    }
                If team mates is already working more than 10 hours:
                    {
                        "type": "custom-message",
                        "message": "Your team is working hard today. %(user)s worked already more than 10 hours. Would you like to praise them? ",
                        "slug": "praise",
                        }
            """

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        network = get_object_or_404(Network.objects.only("uid"), pk=network_uid)
        profile = get_object_or_404(
            Profile.objects.select_related("user"), uid=username
        )
        user = profile.user
        if profile.timezone:
            tz_info = Timezone.objects.filter(name=profile.timezone).first()
            now = datetime.now(tz_info.as_pytz_timezone)
        else:
            now = timezone.now()
        user_time = now.hour

        member = Member.objects.filter(network=network, user=user).first()
        if not member:
            raise ErrorPermissions()

        today = now.date()
        three_months = datetime.now() - timedelta(days=90)
        todays_open_tasks = (
            ToDo.objects.filter(
                Q(
                    network=network,
                    created__gte=three_months,
                    status__in=[
                        ToDo.Status.OPEN.value,
                        ToDo.Status.IN_PROGRESS.value,
                        ToDo.Status.PAUSED.value,
                    ],
                ),
                Q(user=user) | Q(assignee=user),
            )
            .filter(Q(from_time__date__lte=today, to_time__date__gte=today))
            .count()
        )

        body = {}
        if user_time == 6:
            start_day = member.start_day
            if todays_open_tasks and not start_day:
                message = _("Good Morning %(user)s! Forgot to start your day?") % {
                    "user": profile.get_full_name
                }
                slug = "forgot-start-day"
                message1= self.ai_magical_message(message,slug,member)

                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": "",
                    "slug": slug,
                }
            elif not start_day and not todays_open_tasks:
                # - No start day... no tasks
                print("- No start day... no tasks")
                message = _("Good Morning %(user)s! Add some tasks?") % {
                    "user": profile.get_full_name
                }
                slug = "create-todo-tasks"
                message1= self.ai_magical_message(message,slug,member)                
                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": "",
                    "slug": slug,
                }
            elif start_day and todays_open_tasks:
                # - tasks, start day taken...
                print("- tasks, start day taken...")
                message = _("Good Morning %(user)s! Great start :-)") % {
                    "user": profile.get_full_name
                }
                slug = "start-day-done"
                if todays_open_tasks:
                    message2 = _("%(user)s, you have %(count)s tasks today") % {
                        "user": profile.get_full_name,
                        "count": todays_open_tasks,
                    }
                else:
                    message2 = ""
                message1= self.ai_magical_message(message,slug,member,message2)
                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": message2,
                    "slug": "start-day-done",
                }
            return JsonResponse({"data": body}, status=200)
        elif user_time == 14:
            if member.start_day and not member.end_day:
                if not ToDo.objects.filter(
                    user=user, network=network, closed_date__date=today
                ).exists():
                    # - No completed tasks...
                    print("Good Afternoon Semih! Forgot to complete tasks?")
                    message = _(
                        "Good Afternoon %(user)s! Forgot to complete tasks?"
                    ) % {"user": profile.get_full_name}
                    slug = "pending-tasks-complete"
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": "",
                        "slug": "pending-tasks-complete",
                    }
                else:
                    print("Good Afternoon Semih! Going great so far!")
                    message = _("Good Afternoon %(user)s! Going great so far!") % {
                        "user": profile.get_full_name
                    }
                    slug = "tasks-completed"
                    
                    if todays_open_tasks:
                        message2 = _("%(user)s, you have %(count)s tasks today") % {
                            "user": profile.get_full_name,
                            "count": todays_open_tasks,
                        }
                    else:
                        message2 = ""
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": message2,
                        "slug": "tasks-completed",
                    }
                return JsonResponse({"data": body}, status=200)
        elif user_time == 18:
            if not member.end_day:
                if ToDo.objects.filter(
                    user=user, network=network, closed_date__date=today
                ).exists():
                    print("Good Evening Semih! Forgot to End Day?")
                    message = _("Good Evening %(user)s! Forgot to End Day?") % {
                        "user": profile.get_full_name
                    }
                    slug = "forgot-end-day"
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": "",
                        "slug": "forgot-end-day",
                    }
                elif todays_open_tasks:
                    print("Good Evening Semih! Forgot to complete tasks?")
                    message = _("Good Evening %(user)s! Forgot to complete tasks?") % {
                        "user": profile.get_full_name
                    }
                    slug = "pending-tasks-complete"
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": "",
                        "slug": "pending-tasks-complete",
                    }
            else:
                if not todays_open_tasks:
                    print("Good Evening Semih! Great Job!")
                    message = _("Good Evening %(user)s! Great Job!") % {
                        "user": profile.get_full_name
                    }
                    slug = "congrats-end-day"
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": "",
                        "slug": "congrats-end-day",
                    }
                elif todays_open_tasks:
                    print("Good Evening Semih! Forgot to complete tasks?")
                    message = _("Good Evening %(user)s! Forgot to complete tasks?") % {
                        "user": profile.get_full_name
                    }
                    slug = "pending-tasks-complete"
                    message1= self.ai_magical_message(message,slug,member)
                    body = {
                        "type": "custom-message",
                        "message": message1,
                        "message2": "",
                        "slug": "pending-tasks-complete",
                    }
            if body:
                return JsonResponse({"data": body}, status=200)
        #  Upcoming tasks
        time_start = now
        time_end = time_start + timedelta(minutes=10)
        queryset = ToDo.objects.filter(
            Q(network=network, status=ToDo.Status.OPEN.value),
            Q(user=user) | Q(assignee=user),
        ).filter(
            Q(estimated_time__range=[time_start, time_end])
            | Q(start_time__range=[time_start, time_end])
        )
        if queryset.exists():
            message = _("%(user)s, you have %(task)s task(s) coming in 10 mins!") % {
                "user": profile.get_full_name,
                "task": queryset.count(),
            }

            if queryset.count() == 1:
                slug = "single-upcoming-tasks"
                task_uid = queryset.first().uid
            else:
                slug = "multiple-upcoming-tasks"
                task_uid = None
            
            message1= self.ai_magical_message(message,slug,member)
            body = {
                "type": "custom-message",
                "message": message1,
                "task_uid": task_uid,
                "message2": "",
                "slug": slug,
            }
            return JsonResponse({"data": body}, status=200)
        # Upcoming tasks ends

        if not member.end_day:
            if (
                user_time == 10
                and member.manager_id
                and not Post.objects.filter(
                    author=user,
                    network=network,
                    type=Post.Types.EVENT.value,
                    category__slug="events",
                    starts__date__range=[today, today + timedelta(days=15)],
                    custom_privacy__icontains=member.manager.user_id,
                ).exists()
            ):
                message = _(
                    "Seems like you have no 1:1 meeting with %(manager)s next 2 weeks. Would you like to set one up?"
                ) % {"manager": member.manager.user.profile.get_full_name}
                message2 = _("You have %(task)s remaining tasks for today.") % {
                    "task": ToDo.objects.filter(
                        status__in=[
                            ToDo.Status.OPEN.value,
                            ToDo.Status.IN_PROGRESS.value,
                            ToDo.Status.PAUSED.value,
                        ],
                        user=user,
                        network=network,
                        to_time__date=today,
                    ).count()
                }
                slug = "schedule-meeting"
                message1= self.ai_magical_message(message,slug,member,message2)
                body = {
                    "type": "custom-message",
                    "message": message1,
                    "userId": user.id,
                    "task_uid": None,
                    "message2": message2,
                    "slug": slug,
                    "networkId": str(network_uid),
                }
                return JsonResponse({"data": body}, status=200)

            if ToDo.objects.filter(
                status=ToDo.Status.CLOSED.value,
                in_progress_date__lte=now - timedelta(hours=2),
                closed_date__range=[now - timedelta(minutes=10), now],
                network=network,
                assignee=user,
            ).exists():
                message = _(
                    "Well done with 2 hours continuous work. It is time to take a 5 min break and stretch those legs!"
                )
                message2 = _(
                    "Good job! You have %(tasks)s remaining tasks for today."
                ) % {
                    "tasks": ToDo.objects.filter(
                        user=user,
                        status__in=[
                            ToDo.Status.OPEN.value,
                            ToDo.Status.IN_PROGRESS.value,
                            ToDo.Status.PAUSED.value,
                        ],
                        network=network,
                        to_time__date=date.today(),
                    ).count()
                }
                slug = "take-a-break"
                message1= self.ai_magical_message(message,slug,member,message2)

                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": message2,
                    "slug": slug,
                    "video_url": [
                        "https://www.youtube.com/watch?v=inpok4MKVLM",
                        "https://www.youtube.com/watch?v=tzIJfCMBBRs",
                        "https://www.youtube.com/watch?v=NMBuSMxrSaY",
                        "https://www.youtube.com/watch?v=xRH1To_xyr8",
                        "https://www.youtube.com/watch?v=drpNPMPqdtI",
                        "https://youtu.be/o7Ob4TDI2WE",
                        "https://www.youtube.com/watch?v=MTU4iCDntjs",
                        "https://youtu.be/6fnLKyRJsrs",
                        "https://www.youtube.com/watch?v=hLXQXbXsZdI",
                        "https://www.youtube.com/watch?v=nFIfv-jIgbI",
                    ],
                }

                return JsonResponse({"data": body}, status=200)

            if UserActivityLog.objects.filter(
                user=user,
                network=network,
                end_time__isnull=True,
                start_time__date=now.date(),
                start_time__lte=now - timedelta(hours=6),
            ).exists():
                message = _(
                    "You are working hard today, don't get burned out! Time for 15 mins break!"
                )
                message2 = _(
                    "You are almost done with your day! You only have %(task)s remaining tasks."
                ) % {
                    "task": ToDo.objects.filter(
                        status__in=[
                            ToDo.Status.OPEN.value,
                            ToDo.Status.IN_PROGRESS.value,
                            ToDo.Status.PAUSED.value,
                        ],
                        user=user,
                        network=network,
                        to_time__date=today,
                    ).count()
                }
                slug = "burn-out"
                message1= self.ai_magical_message(message,slug,member,message2)

                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": message2,
                    "slug": slug,
                }
                return JsonResponse({"data": body}, status=200)

            if not Post.objects.filter(
                author=user,
                network=network,
                type=Post.Types.EVENT.value,
                category__slug="focus-time",
                created__date=now.date(),
            ).exists():
                message = _(
                    "You can set your daily focus time up to 2 hours per day. Your notifications will be silenced during that time frame!"
                ) 
                message2 = _(
                    "Good job! You have %(tasks)s remaining tasks for today."
                ) % {
                    "tasks": ToDo.objects.filter(
                        status__in=[
                            ToDo.Status.OPEN.value,
                            ToDo.Status.IN_PROGRESS.value,
                            ToDo.Status.PAUSED.value,
                        ],
                        user=user,
                        network=network,
                        to_time__date=today,
                    ).count()
                }
                slug = "focus-time"
                message1= self.ai_magical_message(message,slug,member,message2)

                body = {
                    "type": "custom-message",
                    "message": message1,
                    "message2": message2,
                    "userId": user.id,
                    "task_uid": None,
                    "slug": slug,
                    "networkId": str(network_uid),
                }
                return JsonResponse({"data": body}, status=200)

            if Member.objects.filter(manager=member).exists():
                created_date = today
                weekday = created_date.weekday()
                start_delta = timedelta(days=weekday)
                start_of_week = created_date - start_delta
                end_of_week = start_of_week + timedelta(days=5)

                if not Post.objects.filter(
                    author=user,
                    network=network,
                    type=Post.Types.EVENT.value,
                    category__slug="no-meeting",
                    created__date__range=[start_of_week, end_of_week],
                ).exists():
                    message = _(
                        "Would you like to setup a 'No Meeting' day this week? Your team's calendar will be blocked for an entire day once per week."
                    )

                    slug = "no-meeting"
                    message1= self.ai_magical_message(message,slug,member)

                    body = {"type": "custom-message", "message": message1, "slug": slug}
                    return JsonResponse({"data": body}, status=200)

        if UserActivityLog.objects.filter(
            user=user,
            network=network,
            end_time__range=[now - timedelta(minutes=10), now],
        ).exists():
            message = _("Meditation time after a good day at work! Click below!")
            message2 = _("Good night!  You have %(task)s tasks for tomorrow.") % {
                "task": ToDo.objects.filter(
                    status__in=[
                        ToDo.Status.OPEN.value,
                        ToDo.Status.IN_PROGRESS.value,
                        ToDo.Status.PAUSED.value,
                    ],
                    user=user,
                    network=network,
                    to_time__date=today + timedelta(days=1),
                ).count()
            }

            slug = "meditation"
            message1= self.ai_magical_message(message,slug,member,message2)

            body = {
                "type": "custom-message",
                "message": message1,
                "message2": message2,
                "userId": user.id,
                "task_uid": None,
                "slug": slug,
                "video_url": [
                    "https://www.youtube.com/watch?v=inpok4MKVLM",
                    "https://www.youtube.com/watch?v=syx3a1_LeFo",
                    "https://www.youtube.com/watch?v=sG7DBA-mgFY",
                    "https://www.youtube.com/watch?v=UV3TQViKSck",
                    "https://www.youtube.com/watch?v=p7Rfz3M0hIo",
                    "https://www.youtube.com/watch?v=QtE00VP4W3Y",
                ],
                "networkId": str(network_uid),
            }
            return JsonResponse({"data": body}, status=200)
        if user_time == 21:
            team_mates_ids = (
                Member.objects.filter(manager=member)
                .values_list("user_id", flat=True)
                .distinct()
            )
            users_list = ""
            user_ids = (
                UserActivityLog.objects.filter(
                    user_id__in=team_mates_ids,
                    network=network,
                    start_time__date=today,
                    start_time__lte=now - timedelta(hours=10),
                )
                .values_list("user_id", flat=True)
                .distinct()
            )
            for user in User.objects.filter(id__in=user_ids):
                users_list += user.profile.get_full_name + ", "

            users_list = users_list.strip(", ")
            if users_list:
                message = _(
                    "Your team is working hard today. %(user)s worked already more than 10 hours. Would you like to praise them? "
                ) % {"user": users_list}
                slug = "praise"
                message1= self.ai_magical_message(message,slug,member)
                body = {"type": "custom-message", "message": message1, "slug": slug}
                return JsonResponse({"data": body}, status=200)
        if not body:
            message = _("%(user)s, you have %(count)s tasks today") % {
                "user": profile.get_full_name,
                "count": todays_open_tasks,
            }
            slug = "forgot-start-day"
            message1= self.ai_magical_message(message,slug,member)
            body = {
                "type": "custom-message",
                "message": message1,
                "slug": "forgot-start-day",
            }
            return JsonResponse({"data": body}, status=200)
    
    def ai_magical_message(self, message, slug, member, message2=None):
        user_name = member.user.profile.get_full_name
        if member.daily_slug == slug:
            return member.daily_messages

        prompt = f"""You are a creative AI message writer. Your job is to create ONE unique, inspiring dashboard message.

                USER: {user_name}
                SITUATION: {slug}
                CONTEXT: {message if message else 'None'}
                ADDITIONAL INFO: {message2 if message2 else 'None'}

                YOUR TASK:
                Generate a fresh, personalized message that feels human, warm, and genuinely helpful for THIS specific moment.

                OUTPUT FORMAT (strict):
                Message Text | CTA Text

                CRITICAL RULES:
                1. Output ONLY the message in above format - nothing else
                2. NO explanations, NO questions, NO extra text
                3. Must use {user_name} naturally in the message
                4. Keep it 1-2 short lines (10-20 words max)
                5. Every message must be COMPLETELY UNIQUE and situation-appropriate
                6. Use 1-2 relevant emojis maximum
                7. Make it feel personal, not generic

                TONE GUIDELINES by situation:
                - "focus-time" → Energizing, helps enter deep work mindset
                - "forgot-start-day" → Gentle motivation, fresh start energy
                - "end-day" → Warm appreciation, sense of completion
                - "congrats-end-day" → Celebratory, proud recognition
                - "burn-out" → Compassionate, permission to rest
                - "pending-tasks-complete" → Encouraging momentum
                - "schedule-meeting" → Proactive, collaborative energy
                - "team-praise" → Uplifting recognition of contribution

                BE CREATIVE:
                - Vary sentence structure each time
                - Use different metaphors, imagery, phrasing
                - Change energy levels (calm/energetic/reflective)
                - Alternate CTA placement (before or after message)
                - Make {user_name} feel seen and supported

                💬 Example Variations for only Example purpose only:
                - Forgot start day → The world's waiting, {user_name} — write your story today 🌅 | Begin your day strong
                - Focus time → Mute the noise, amplify the genius within 🎧 | Start focus time
                - End day → Today's chapter closes beautifully, {user_name}. You showed up. 🌙 | Reflect & rest
                - Team praise → A spark like yours lifts the whole team 🔥 | Send a shout-out
                - Burnout → Even stars pause to shine again 🌌 | Take a 5-min recharge
                - Planning → Dreams without plans fade fast — let's sketch tomorrow 💭 | Open planner

                Generate the message now:"""
        
        PEERBIE_AI_API_KEY = settings.PEEBIE_AI_API_KEY
        payload = {"Text": prompt, "DomainName": "peerbieinfo36-personal"}

        response = self.send_message(payload, PEERBIE_AI_API_KEY)
        daily_messages = response.json().get("ai_message")

        member.daily_messages = daily_messages
        member.daily_slug = slug
        member.save(update_fields=["daily_messages", "daily_slug"]) 
        
        return daily_messages
        
class ExternalAPIView(BaseView):
    permission_classes = (AllowAny,)

    def post(self, request, auth_key):
        network = Network.objects.filter(external_link_key=auth_key).first()
        if not network:
            return Response({"status": "failed", "message": "Invalid key"})
        network_name = self.data.get("network", None)
        if network.name != network_name:
            return Response(
                {"status": "failed", "message": "Key and Network doesn't match"}
            )
        # Expect data like this
        # {
        #     "name": "Network Name",
        #     "channel": "Channel Name",
        #     "users": [{"phone": "phone", "email": "email", "name": "name"},
        #              {"phone": "phone", "email": "email", "name": "name"}]
        # }
        channel_name = self.data.get("channel", None)
        channel_members = []
        member = Member.objects.filter(user=network.admin, network=network).first()
        if not member:
            member = Member(user=network.admin, network=network)
            member.save()
        channel = Channel.objects.filter(
            network=network,
            name=channel_name,
            access=Channel.AccessTypes.External.value,
        ).first()
        if not channel:
            channel = Channel(
                name=channel_name,
                network=network,
                moderator=network.admin,
                access=Channel.AccessTypes.External.value,
            )
            channel.save()
            channel_member = ChannelMember(channel=channel, member=member)
            channel_member.save()
            channel_members.append(channel_member)
        if isinstance(self.data.get("users"), str):
            users = ast.literal_eval(self.data.get("users"))
        else:
            users = self.data.get("users")
        for item in users:
            phone = item.get("phone")
            email = item.get("email")
            name = item.get("name")
            names = name.split(" ")
            last_name = ""
            if len(names) == 1:
                first_name = name
            else:
                first_name = names[0]
                last_name = " ".join(names[1:])

            user = User.objects.filter(Q(username=phone) | Q(email=email)).first()
            if not user:
                user = User.objects.create(
                    username=phone,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                )
                user.save()
                user.set_password("Hello123!")
                if not phone:
                    user.username = email
                user.save()
                if email:
                    form = PeerPasswordResetForm({"email": email})
                    if form.is_valid():
                        opts = {
                            "use_https": request.is_secure(),
                            "token_generator": default_token_generator,
                            "from_email": None,
                            "email_template_name": "registration/password_reset_email.html",
                            "subject_template_name": "registration/password_reset_subject.txt",
                            "request": request,
                            "html_email_template_name": None,
                            "extra_email_context": None,
                        }
                        form.save(**opts)

            member = Member.objects.filter(network=network, user=user).first()
            if not member:
                member = Member.objects.create(
                    user=user, network=network, state=Member.States.Active.value
                )
                member.save()
            role = Role.objects.get(slug="external")
            if not member.member_role:
                mr = MemberRole(role=role, content=member)
                mr.save()
                member.member_role = mr
            member.member_role.role = role
            member.save()

            if not ChannelMember.objects.filter(
                channel=channel, member=member
            ).exists():
                channel_member = ChannelMember(channel=channel, member=member)
                channel_member.save()
                channel_members.append(channel_member)
            else:
                channel_member = ChannelMember.objects.filter(
                    channel=channel, member=member
                ).first()
                channel_members.append(channel_member)
            network.delete_from_cache()
        return Response(
            {
                "status": "success",
                "result": [
                    ExternalChannelMemberSerializer(channel_members, many=True).data
                ],
            }
        )


class NetworkInvite(BaseView):
    def post(self, request, network_uid):
        from django.core.mail import EmailMessage

        network = get_object_or_404(Network, pk=network_uid)
        email = self.data.get("email")
        if not email:
            raise ErrorBadRequest("Email must be sent")
        emails = [i.strip() for i in email.split(",")]
        subject = _("%(user)s is inviting you to join their workspace.") % {
            "user": self.user.profile.get_full_name
        }

        from_email = settings.DEFAULT_FROM_EMAIL
        message = _(
            "Hey, I am inviting you to %(network_name)s to collaborate. Here is the invitation link %(invite_url)s"
        ) % {
            "network_name": network.name,
            "invite_url": f"https://my.peerbie.com?share_url={network.share_url}&nid={network.uid}",
        }

        # image_name_index = index + 1 if index <= 3 else index + 2  # to skip 5
        msg = EmailMessage(subject, message, to=emails, from_email=from_email)
        msg.content_subtype = "html"
        msg.send()

        return Response(
            {"success": "email sent successfully"}, status=status.HTTP_200_OK
        )

class AssignDigitalTwin(BaseView):

    def post(self, request, network_uid, member_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = get_object_or_404(Member, pk=member_uid)

        if not network.ai_enabled == 1:
            return Response(
                    {"success": False, "Message": _("Please buy PeerBie AI")}, status=status.HTTP_400_BAD_REQUEST
                )
        if not DigitalTwin.objects.filter(network=network, member__isnull=True).exists():
            return Response(
                    {"success": False, "Message": _("There are no digital twins left")}, status=status.HTTP_400_BAD_REQUEST
                )
        
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()

  
        twin = DigitalTwin.objects.filter(network=network, member__isnull=True).first()
        member.twin = twin
        member.save()
        member.delete_from_cache()

        count = DigitalTwin.objects.filter(network=network, member__isnull=True).count()
        return Response(
            {"success": True, "twin_id": str(twin.uid), "twin_left": count}, status=status.HTTP_200_OK
        )

class UnAssignDigitalTwin(BaseView):

    def post(self, request, network_uid, member_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = get_object_or_404(Member, pk=member_uid)

        if not network.ai_enabled == 1:
            return Response(
                    {"success": False, "Message": _("Please buy PeerBie AI")}, status=status.HTTP_400_BAD_REQUEST
                )
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()
  
        Member.objects.filter(uid=member.uid).update(twin=None)
        member = Member.objects.get(uid=member.uid)
        member.delete_from_cache()

        count = DigitalTwin.objects.filter(network=network, member__isnull=True).count()
        return Response(
            {"success": True, "twin_left": count}, status=status.HTTP_200_OK
        )


class NetworkConnectionsView(BaseView):
    def get(self, request, network_uid):
        network = get_object_or_404(Network, uid=network_uid)
        connections = IdentityProvider.objects.filter(network=network)

        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()

        data = []
        for connection in connections:
            scope = []
            if connection.token_info and 'scope' in connection.token_info:
                scope = connection.token_info['scope']
                # Ensure scope is a list, sometimes it might be a space-separated string depending on provider
                if isinstance(scope, str):
                    scope = scope.split(' ')
            
            data.append({
                'provider': connection.provider,
                'scope': scope,
                'id': connection.id
            })
            
        return Response(data, status=status.HTTP_200_OK)


class AssignLucy(BaseView):

    def post(self, request, network_uid, member_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = get_object_or_404(Member, pk=member_uid)

        if not network.is_lucy_enabled:
            return Response(
                    {"success": False, "Message": _("Please buy PeerBie AI")}, status=status.HTTP_400_BAD_REQUEST
                )
        if network.lucy_left == 0:
            return Response(
                    {"success": False, "Message": _("There are no Lucy licenses left")}, status=status.HTTP_400_BAD_REQUEST
                )
        
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()

  
        member.is_lucy_enabled = True
        member.save()
        member.delete_from_cache()

        count = network.lucy_left
        return Response(
            {"success": True, "lucy_left": count}, status=status.HTTP_200_OK
        )

class UnAssignLucy(BaseView):

    def post(self, request, network_uid, member_uid):

        network = get_object_or_404(Network, pk=network_uid)
        member = get_object_or_404(Member, pk=member_uid)

        if not network.is_lucy_enabled:
            return Response(
                    {"success": False, "Message": _("Please buy PeerBie AI")}, status=status.HTTP_400_BAD_REQUEST
                )
        # Check if user is either super admin or admin role
        if not (
            Member.objects.filter(network=network, type=Member.Types.Admin.value, user=self.user).exists()
            or network.admin == self.user
        ):
            raise ErrorPermissions()
  
        Member.objects.filter(uid=member.uid).update(is_lucy_enabled=False)
        member = Member.objects.get(uid=member.uid)
        member.delete_from_cache()

        count = network.lucy_left
        return Response(
            {"success": True, "lucy_left": count}, status=status.HTTP_200_OK
        )
