import ast
# import copy
import json
import re
from functools import reduce

import whois
import requests
import urllib
import dateutil.parser as dparser

from urllib.parse import urlparse

# from django.db.models.functions import Cast
from rest_framework import generics
# import dateutil.parser as dparser
from random import randint
# from collections import OrderedDict
from datetime import datetime, timedelta, date
from django.db.models.functions.datetime import TruncDay
from dateutil.relativedelta import relativedelta

from django.core.cache import cache
from django.utils import translation
from django.utils.translation import ugettext as _
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.models import User
# from django.contrib.sites.models import Site
from django.contrib.contenttypes.models import ContentType
# from django.core.urlresolvers import reverse
from django.contrib.auth.decorators import user_passes_test
from django.contrib.gis.geos import Point
from django.shortcuts import get_object_or_404
from django.db.models import Q, Count  # , FloatField, Sum
from django.conf import settings
# from django.db import models
from validate_email import validate_email

from payments.serializers import NetworkRewardSerializer
from utils.helpers import get_privacy_filtered_results, validate_assign_reward

from django.http import HttpResponse, JsonResponse  # , HttpResponseRedirect, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.views.generic import TemplateView
from django.views.generic import View as GenericView
# from django.views.generic.edit import FormView

from rest_framework.response import Response
from rest_framework import status

from users.models import get_user_full_name
from notifications.models import InAppNotifications, InAppNotificationType, UserNetworkNotificationSetting

# from users.forms import ExternalUserSignupForm
from posts.models import Post, PostAttachment
from ..models import Network, Member, ChannelMember, Channel, UserActivityLog, filterable_roles
from network_settings.models import Role, MemberRole, SubscriptionTemplate, NetworkRole
from ..forms import NetworkForm, NetworkMemberForm, NetworkCreateForm, LocationForm
from ..tasks import membership_verification_email, membership_verification_sms, update_membership

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView

from uuid import UUID, uuid4
from ..decorators import network_edit_required

from geo.models import City, Country, Address, GeoDataSource
from payments.models import Reward, RewardTrigger, Transaction  # , DailyPoints
from generic.models import Request, Invite, RequestType, Like, Comment, Flag, RSVP
# from events.models import Event
# from offers.models import Offer
from relationships.models import RelationshipStatus, Relationship

from uploads.views.uploads import GalleryListView
from uploads.models import Upload
from folders.models import Folder, ToDoList
from issues.models import Product, Project, ToDo, Issue

from networks.serializers import NetworkSerializer, MemberSerializer, MemberListSerializer, MemberBaseSerializer
from network_settings.serializers import DepartmentSerializer, SubscriptionTemplateSerializer
from posts.serializers import CategorySerializer
from issues.serializers import ProductSerializer, ProjectSerializer
from notifications.serializers import UserNetworkNotificationSettingSerializer
from generic.serializers import RequestSerializer
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import get_tokens_for_user, update_role_details
from issues.serializers import ToDoSerializer

CONFIGURATIONS = settings.CONFIGURATIONS
api_key = getattr(settings, 'GOOGLE_API_KEY')

BACKEND = 'registration.backends.simple.SimpleBackend'

# OS_REGEXES = (
#     (Click.PlatformTypes.ANDROID, re.compile(r'Android')),
#     (Click.PlatformTypes.IOS, re.compile(r'iOS|iPhone|iPad|iPhone'))
# )

ALL_TIME = 0
TODAY = 1
YESTERDAY = 2
LASTWEEK = 3
THISWEEK = 4
LASTMONTH = 5
THISMONTH = 6
TIMEFRAMECHOICES = [
    ('All Time', ALL_TIME),
    ('Today', TODAY), ('Yesterday', YESTERDAY),
    ('Last WeeK', LASTWEEK), ('Last Month', LASTMONTH),
    ('This WeeK', LASTMONTH), ('This Month', THISMONTH),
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
    serializer_class = NetworkSerializer

    def paginate(self, queryset):
        """Paginator for all views."""

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, user=self.user)
            return self.get_paginated_response(serializer.data)
        else:
            serializer = self.serializer_class(
                queryset, many=True, user=self.user)
        return Response(serializer.data)

    def get(self, request):
        """Returns a list of networks associated with a account"""

        params = request.GET
        self.user = request.user
        self.point = None

        queryset = Network.objects.filter(state=Network.States.Active.value, verified=True)
        # queryset = queryset.filter(Q(expires__gte=datetime.utcnow()) | Q(expires__isnull=True))
        filter_type = params.get('filter', None)
        network_type = params.get('network_type')
        country = params.get('country')
        if network_type and network_type in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[network_type]['value']
            queryset = queryset.filter(network_type=network_type)
        if country and Country.objects.filter(uid=country).exists():
            queryset = queryset.filter(country_id=country)

        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        if filter_type is not None:
            queryset = queryset.filter(network_type=filter_type)

        queryset = queryset.select_related()
        if network_type:
            queryset = queryset.order_by('name')
        else:
            queryset = queryset.order_by('coverage')
        return self.paginate(queryset)

    def post(self, request):

        # user_agent = request.META.get('HTTP_USER_AGENT', '')
        data = request.POST.copy()
        self.data = data
        network_type = data.get('type', '')
        if not network_type:
            raise ErrorBadRequest('type needs to be specified')
        user_credentials = {}

        if data.get('phone_number'):
            phone_number = data.get('phone_number')
            if phone_number:
                country_code = phone_number.split('-')[0]
                country = Country.objects.filter(country_code=country_code).first()
                phone_number = phone_number.replace('-', '')
                if User.objects.filter(username=phone_number).exists():
                    user = User.objects.get(username=phone_number)
                    self.user = user
                    data['admin'] = user.id
                else:
                    user = User.objects.create(username=phone_number)
                    user.set_password(data.get('password'))
                    user.save()
                    self.user = user
                    data['admin'] = user.id
                    profile = user.profile
                    if country:
                        profile.country = country
                        profile.phone_number = phone_number
                        city = City.objects.filter(country=country, timezone__isnull=False).first()
                        if city:
                            profile.timezone = city.timezone.name
                        profile.save()
                if data.get('first_name'):
                    user.first_name = data.get('first_name')
                if data.get('last_name'):
                    user.last_name = data.get('last_name')
                user.save()
                user_credentials = get_tokens_for_user(user)
        else:
            if not request.user.is_authenticated:
                raise ErrorPermissions()
            self.user = request.user
            data['admin'] = request.user.id
        state = data.get('state', None)
        if state and state == 'invite_only':
            data.pop('state')
        type_resp = CONFIGURATIONS.get(network_type, None)
        # search_sub_type = False

        sub_type_resp = {}
        if type_resp is None:
            channel_type = network_type.upper()
            # search_sub_type = True
            for item in CONFIGURATIONS:
                for k, j in CONFIGURATIONS[item].items():
                    if k == 'sub_type':
                        for sub_type in j:
                            if sub_type == channel_type:
                                network_type = item
                                sub_type_resp = j[sub_type]
                                type_resp = CONFIGURATIONS[item]

        data['networkType'] = type_resp['value']
        if sub_type_resp:
            data['subType'] = sub_type_resp['value']
        data['verify'] = True if data.get('verify') and data['verify'] in ['True', 'true', 1, '1'] else False
        form = NetworkCreateForm(data)

        if form.is_valid():
            network = form.save()
            network.country = self.user.profile.country
            network.network_type = int(network.network_type)
            network.state = Network.States.Active.value
            if state and state == 'invite_only':
                network.api_request_state = Network.ApiRequestStates.Invite_Only.value
            if not network.name_en and network.name_tr:
                network.name = network.name_tr
            network.save()
            network.share_url = generate_branch_io_share_url(network)
            network.save()
            form.save_m2m_relations(network)
            network.delete_from_cache()
            member = Member(user=self.user, network=network, state=Member.States.Pending.value)
            member.save()

            folder = Folder.objects.get_or_create(
                name=_('My Favorites'), network=member.network,
                user=member.user, collaboration=False, visible=False)[0]
            folder.save()
            member.folder = folder
            todolist = Folder.objects.get_or_create(
                name=_('My Todo List'), network=member.network,
                repeat_cycle=Folder.RepeatCycles.DAILY.value,
                user=member.user, collaboration=False, visible=False,
                issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
            todolist.save()
            todo_uids = ['78dddd27-58d6-410e-824d-7add58aa1cf7',
                         'b92b9ac9-6911-44fd-a72b-cfe7a168b872',
                         'c3755416-f8b0-4c02-89ae-a1b5cf8aa93c',
                         'ac0032c6-81ef-495b-87a7-1d2e8608cc89']
            for todo in ToDo.objects.filter(uid__in=todo_uids):
                todo.pk = None
                todo.save()
                todo.folder = todolist
                todo.save()
            member.todolist = todolist
            member.save()
            data = NetworkSerializer(instance=network, user=self.user).data
            #  create a subscription for network
            try:
                network.create_trial_subscription()
            except:
                print("Failed to create subscription for {0}-{1}".format(network.name, network.uid))
            #  create a subscription for network ends
            if user_credentials:
                # data.update(user_credentials)
                from users.serializers import ProfileSerializer
                serializer = ProfileSerializer(instance=self.user.profile)
                user_data = serializer.data
                user_data.update(user_credentials)
                udid = uuid4().hex
                user_data['device_token'] = udid
                data.update({'user': user_data})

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

    serializer_class = NetworkSerializer

    def parse_point(self, string):
        """Parse a latitude,longitude pair"""
        try:
            latitude, longitude = string.split(',')
            latitude, longitude = (float(latitude), float(longitude))
            return Point(longitude, latitude, srid=4326)
        except:
            raise ErrorBadRequest(_('Invalid near parameter'))

    def load_and_check_ownership(self, network_uid):
        """
        Loads database objects and checks ownership.
        """
        network = get_object_or_404(Network, pk=network_uid)

        # First check the user owns the account
        if not self.user.id == network.admin_id:
            raise ErrorPermissions()
        return network

    def get(self, request, network_uid):
        # point = None
        # near = self.request.GET.get('near', None)
        result = {}
        network = get_object_or_404(Network, pk=network_uid)
        if not (self.user.is_authenticated and Member.objects.filter(user=self.user, network=network).exists()):
            result = NetworkSerializer(instance=network, user=self.user).data
            result['channels'] = []
            result['membership'] = None
            return Response(result, status=status.HTTP_200_OK)

        if (network.state not in [Network.States.Draft.value, Network.States.Inactive.value]) and network.verified:
            # if network.expires and (network.expires < datetime.utcnow()):
            #     return None

            # if near:
            #     try:
            #         point = self.parse_point(near)
            #     except:
            #         raise ErrorBadRequest(_('Invalid near parameter'))

            # result = network.summarized_details_for_user(self.user, True, point=point)
            result = NetworkSerializer(instance=network, user=self.user).data
            result['channels'] = []
            for item in ChannelMember.objects.filter(channel__network=network,
                                                     member__user=self.user,
                                                     state=ChannelMember.States.Active.value):
                result['channels'].append({
                    "uid": item.channel_id,
                    "name": item.channel.name,
                    "channelMemberType": item.member_type,
                    "access": item.channel.access})

            result['membership'] = None
            if self.user and Member.objects.filter(user=self.user, network=network).exists():
                member = Member.objects.get(user=self.user, network=network)

                result['membership'] = {'uid': str(member.uid), 'state': member.state,
                                        'memberType': member.member_type,
                                        'userItems': member.user_items,
                                        'activity_notification_count': member.activity_notification_count
                                        }
                result['membership']['start_day'] = UserActivityLog.objects.filter(
                    user=member.user, network=member.network,
                    start_time__date=date.today()).exists()
                result['membership']['end_day'] = UserActivityLog.objects.filter(
                    user=member.user, network=member.network,
                    end_time__date=date.today()).exists()

                if member.member_role_id:
                    # result['membership']['memberRole'] = member.member_role.summarized
                    result['membership']['memberRole'] = member.member_role.role.summarized_for_user(self.user, member)
                    if NetworkRole.objects.filter(network=network, role_id=member.member_role.role_id).exists():
                        cr = NetworkRole.objects.filter(network=network, role_id=member.member_role.role_id)[0]
                        service_list = network.service.all().values('slug', 'name')
                        services = [{'name': i['name'], 'slug': i['slug']}
                                    for i in cr.service.all().values('slug', 'name') if i in service_list]
                        result['services'] = services

            return Response(result, status=status.HTTP_200_OK)

    def put(self, request, network_uid):

        network = self.load_and_check_ownership(network_uid)
        form = NetworkForm(self.data, instance=network)
        if form.is_valid():
            network_instance = form.save()

            false_list = [False, 'false', 'False', 'FALSE', 0, '0']
            true_list = [True, 'true', 'True', 'TRUE', 1, '1']
            if 'sendWeeklyReport' in self.data and self.data['sendWeeklyReport'] in true_list:
                network_instance.send_weekly_report = True
            elif 'sendWeeklyReport' in self.data and self.data['sendWeeklyReport'] in false_list:
                network_instance.send_weekly_report = False

            network_instance.save()
            form.save_m2m(network_instance)
            network_instance.delete_from_cache()
            serializer = NetworkSerializer(instance=network, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

        raise ErrorBadRequest(form.errors)


class UserMembershipListView(BaseView):
    """
    Lists all the network accounts of the account with given <uid>
    Also creates roles along with the membership if `role` is passed. See "alpha/roles/" for more info.

    query -- Filter memberships matching the query provided

    url: alpha/users/<username>/memberships/

    form: networks.forms.NetworkMemberForm
    """

    serializer_class = MemberListSerializer

    def filter_results(self, queryset):
        params = self.request.GET
        query = params.get('query', '')
        if query:
            queryset = queryset.textsearch(query)
        return queryset

    def get(self, request, username):
        """This resource works with the list of Networks associated with a user"""

        if not self.user.is_authenticated:
            raise ErrorPermissions()

        user = get_object_or_404(User.objects.only('id', 'username'), username=username)
        # print (user, self.user)
        # if not self.user == user:
        #     raise ErrorPermissions()

        queryset = Member.objects.filter(user_id=user.id, network__state=Network.States.Active.value)
        queryset = queryset.select_related('member_role', 'user')
        # queryset = queryset.filter(Q(network__expires__gte=datetime.utcnow()) | Q(network__expires__isnull=True))
        queryset = self.filter_results(queryset)
        # queryset = queryset.weighted_by_state().order_by('weight_state')
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
        # queryset = queryset.filter(visibility=True)
        network_type = request.GET.get('network_type', None)
        if network_type and network_type in settings.CONFIGURATIONS:
            network_type = settings.CONFIGURATIONS[network_type]['value']
        else:
            network_type = None
        if self.network:
            queryset = queryset.filter(network=self.network)
        if network_type:
            queryset = queryset.filter(network__network_type=network_type)
        queryset = queryset.order_by('-joined')
        return self.paginate(queryset)

    def post(self, request, username):
        # profile_data = None
        role = None
        # work = None
        # education = None
        # content = None
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network_uid = self.data.get('network', None)
        role = self.data.get('role')
        # education = self.data.get('education')
        # work = self.data.get('work')
        if role is not None:
            try:
                role = Role.objects.get(slug=role)
            except:
                raise ErrorBadRequest(_("Bad slug for role %s") % role)

        # if education is not None:
        #     try:
        #         content = Education.objects.get(uid=education)
        #     except:
        #         raise ErrorBadRequest(_("Invalid value %s for education") % education)

        # if work is not None:
        #     try:
        #         content = Work.objects.get(uid=work)
        #     except:
        #         raise ErrorBadRequest(_("Invalid value %s for work") % work)

        if not network_uid:
            raise ErrorBadRequest(_("Network is required"))
        try:
            network = get_object_or_404(Network, uid=network_uid)
        except:
            return Response("Network not found", status=status.HTTP_404_NOT_FOUND)

        if not Member.objects.filter(user=self.user, network=network).exists():
            form = NetworkMemberForm(self.data)
            if form.is_valid():
                member = form.save()
                member.user = self.user
                if member.network.api_request_state == Network.ApiRequestStates.Invite_Only.value:
                    if role.slug == 'external':
                        member.state = Member.States.Active.value
                    else:
                        member.state = Member.States.Pending.value
                member.save()

                # Creating member role
                if role is not None:
                    member_role = MemberRole(role=role, content=member)
                    member_role.save()
                    member.member_role = member_role
                    member.save()
                    member.set_notification_controls

                    # Role validation method goes here
                    if role.validation_method == Role.ValidationMethods.NONE.value:
                        member.state = Member.States.Active.value
                    elif role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                                    Role.ValidationMethods.EMAIL_DOMAIN.value]:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                        member.state = Member.States.Pending.value
                    elif role.validation_method == Role.ValidationMethods.PHONE.value:
                        member.state = Member.States.Pending.value

                    member.user.profile.delete_from_cache()
                    folder = Folder.objects.get_or_create(
                        name=_('My Favorites'), network=member.network,
                        user=member.user, collaboration=False, visible=False)[0]
                    folder.save()
                    member.folder = folder
                    todolist = Folder.objects.get_or_create(
                        name=_('My Todo List'), network=member.network,
                        repeat_cycle=Folder.RepeatCycles.DAILY.value,
                        user=member.user, collaboration=False, visible=False,
                        issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
                    todolist.save()
                    member.todolist = todolist
                    member.save()
                    todo_uids = ['78dddd27-58d6-410e-824d-7add58aa1cf7',
                                 'b92b9ac9-6911-44fd-a72b-cfe7a168b872',
                                 'c3755416-f8b0-4c02-89ae-a1b5cf8aa93c',
                                 'ac0032c6-81ef-495b-87a7-1d2e8608cc89']
                    for todo in ToDo.objects.filter(uid__in=todo_uids):
                        todo.pk = None
                        todo.save()
                        todo.folder = todolist
                        todo.save()
                    member.todolist = todolist
                    member.save()

                    if member.user == network.admin:
                        member.state = Member.States.Active.value

                    # Save related contents here..
                    # result = copy.deepcopy(GROUP_ROLES.get(role.slug, {}))
                    # for item in result:
                    #     if not result[item]['simple']:
                    #         continue
                    #     if self.data.get(result[item]['key']):
                    #         from dateutil import parser
                    #         try:
                    #             converted_val = parser.parse(self.data.get(result[item]['key'])).date()
                    #         except:
                    #             converted_val = self.data.get(result[item]['key'])
                    #         if result[item]['model'] == 'Member':
                    #             contents = [member]
                    #         else:
                    #             content_type = ContentType.objects.get(model=result[item]['model'].lower())
                    #             if result[item]['model'] in ['Work', 'Education']:
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     user=self.user, current=True, network=network)
                    #             elif result[item]['model'] == 'Account':
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     admin=self.user, network=network)
                    #             else:
                    #                 contents = content_type.get_all_objects_for_this_type(
                    #                     user=self.user, network=network)
                    #         if contents:
                    #             content = contents[0]
                    #         else:
                    #             content = content_type.model_class()()
                    #             content.user = self.user
                    #             content.network = network
                    #             if result[item]['model'] == 'Account':
                    #                 content.admin = self.user

                    #         if result[item]['field'] in FIELD_NAME_MAP:
                    #             field_dict = FIELD_NAME_MAP[result[item]['field']]
                    #             if field_dict['level'] == 1:
                    #                 if content._meta.get_field(
                    #                         field_dict['related_field']).related_model.objects.filter(
                    #                         pk=self.data.get(result[item]['key'])).exists():
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model.objects.filter(
                    #                         pk=converted_val)[0]
                    #                 else:
                    #                     if not getattr(content, field_dict['related_field']):
                    #                         if content._meta.get_field(
                    #                                 field_dict['related_field']).related_model.__name__ == 'City':
                    #                             if content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.filter(
                    #                                     uid=self.data.get(result[item]['key'])).exists():
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.get(
                    #                                     uid=self.data.get(result[item]['key']))
                    #                             else:
                    #                                 first_related_obj = None
                    #                         else:
                    #                             if not validate_uuid4(converted_val):
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model()
                    #                                 setattr(first_related_obj, field_dict['field'], converted_val)
                    #                                 first_related_obj.save()
                    #                             else:
                    #                                 first_related_obj = content._meta.get_field(
                    #                                     field_dict['related_field']).related_model.objects.get(
                    #                                     uid=self.data.get(result[item]['key'])).first()
                    #                     else:
                    #                         first_related_obj = getattr(content, field_dict['related_field'])
                    #                 if first_related_obj:
                    #                     if not getattr(first_related_obj, field_dict['field'], None):
                    #                         setattr(first_related_obj, field_dict['field'], converted_val)
                    #                         first_related_obj.save()
                    #                     setattr(content, field_dict['related_field'], first_related_obj)
                    #             elif field_dict['level'] == 2:
                    #                 if not getattr(content, field_dict['related_field']):
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model()
                    #                 else:
                    #                     first_related_obj = getattr(content, field_dict['related_field'])

                    #                 if first_related_obj._meta.get_field(field_dict['field']).related_model:
                    #                     if getattr(first_related_obj, field_dict['field'], None):
                    #                         second_related_obj = getattr(first_related_obj, field_dict['field'])
                    #                     else:
                    #                         try:
                    #                             second_related_obj = first_related_obj._meta.get_field(
                    #                                 field_dict['field']).related_model.objects.filter(
                    #                                     name__icontains=converted_val).first()
                    #                         except:
                    #                             if not validate_uuid4(converted_val):
                    #                                 second_related_obj = first_related_obj._meta.get_field(
                    #                                     field_dict['field']).related_model()
                    #                                 setattr(second_related_obj, field_dict['name'], converted_val)
                    #                                 if isinstance(second_related_obj, Address):
                    #                                     if not second_related_obj.source_id:
                    #                                         second_related_obj.source = GeoDataSource.objects.get(
                    #                                             code='system')
                    #                                     if not second_related_obj.city_id:
                    #                                         if member.network.network_type == 3 \
                    #                                                 and not member.network.city:
                    #                                             Member.objects.filter(
                    #                                                 network=member.network, user=member.user).delete()
                    #                                             raise ErrorBadRequest(
                    #                                                 _("Invalid Request, \
                    #                                                     network doesn't have city with it."))
                    #                                         if member.network.city:
                    #                                             second_related_obj.city = member.network.city
                    #                                 second_related_obj.save()
                    #                             else:
                    #                                 second_related_obj = None
                    #                     if not getattr(second_related_obj, field_dict['name'], None):
                    #                         setattr(second_related_obj, field_dict['name'], converted_val)
                    #                         second_related_obj.save()
                    #                     if field_dict['field'] == 'city' and isinstance(second_related_obj, City):
                    #                         first_related_obj.city = second_related_obj
                    #                     else:
                    #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
                    #                 else:
                    #                     if not validate_uuid4(converted_val):
                    #                         setattr(first_related_obj, field_dict['field'], converted_val)
                    #                 if isinstance(first_related_obj, Address):
                    #                     if not first_related_obj.source_id:
                    #                         first_related_obj.source = GeoDataSource.objects.get(code='system')
                    #                 first_related_obj.save()
                    #                 setattr(content, field_dict['related_field'], first_related_obj)

                    #             elif field_dict['level'] == 3:
                    #                 if not getattr(content, field_dict['related_field']):
                    #                     first_related_obj = content._meta.get_field(
                    #                         field_dict['related_field']).related_model()
                    #                     if first_related_obj._meta.get_field(field_dict['field']).related_model:
                    #                         second_related_obj = first_related_obj._meta.get_field(
                    #                             field_dict['field']).related_model()
                    #                         if second_related_obj._meta.get_field(field_dict['name']).related_model:
                    #                             if second_related_obj._meta.get_field(
                    #                                 field_dict['name']).related_model.objects.filter(
                    #                                     uid=converted_val).exists():
                    #                                 obj = second_related_obj._meta.get_field(
                    #                                     field_dict['name']).related_model.objects.get(
                    #                                     uid=converted_val)
                    #                                 setattr(second_related_obj, field_dict['name'], obj)
                    #                             else:
                    #                                 pass
                    #                         if isinstance(second_related_obj, Address):
                    #                             if not second_related_obj.source_id:
                    #                                 second_related_obj.source = \
                    #                                 GeoDataSource.objects.get(code='system')
                    #                         second_related_obj.save()
                    #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
                    #                     else:
                    #                         if not validate_uuid4(converted_val):
                    #                             setattr(first_related_obj, field_dict['related_field'], converted_val)
                    #                     first_related_obj.save()
                    #                     setattr(content, field_dict['related_field'], first_related_obj)
                    #         else:
                    #             if result[item]['field'] in ['start', 'end'] and result[item]['type'] == 'year':
                    #                 date_formated = str(self.data.get(result[item]['key']))
                    #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
                    #             elif result[item]['field'] in ['kid_age'] and result[item]['type'] == 'month_year':
                    #                 date_formated = str(self.data.get(result[item]['key']))
                    #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
                    #             else:
                    #                 value = self.data.get(result[item]['key'])
                    #                 if result[item]['field'] == 'gender':
                    #                     if value.lower() in ['male', 'm']:
                    #                         value = 'm'
                    #                     else:
                    #                         value = 'f'
                    #             setattr(content, result[item]['field'], value)
                    #         content.save()

                    #         # if not member_role.content:
                    #         member_role.content = content
                    #         member_role.role = role
                    #         member_role.save()
                    #         member.member_role = member_role
                    #         role_details = OrderedDict()
                    #         role_details['role'] = role.slug
                    #         for item in member.member_role.role.summarized_for_user(member.user, member)['fields']:
                    #             value = item['value']
                    #             if isinstance(value, datetime):
                    #                 value = value.year if value else None
                    #             try:
                    #                 value = str(value)
                    #             except:
                    #                 pass
                    #             role_details[item['key']] = value
                    #         member.role_details = role_details
                    #         network_availability_statuses = member.network.availability_choices.all().first()
                    #         default_availability = _(getattr(network_availability_statuses, 'name', ''))
                    #         member.availability_status = self.data.get('availabilityStatus', default_availability)
                    #         member.save()
                    member = update_role_details(member, role, self.data)
                    member.formatted_role = role.summarized_for_user(member.user, member)['formattedRole']
                    member.save()

                # check inviatation exists for this user
                if Invite.objects.filter(user__isnull=True, method_value=member.user.username,
                                         context_id=member.network_id, context=Invite.ContextTypes.NETWORK.value,
                                         state=Invite.States.ACTIVE.value).exists():
                    Invite.objects.filter(user__isnull=True, method_value=member.user.username,
                                          context_id=member.network_id, context=Invite.ContextTypes.NETWORK.value,
                                          state=Invite.States.ACTIVE.value).update(user=member.user)

                if Invite.objects.filter(
                        user=member.user, context_id=member.network_id,
                        context=Invite.ContextTypes.NETWORK.value, state=Invite.States.ACTIVE.value).exists():

                    invite = Invite.objects.filter(user=member.user, context_id=member.network_id,
                                                   context=Invite.ContextTypes.NETWORK.value,
                                                   state=Invite.States.ACTIVE.value).order_by('created').first()

                    if invite and member.network.reward_trigger.filter(slug='network-invite').exists():
                        reward_trigger = RewardTrigger.objects.get(slug='network-invite')
                        Reward.assign_to_user(user=invite.invited_user, credit_value=reward_trigger.amount,
                                              context=member.network, reward_trigger=reward_trigger)

                    if Member.objects.filter(user=invite.invited_user, network=member.network).exists():
                        member.referred_object = Member.objects.filter(
                            user=invite.invited_user, network=member.network).first()
                        member.save()
                    Invite.objects.filter(user=member.user, context_id=member.network_id,
                                          context=Invite.ContextTypes.NETWORK.value,
                                          state=Invite.States.ACTIVE.value).update(state=Invite.States.ARCHIVED.value)
                if member.network.points_earning:
                    if RewardTrigger.objects.filter(context_uid=str(member.network.uid), trigger='network-join',
                                                    context=RewardTrigger.Contexts.NETWORK.value).exists():
                        reward_trigger = RewardTrigger.objects.filter(
                            context_uid=str(member.network.uid),
                            trigger='network-join',
                            context=RewardTrigger.Contexts.NETWORK.value).first()
                        Reward.assign_to_user(user=member.user, reward_trigger=reward_trigger,
                                              context=RewardTrigger.Contexts.NETWORK.value, member=member,
                                              condition_table=member)
                post = None
                if network.welcome and member.state == Member.States.Active.value:
                    post = Post.create_welcome_post(member)
                if member.state == Member.States.Active.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
                    if not InAppNotifications.objects.filter(
                        content_type=ContentType.objects.get_for_model(Member),
                            content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                        member.create_inappnotifications(inappnotification_type, user=self.user, post=post)
                elif member.state == Member.States.Pending.value:
                    inappnotification_type = InAppNotificationType.objects.get(slug='new-member-request')
                    if not InAppNotifications.objects.filter(
                        content_type=ContentType.objects.get_for_model(Member),
                            content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                        member.create_inappnotifications(inappnotification_type, user=self.user, post=post)

                member.delete_from_cache()
                member.user.profile.delete_from_cache()
                update_membership.delay(str(member.uid))
                serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
                return Response(serializer.data, status=status.HTTP_201_CREATED)
            else:
                raise ErrorBadRequest(form.errors)
        else:
            member = Member.objects.filter(user=self.user, network=network).first()
            serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)


class UserMembershipDetailView(BaseView):
    """
    Get the details of the membership of the requesting user with membership_uid.
    Allows users to edit these values : weeklyEmail, dealPush, autoRenew, eventPush, announcementEmail,
    announcementPush, memberInfo, memberId, state
    Also allows the user to delete the membership, to leave from the network.

    url: alpha/users/<username>/memberships/<membership_uid>/

    form: networks.forms.ContributorForm
    """

    serializer_class = MemberSerializer

    def get(self, request, username, member_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        member = Member.objects.filter(uid=member_uid).annotate_for_user(self.user).first()
        if not member:
            raise ErrorBadRequest()
        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
        data = serializer.data
        data['followingCount'] = Relationship.objects.filter(
            network=member.network,
            status=RelationshipStatus.objects.following(),
            from_user=member.user, follow=True).count()
        data['followerCount'] = Relationship.objects.filter(
            network=member.network,
            status=RelationshipStatus.objects.following(),
            to_user=member.user, follow=True).count()
        if not self.user == member.user and member.member_role:
            data['fields'] = member.member_role.role.summarized_for_user(member.user, member)['fields']
            if 'my_relations' not in data['user']:
                data['user']['my_relations'] = {}

            data['user']['my_relations']['following'] = True if Relationship.objects.filter(
                network=member.network,
                status=RelationshipStatus.objects.following(),
                from_user=self.user, to_user=member.user,
                follow=True).exists() else False
            data['user']['my_relations']['followed'] = True if Relationship.objects.filter(
                network=member.network,
                status=RelationshipStatus.objects.following(),
                from_user=member.user, to_user=self.user,
                follow=True).exists() else False
            data['user']['my_relations']['flagged'] = Flag.objects.filter(
                user=self.user, content_uid=member.uid).first().uid \
                if Flag.objects.filter(user=self.user, content_uid=member.uid).exists() else None
        return Response(data, status=status.HTTP_200_OK)

    def put(self, request, username, member_uid):

        member = get_object_or_404(Member, pk=member_uid)
        member.delete_from_cache()
        old_role = member.role
        current_member_state = member.state
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        if not self.user == member.user:
            raise ErrorPermissions()
        # member_info = self.data.get('memberInfo', None)
        state = self.data.get('state', None)
        member_id = self.data.get('member_id', None)
        code = self.data.get('sms_code', None)

        if code is not None:
            if member.verification_code != code:
                raise ErrorBadRequest(_("Invalid smsCode."))
            elif member.verification_expires < datetime.utcnow():
                raise ErrorBadRequest(_("smsCode expired. Please request for a new code."))

        if member_id:
            if Member.objects.filter(member_id__iexact=member_id).exists():
                raise ErrorBadRequest(_("Member ID already used for another account."))
            else:
                member.member_id = member_id
        if state and state in ['active', '1', 1]:
            member.state = Member.States.Active.value
        elif state and state in ['pending', '0', 0]:
            member.state = Member.States.Pending.value
        member.save()

        # Role update view.
        role = self.data.get('role', None)
        if role is not None:
            try:
                role = Role.objects.get(slug=role)
            except:
                raise ErrorBadRequest(_("Bad slug for role %s") % role)
            if not member.member_role:
                member_role = MemberRole(role=role, content=member)
            else:
                member_role = member.member_role
                member_role.content = member
                member_role.role = role
            member_role.save()
            member.member_role = member_role

            # Role validation method goes here
            # if member.state != Member.States.Active.value:
            if role != old_role:
                if role.validation_method == Role.ValidationMethods.NONE.value:
                    member.state = Member.States.Active.value
                elif role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                                Role.ValidationMethods.EMAIL_DOMAIN.value]:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.CONFIRM.value:
                    member.state = Member.States.Pending.value
                elif role.validation_method == Role.ValidationMethods.PHONE.value:
                    member.state = Member.States.Pending.value
            if member.user == member.network.admin:
                member.state = Member.States.Active.value

            # result = copy.deepcopy(GROUP_ROLES.get(role.slug, {}))
            # for item in result:
            #     if not result[item]['simple']:
            #         continue
            #     if self.data.get(result[item]['key']):
            #         from dateutil import parser
            #         try:
            #             date_converted = parser.parse(self.data.get(result[item]['key'])).date()
            #             self.data[result[item]['key']] = date_converted
            #         except:
            #             pass
            #         if result[item]['model'] == 'Member':
            #             contents = [member]
            #         else:
            #             content_type = ContentType.objects.get(model=result[item]['model'].lower())
            #             if result[item]['model'] in ['Work', 'Education']:
            #                 contents = content_type.get_all_objects_for_this_type(
            #                     user=self.user, current=True, network=member.network)
            #             elif result[item]['model'] == 'Account':
            #                 contents = content_type.get_all_objects_for_this_type(
            #                     admin=self.user, network=member.network)
            #             else:
            #                 contents = content_type.get_all_objects_for_this_type(
            #                     user=self.user, network=member.network)
            #         if contents:
            #             content = contents[0]
            #         else:
            #             content = content_type.model_class()()
            #             content.user = self.user
            #             content.network = member.network
            #             if result[item]['model'] == 'Account':
            #                 content.admin = self.user

            #         if result[item]['field'] in FIELD_NAME_MAP:
            #             field_dict = FIELD_NAME_MAP[result[item]['field']]
            #             if field_dict['level'] == 1:
            #                 if content._meta.get_field(
            #                         field_dict['related_field']).related_model.objects.filter(
            #                         pk=self.data.get(result[item]['key'])).exists():
            #                     first_related_obj = content._meta.get_field(
            #                         field_dict['related_field']).related_model.objects.filter(
            #                         pk=self.data.get(result[item]['key']))[0]
            #                 else:
            #                     if not getattr(content, field_dict['related_field']):
            #                         first_related_obj = content._meta.get_field(
            #                             field_dict['related_field']).related_model()
            #                         if content._meta.get_field(
            #                                 field_dict['related_field']).related_model.__name__ == 'City':
            #                             if content._meta.get_field(
            #                                     field_dict['related_field']).related_model.objects.filter(
            #                                     uid=self.data.get(result[item]['key'])).exists():
            #                                 first_related_obj = content._meta.get_field(
            #                                     field_dict['related_field']).related_model.objects.get(
            #                                     uid=self.data.get(result[item]['key']))
            #                             elif content._meta.get_field(
            #                                     field_dict['related_field']).related_model.objects.filter(
            #                                     name=self.data.get(result[item]['key'])).exists():
            #                                 first_related_obj = content._meta.get_field(
            #                                     field_dict['related_field']).related_model.objects.filter(
            #                                     name=self.data.get(result[item]['key'])).first()
            #                             else:
            #                                 first_related_obj = None
            #                         else:
            #                             first_related_obj = None
            #                     else:
            #                         first_related_obj = getattr(content, field_dict['related_field'])
            #                 if first_related_obj:
            #                     if self.data.get(result[item]['key']) and not validate_uuid4(
            #                             self.data.get(result[item]['key'])):
            #                         setattr(first_related_obj, field_dict['field'],
            #                                 self.data.get(result[item]['key']))
            #                     first_related_obj.save()
            #                     setattr(content, field_dict['related_field'], first_related_obj)
            #             elif field_dict['level'] == 2:
            #                 if not getattr(content, field_dict['related_field']):
            #                     first_related_obj = content._meta.get_field(
            #                           field_dict['related_field']).related_model()
            #                 else:
            #                     first_related_obj = getattr(content, field_dict['related_field'])

            #                 if first_related_obj._meta.get_field(field_dict['field']).related_model:
            #                     if getattr(first_related_obj, field_dict['field'], None):
            #                         second_related_obj = getattr(first_related_obj, field_dict['field'])
            #                     else:
            #                         try:
            #                             second_related_obj = first_related_obj._meta.get_field(
            #                                 field_dict['field']).related_model.objects.filter(
            #                                     name__icontains=self.data.get(result[item]['key'])).first()
            #                         except:
            #                             if not validate_uuid4(self.data.get(result[item]['key'])):
            #                                 second_related_obj = first_related_obj._meta.get_field(
            #                                     field_dict['field']).related_model()
            #                                 setattr(second_related_obj, field_dict['name'], self.data.get(
            #                                     result[item]['key']))
            #                                 if isinstance(second_related_obj, Address):
            #                                     if not second_related_obj.source_id:
            #                                        second_related_obj.source = GeoDataSource.objects.get(
            #                                            code='system')
            #                                     if not second_related_obj.city_id:
            #                                         if member.network.network_type == 3 and not member.network.city:
            #                                             raise ErrorBadRequest(
            #                                                 _("Invalid Request, network doesn't have city with it."))
            #                                         if member.network.city:
            #                                             second_related_obj.city = member.network.city
            #                                 second_related_obj.save()
            #                     if self.data.get(result[item]['key']) and not validate_uuid4(
            #                             self.data.get(result[item]['key'])):
            #                        setattr(second_related_obj, field_dict['name'], self.data.get(
            #                            result[item]['key']))
            #                         second_related_obj.save()
            #                     if field_dict['field'] == 'city' and isinstance(second_related_obj, City):
            #                         first_related_obj.city = second_related_obj
            #                     else:
            #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
            #                 else:
            #                    if not validate_uuid4(self.data.get(result[item]['key'])):
            #                        setattr(first_related_obj, field_dict['field'],
            #                                self.data.get(result[item]['key']))
            #                 if isinstance(first_related_obj, Address):
            #                     if not first_related_obj.source_id:
            #                         first_related_obj.source = GeoDataSource.objects.get(code='system')
            #                 first_related_obj.save()
            #                 setattr(content, field_dict['related_field'], first_related_obj)

            #             elif field_dict['level'] == 3:
            #                 if not getattr(content, field_dict['related_field']):
            #                    first_related_obj = content._meta.get_field(
            #                        field_dict['related_field']).related_model()
            #                     if first_related_obj._meta.get_field(field_dict['field']).related_model:
            #                         second_related_obj = first_related_obj._meta.get_field(
            #                             field_dict['field']).related_model()
            #                         if second_related_obj._meta.get_field(field_dict['name']).related_model:
            #                             if second_related_obj._meta.get_field(
            #                                     field_dict['name']).related_model.objects.filter(
            #                                     uid=self.data.get(result[item]['key'])).exists():
            #                                 obj = second_related_obj._meta.get_field(
            #                                     field_dict['name']).related_model.objects.get(
            #                                     uid=self.data.get(result[item]['key']))
            #                                 setattr(second_related_obj, field_dict['name'], obj)
            #                             else:
            #                                 pass
            #                         if isinstance(second_related_obj, Address):
            #                             if not second_related_obj.source_id:
            #                                 second_related_obj.source = GeoDataSource.objects.get(code='system')
            #                         second_related_obj.save()
            #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
            #                     else:
            #                         if not validate_uuid4(self.data.get(result[item]['key'])):
            #                             setattr(first_related_obj, field_dict['related_field'], self.data.get(
            #                                 result[item]['key']))
            #                     first_related_obj.save()
            #                     setattr(content, field_dict['related_field'], first_related_obj)
            #                 else:
            #                     first_related_obj = getattr(content, field_dict['related_field'])
            #                     if first_related_obj._meta.get_field(field_dict['field']).related_model:
            #                         second_related_obj = getattr(first_related_obj, field_dict['field'])
            #                         if second_related_obj._meta.get_field(field_dict['name']).related_model:
            #                             if second_related_obj._meta.get_field(
            #                                     field_dict['name']).related_model.objects.filter(
            #                                     uid=self.data.get(result[item]['key'])).exists():
            #                                 obj = second_related_obj._meta.get_field(
            #                                     field_dict['name']).related_model.objects.get(
            #                                     uid=self.data.get(result[item]['key']))
            #                                 setattr(second_related_obj, field_dict['name'], obj)
            #                                 second_related_obj.save()
            #                         setattr(first_related_obj, field_dict['field'], second_related_obj)
            #                         first_related_obj.save()
            #                     setattr(content, field_dict['related_field'], first_related_obj)
            #         else:
            #             if result[item]['field'] in ['start', 'end'] and result[item]['type'] == 'year':
            #                 date_formated = str(self.data.get(result[item]['key']))
            #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
            #             elif result[item]['field'] in ['kid_age'] and result[item]['type'] == 'month_year':
            #                 date_formated = str(self.data.get(result[item]['key']))
            #                 value = dparser.parse(date_formated, fuzzy=True, tzinfos=['UTC'])
            #             else:
            #                 value = self.data.get(result[item]['key'])
            #                 if result[item]['field'] == 'gender':
            #                     if value.lower() in ['male', 'm']:
            #                         value = 'm'
            #                     else:
            #                         value = 'f'
            #             setattr(content, result[item]['field'], value)
            #         content.save()

            #         # if not member_role.content:
            #         member_role.content = content
            #         member_role.save()
            #         role_details = OrderedDict()
            #         role_details['role'] = role.slug
            #         for item in member.member_role.role.summarized_for_user(member.user, member)['fields']:
            #             value = item['value']
            #             if isinstance(value, datetime):
            #                 value = value.year if value else None
            #             try:
            #                 value = str(value)
            #             except:
            #                 pass
            #             role_details[item['key']] = value
            #         member.role_details = role_details
            member = update_role_details(member, role, self.data)
            member.formatted_role = role.summarized_for_user(member.user, member)['formattedRole']

        if self.data.get('availability_status'):
            member.availability_status = self.data.get('availability_status')
            if member.network.status_change_notification:
                inappnotification_type = InAppNotificationType.objects.get(slug='member-status-update')
                member.create_inappnotifications(inappnotification_type, user=member.user)

        if self.data.get('bio_line'):
            member.bio_line = self.data.get('bio_line')
        if self.data.get('visibility'):
            visibility = self.data.get('visibility')
            if visibility in [True, 1, '1', 'True', 'true']:
                member.visibility = True
            else:
                member.visibility = False
        member.save()
        if member.state == Member.States.Active.value and not (current_member_state == Member.States.Active.value):
            post = None
            if member.network.welcome and member.state == Member.States.Active.value:
                post = Post.create_welcome_post(member)
            inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
            if not InAppNotifications.objects.filter(
                content_type=ContentType.objects.get_for_model(Member),
                    content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                member.create_inappnotifications(inappnotification_type, user=member.user, post=post)

        member.user.profile.delete_from_cache()
        update_membership.delay(str(member.uid))

        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, member_uid):

        member = get_object_or_404(Member, pk=member_uid)
        user = member.user
        # network = member.network

        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if not self.user == member.user:
            raise ErrorBadRequest()
        member.delete_from_cache()
        user.profile.delete_from_cache()
        member.deactivate()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembershipListView(BaseView):
    """
    Lists all the members of the network with given network uid.

    lastLogin -- Filter members who had loged in within the days provided.
    query -- Filter members matching the query provided
    filter -- Filter members with given state (active|pending|inactive)
    verified -- Filter members with validated profile
    sorting -- Sorts the queryset according to the value provided.

    url: alpha/networks/<network_uid>/members/

    form: users.forms.ExternalUserSignupForm

    """

    serializer_class = MemberSerializer

    def filter_results(self, queryset):
        params = self.request.GET
        similar_to_member_filters = []
        member = Member.objects.filter(user=self.user, network=self._network).values('role_details').first()
        if member and member['role_details']:
            if isinstance(member['role_details'], dict):
                similar_to_member_filters = member['role_details'].keys()
            else:
                similar_to_member_filters = member['role_details'].keys()
        filter_name = params.get('filter', '')
        last_login = params['lastLogin'] if params.get('lastLogin', False) else params.get('lastlogin', None)
        if filter_name == 'active':
            queryset = queryset.filter(state=Member.States.Active.value)
        elif filter_name == 'pending':
            queryset = queryset.filter(state=Member.States.Pending.value)
        elif filter_name == 'inactive':
            queryset = queryset.filter(state=Member.States.Denied.value)
        elif filter_name:
            raise ErrorBadRequest(_("Invalid filter %s") % filter_name)

        if params.get('status', None):
            queryset = queryset.filter(availability_status=params.get('status'))
        if last_login:
            try:
                last_login = int(last_login)
                timeago = datetime.utcnow() - timedelta(days=int(last_login))
                queryset = queryset.filter(user__last_login__gte=timeago.date())
            except:
                raise ErrorBadRequest(_("Please provide an integer for lastLogin"))
        role = params.get('role', None)
        for item in similar_to_member_filters:
            if params.get(item, None):
                queryset = queryset.filter(role_details__icontains='"%s": "%s"' % (item, params[item]))
        if role is not None:
            queryset = queryset.filter(member_role__role__slug=role)

        channel = params.get('channel', None)
        if channel:
            if Channel.objects.filter(uid=channel).first():
                member_uids = ChannelMember.objects.filter(channel_id=channel).values_list('member_id', flat=True)
                queryset = queryset.filter(uid__in=member_uids)
            else:
                raise ErrorBadRequest(_("Please provide a valid channel"))

        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)
        sorting_name = params.get('sorting', None)
        if sorting_name == 'name':
            queryset = sorted(queryset, key=lambda a: a.name.lower())
        elif sorting_name == 'name_desc':
            queryset = sorted(queryset, key=lambda a: a.name.lower(), reverse=True)
        elif sorting_name == 'joined':
            queryset = queryset.order_by(*['-joined'])
        elif sorting_name == 'joined_asc':
            queryset = queryset.order_by(*['joined'])
        elif sorting_name == 'points':
            queryset = sorted(queryset, key=lambda m: m.points, reverse=True)
        elif sorting_name == 'month_points':
            queryset = sorted(queryset, key=lambda m: m.month_points, reverse=True)
        elif sorting_name == 'distance':
            if self.user.profile.city:
                point = self.user.profile.city.point
                queryset = queryset.distance(point, field_name='user__profile__city__point').order_by('distance')
            else:
                raise ErrorBadRequest(_("User has no city to sort this filter"))
        elif not sorting_name:
            queryset = queryset.order_by(*['-joined'])
        if not sorting_name:
            queryset = queryset.order_by('user__first_name')

        if params.get('membership_level'):
            queryset = queryset.filter(membership_level__name=params.get('membership_level'))
        if params.get('membership_status'):
            queryset = queryset.filter(
                member_transaction__status=Transaction.MembershipStatus.from_slug(params.get('membership_status')))
        if params.get('renewal_status'):
            queryset = queryset.filter(
                membership_level__renewal_freequency=SubscriptionTemplate.RenewalFreequencies.from_slug(
                    params.get('renewal_status')))
        if params.get('trial_period'):
            queryset = queryset.filter(
                member_transaction__on_trial=Transaction.TrialChoices.from_slug(params.get('trial_period')))

        for key in filterable_roles():
            if key in params:
                search_pattern = '"%s": "%s"' % (key, params[key])
                queryset = queryset.filter(role_details__icontains=search_pattern)
        custom_privacy = params.get('custom_privacy')
        if custom_privacy:
            custom_privacy = ast.literal_eval(custom_privacy)
            queryset = queryset.filter(user__id__in=custom_privacy)

        return queryset

    def load_and_check_ownership(self, network_uid):
        """
        Loads database objects and checks ownership.
        """
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(user=self.user, network=network).values('type').first()
        if (not self.user.id == network.admin_id) and not (member and member['type'] == Member.Types.Admin.value):
            raise ErrorPermissions()
        return network

    def post(self, request, network_uid):
        network = self.load_and_check_ownership(network_uid)
        post_data = self.data
        member_uids = post_data.get('member_id', '')
        action = post_data.get('action')
        member_uids = member_uids.split('|')
        if member_uids:
            if action == 'admin':
                for member in Member.objects.filter(network=network, uid__in=member_uids):
                    member.type = Member.Types.Admin.value
                    member.save()
                    member.delete_from_cache()
            elif action == 'normal':
                for member in Member.objects.filter(network=network, uid__in=member_uids):
                    member.type = Member.Types.Normal.value
                    member.save()
                    member.delete_from_cache()
            return Response({'success': 'Successfully updated members'}, status=status.HTTP_201_CREATED)
        raise ErrorBadRequest({'error': 'Send memberId, multiple values separated by "|"'})

    def check_credentials(self, network):
        if not self.user or not self.user.is_authenticated:
            raise ErrorPermissions()
        elif not Member.objects.filter(Q(network=network,
                                         user=self.user,
                                         state=Member.States.Active.value) &
                                       Q(expires__isnull=True) |
                                       Q(expires__gt=datetime.utcnow())).exists():
            raise ErrorPermissions()
        return True

    def get(self, request, network_uid):
        """Returns a list of Members associated with a Network"""

        network = get_object_or_404(Network.objects.only('uid', 'admin'), uid=network_uid)
        self._network = network
        # if not self.check_credentials(network):
        #     raise ErrorPermissions()
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        queryset = Member.objects.filter(network=network, visibility=True)
        member = Member.objects.filter(network=network, user=self.user).first()

        if (self.user.id == network.admin_id) or \
                (member and member.type == Member.Types.Admin.value):
            queryset = queryset.filter(
                state__in=[Member.States.Active.value, Member.States.Pending.value])
        else:
            queryset = queryset.filter(state=Member.States.Active.value)

        if member and member.role and member.role.slug == 'external':
            channel_uids = ChannelMember.objects.filter(
                member=member).values_list('channel_id', flat=True)
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids).values_list('member_id', flat=True)
            queryset = queryset.filter(
                uid__in=member_uids, member_role__role__slug='external')
        else:
            queryset = queryset.exclude(member_role__role__slug='external')

        # queryset = queryset.exclude(user=self.user)
        queryset = queryset.select_related()
        queryset = self.filter_results(queryset)
        if self.user.is_authenticated:
            queryset = queryset.annotate_for_user(self.user)
            # point = self.user.profile.point
            # sort by nearme
            # if point:
            #     queryset.distance(point, field_name='user__profile__point').order_by('distance')

        return self.paginate(queryset)


class MembershipDetailView(BaseView):
    """
    Get the details of the member with member_id.
    Allows network admin to change state of member

    url: alpha/networks/<network_uid>/members/<member_id>/
    """

    serializer_class = MemberSerializer

    def load_and_check_ownership(self, network_uid, member_uid):
        """
        Loads database objects and checks ownership.
        """
        member = Member.objects.filter(uid=member_uid).annotate_for_user(self.user).first()
        if not member:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        if not self.user == member.user and self.user != member.network.admin \
                and not Member.objects.filter(network=member.network, user=self.user, type=Member.Types.Admin.value):
            raise ErrorPermissions()
        return (network, member)

    def get(self, request, network_uid, member_uid):

        network, member = self.load_and_check_ownership(network_uid, member_uid)

        serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, member_uid):

        # if self.access_level == self.AccessLevels.NETWORK:
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        current_member_state = member.state
        state = self.data.get('state', None)
        type = self.data.get('type', 0)
        if type == 'admin':
            member.type = Member.Types.Admin.value
        elif type == 'lead':
            member.type = Member.Types.Lead.value
        elif type == 'normal':
            member.type = Member.Types.Normal.value

        if state == 'inactive':
            # denied_reason = self.data.get('deniedReason', None)
            # member.denied_reason = denied_reason
            member.save()
            welcome_post = PostAttachment.objects.filter(member=member, post__welcome_post=True).first()
            if welcome_post:
                welcome_post.post.delete_from_cache()
                welcome_post.post.delete()
            member.delete_from_cache()
            member.deactivate()
            # if member.user.profile.startup_uid and str(member.network.uid) == str(member.user.profile.startup_uid):
            #     member.user.profile.startup_type = None
            #     member.user.profile.startup_uid = None
            #     member.user.profile.save()
            # network.delete_from_cache()
            # serializer = MemberSerializer(instance=member, network=self.network, user=self.user).data
            return Response({'status': 'Member deactivated'}, status=status.HTTP_200_OK)

        else:
            if state == 'active':
                member.activate()
                post = None
                if network.welcome and member.state == Member.States.Active.value \
                        and not current_member_state == Member.States.Active.value:
                    post = Post.create_welcome_post(member)
                network.delete_from_cache()
                inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
                if not InAppNotifications.objects.filter(
                    content_type=ContentType.objects.get_for_model(Member),
                        content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
                    member.create_inappnotifications(
                        inappnotification_type,
                        user=member.user, send_notification_flag=True, post=post)

            # member.delete_from_cache()
            # member.user.profile.delete_from_cache()
            serializer = MemberSerializer(instance=member, network=self.network, user=self.user)
            return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, member_uid):
        # status = 'failed'
        network, member = self.load_and_check_ownership(network_uid, member_uid)
        # if self.user == network.admin:
        user = member.user
        inappnotification_type = InAppNotificationType.objects.get(slug='member-termination')
        welcome_post = PostAttachment.objects.filter(member=member, post__welcome_post=True).first()
        if welcome_post:
            welcome_post.post.delete_from_cache()
            welcome_post.post.delete()
        member.create_inappnotifications(inappnotification_type, user=self.user)
        user.profile.delete_from_cache()
        member.delete_from_cache()
        member.deactivate()
        # Member.objects.filter(network=network, user=user).delete()
        if user.profile.startup_uid and str(network.uid) == str(user.profile.startup_uid):
            user.profile.startup_type = None
            user.profile.startup_uid = None
            user.profile.save()
        # status = 'success'
        return Response(status=status.HTTP_204_NO_CONTENT)


class GalleryForNetworkListView(GalleryListView):
    PARENT_CLASS = Network


class DepartmentListViewBase(BaseView):
    # Lists all network departments.

    serializer_class = DepartmentSerializer

    def get(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)
            queryset = network.department.all().order_by('name')
            query = self.request.GET.get('query', None)
            if query is None:
                key = '%s_department_qs' % str(network_uid)
                if key in cache:
                    queryset = cache.get(key)
                else:
                    cache.set(key, queryset)
            else:
                queryset = queryset.filter(name__icontains=query)
            return self.paginate(queryset)
        except ParseError as e:
            raise ErrorBadRequest(e.message)


class PostCategoryListViewBase(BaseView):

    serializer_class = CategorySerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        queryset = network.post_category.all()

        if Member.objects.filter(network=network, user=self.user).exists():
            member = Member.objects.filter(network=network, user=self.user).select_related('network', 'user').first()
        else:
            raise ErrorPermissions()

        products = Product.objects.filter(network=network).select_related('user', 'network')
        products = get_privacy_filtered_results(member, products, self.user)
        projects = Project.objects.filter(network=network).select_related('user', 'network')
        projects = get_privacy_filtered_results(member, projects, self.user)
        projects = projects.annotate_for_user(self.user)

        return Response({'meta': {'total_count': queryset.count()},
                         'objects': CategorySerializer(queryset, many=True).data,
                         'offerCategories': CategorySerializer(
                         queryset.filter(type=Post.Types.OFFER.value).order_by('name'), many=True).data,
                         'eventCategories': CategorySerializer(
                         queryset.filter(type=Post.Types.EVENT.value).order_by('name'), many=True).data,
                         'postCategories': CategorySerializer(
                         queryset.filter(type=Post.Types.POST.value).order_by('name'), many=True).data,
                         'issueProducts': ProductSerializer(products, many=True).data,
                         'issueProjects': ProjectSerializer(projects, many=True).data,
                         })


# class RoleListViewBase(BaseView):
#     # Lists all the network roles.

#     serializer_class = RoleSerializer

#     def get(self, request, network_uid):
#         network = get_object_or_404(Network, pk=network_uid)
#         queryset = network.roles.all()
#         return self.paginate(queryset)


class MembershipVerification(GenericView):
    initial = {'key': 'value'}
    template_name = 'membership_verification.html'

    @method_decorator(csrf_exempt)
    def dispatch(self, request, *args, **kwargs):
        lang = request.GET.get('l') or request.POST.get('l')
        if lang:
            translation.activate(lang)
        return super(MembershipVerification, self).dispatch(request, *args, **kwargs)

    # def get(self, request, *args, **kwargs):
    #     return render(request, self.template_name, {'success': False})

    def get(self, request, *args, **kwargs):
        # url = request.META['HTTP_REFERER']
        # code = parse_qs(urlparse(url).query).get('code')
        # member_uid = parse_qs(urlparse(url).query).get('member_uid')
        # email = parse_qs(urlparse(url).query).get('email')
        code = request.GET.get('code')
        member_uid = request.GET.get('member_uid')
        # email = email[0] if email else None

        from user_agents import parse
        agent = parse(request.META.get('HTTP_USER_AGENT', ''))
        message = None
        verified = False
        if not code or not member_uid:
            message = _("Sorry, Invalid request")
            success = True
        else:
            code = code[0] if isinstance(code, list) else code
            member_uid = member_uid[0] if isinstance(member_uid, list) else member_uid

        # data = request.POST.copy()
        # username = data.get('username', None)
        # if username is None:
        #     success = True
        #     message = _("Username is required.")
        # password = data.get('password', None)
        # if password is None:
        #     success = True
        #     message = _("Password is required.")
        # if not User.objects.filter(username=username).exists():
        #     success = True
        #     message = _("Sorry, Unable to find corresponding user with this username.")
        # else:
        #     user = User.objects.filter(username=username)[0]
        #     if not user.check_password(password):
        #         success = True
        #         message = _("Sorry, Incorrect password.")
        url = None

        if not Member.objects.filter(uid=member_uid, verification_code=code).exists():
            success = True
            message = _("Sorry, Invalid request.")
        else:
            member = Member.objects.get(uid=member_uid)
            # if member.user != user:
            #     success = True
            #     message = _("Sorry, Invalid User")
            # else:
            #     if member.verification_expires < datetime.utcnow():
            #         success = True
            #         message = _("Sorry, Link expired.")
            #     else:
            success = True
            message = _("Your request has been successfully processed")
            verified = True
            from networks.tasks import verify_member
            verify_member.delay(member_uid)
            if agent.is_mobile:
                url = member.network.app_url or 'https://my.peerbie.com/'
            else:
                url = 'https://my.peerbie.com/'
        # request_format = data.get('format')
        result = {'success': success, 'message': message,
                  'url': url, 'verified': verified
                  }

        # if request_format == 'json':
        #     return HttpResponse(json.dumps(result))
        return render(request, self.template_name, result)


class MembershipReVerification(BaseView):
    """
    Allows user to request verification email link or sms code again

    Post Parameters:
    -- phone
    -- email
    """

    serializer_class = MemberSerializer

    def post(self, request, membership_uid):

        # Load the resource
        member = get_object_or_404(Member, uid=membership_uid)
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        if self.user != member.user:
            raise ErrorPermissions()

        phone = self.data.get('phone', None)
        email = self.data.get('email', None)
        role = member.member_role.role if member.member_role else None
        if role is None:
            raise ErrorBadRequest(_("Member has no proper Role associiated with"))
        else:
            if role.validation_method in [Role.ValidationMethods.EMAIL.value,
                                          Role.ValidationMethods.EMAIL_DOMAIN.value]:
                if email is None:
                    raise ErrorBadRequest(_("Please email in request"))
                else:
                    if email and Member.objects.filter(
                            network=member.network, verification_email=email).exclude(uid=member.uid).exists():
                        raise ErrorBadRequest(
                            _("This email is already associated with another user. Please try another email."))
                    if not validate_email(email):
                        raise ErrorBadRequest(_("Please provide a valid email adddress. (validation failed)"))
                    verification_code = str(randint(100000, 999999))
                    # current_site = Site.objects.get_current()
                    verify_link = \
                        "http://api.peerbie.com/alpha/membership_verification/?code=%s&member_uid=%s&email=%s" %\
                        (verification_code, str(member.uid), email)
                    language = None
                    email_domain = email.split('@')[1]
                    if member.network.api_request_state != Network.ApiRequestStates.Invite_Only.value:
                        if member.network.validation_value and email_domain not in member.network.validation_value:
                            raise ErrorBadRequest(_("Provided email doesn't match with network validation value."))
                    from django.utils import translation
                    from django.utils.safestring import mark_safe
                    if self.user.profile.country:
                        language = self.user.profile.country.default_locale
                        if language:
                            translation.activate(language.code)
                    elif self.user.profile.language:
                            language = member.user.profile.language.code
                            translation.activate(language)
                    if language == 'tr':
                        peerbie_url = 'https://tr.peerbie.com/'
                    else:
                        peerbie_url = '"https://peerbie.com/'
                    context = {
                        'subject': _('Membership, email verification'),
                        'full_name': _("Hi %(fullname)s ") % {'fullname': member.user.profile.get_full_name},
                        'welcome_to': _("Welcome to %(network_name)s") %
                        {'network_name': member.network.formatted_name},
                        'recieved_request': _("We received your request to join the network %(network_name)s ") %
                        {'network_name': member.network.formatted_name},
                        'confirm_text': _("Please confirm your email address by clicking on the button below"),
                        'confirm': _("Click here to confirm"),
                        'thanks': _("- Thanks"),
                        'find_more': _("By the way if you're wondering where you can find more of this"),
                        'visit': mark_safe(_("visit %(peerbie_url)s ") % {'peerbie_url': ''}),
                        'peerbie_url': peerbie_url,
                        'verification_link': verify_link,
                        'footer': _("Sent by Peerbie app %(email)s ") % {'email': 'hello@peerbie.com'},
                    }
                    membership_verification_email.delay(context, email)
                    member.verification_expires = datetime.utcnow() + timedelta(minutes=15)
                    member.verification_code = verification_code
                    member.verification_email = email
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    print (verify_link)
                    return Response({'status': 'success', 'verificationCode': '%s' % str(member.verification_code),
                                     'validatePeriod': 15}, status=status.HTTP_200_OK)
            elif role.validation_method == Role.ValidationMethods.PHONE.value:
                if phone is not None:
                    verification_code = str(randint(100000, 999999))
                    message = _('Verification code is  %s for your signup request on PeerBie') % verification_code
                    result = membership_verification_sms(message, phone)
                    member.verification_expires = datetime.utcnow() + timedelta(minutes=15)
                    member.verification_code = verification_code
                    member.save()
                    member.delete_from_cache()
                    member.user.profile.delete_from_cache()
                    return Response({'status': result['status'],
                                     'verificationCode': '%s' % str(member.verification_code),
                                     'validatePeriod': 15, 'message': result['message']}, status=status.HTTP_200_OK)
                else:
                    raise ErrorBadRequest(_("You need to provide a valid phone number."))
        return Response({'status': 'success', 'message': 'validation method not applicable'},
                        status=status.HTTP_400_BAD_REQUEST)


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
            if (re.search(r'.+@.+\.+', email)):
                return (re.findall(r'.+@(.+\..+)', email))[0] if re.findall(r'.+@(.+\..+)', email) else False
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

        result = {'requests': None}
        network_type = request.GET.get('type', '')
        request_type = RequestType.objects.get_or_create(slug='network-request')[0]
        search_query = query = request.GET.get('query', '')
        country = self.user.profile.country
        type_resp = CONFIGURATIONS.get(network_type, None)
        search_sub_type = False
        network = None
        filter_conditions = []

        sub_type_resp = {}
        if type_resp is None:
            channel_type = network_type.upper()
            search_sub_type = True
            for item in CONFIGURATIONS:
                for k, j in CONFIGURATIONS[item].items():
                    if k == 'sub_type':
                        for sub_type in j:
                            if sub_type == channel_type:
                                network_type = item
                                sub_type_resp = j[sub_type]
                                type_resp = CONFIGURATIONS[item]
        if not country:
            raise ErrorBadRequest(_('User must have a country enabled'))
        if type_resp['volunteer'] in country.get_network_service and \
                country.get_network_service[type_resp['volunteer']]:
            type_resp['discovery'] = 'List'
        if not network_type:
            raise ErrorBadRequest(_('Please specify a network type.'))
        if type_resp['discovery'] == 'Search' and not query:
            raise ErrorBadRequest(_('You must provide a query.'))

        qs = Network.objects.filter(verified=True, network_type=type_resp['value'], state=Network.States.Active.value)
        if search_sub_type:
            qs = Network.objects.filter(
                verified=True, sub_type=sub_type_resp['value'],
                network_type=type_resp['value'],
                state=Network.States.Active.value)

        if '@' in query:
            search_query = query.split('@')[1].split('.')[0]
        if urlparse(query).netloc:
            uris = urlparse(query).netloc.split('.')
            if len(uris) > 2:
                search_query = uris[1]
            else:
                search_query = uris[0]
        if '.' in search_query:
            search_query = search_query.split('.')[0]

        if not search_sub_type and sub_type_resp:
            filter_conditions.append(Q(sub_type=sub_type_resp['value']))
        if country:
            filter_conditions.append(Q(country__isnull=True) | Q(country=country))
            if not query and type_resp['volunteer'] in country.get_network_service and\
                    country.get_network_service[type_resp['volunteer']]:
                filter_conditions.append(Q(volunteer_network=True))
        qs = qs.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else qs
        qs = qs.fulltext(search_query)
        # serializer = NetworkSerializer(qs, network=self.network, user=self.user, many=True)
        result['objects'] = NetworkSerializer(qs, user=self.user, many=True).data
        if not qs.exists():
            if country.get_network_permission(network_type) == Country.NetworkPermissions.Disabled.value:
                return Response(result)
            if country.get_network_permission(network_type) == Country.NetworkPermissions.Enabled.value:
                verified = True
            elif country.get_network_permission(network_type) == Country.NetworkPermissions.Restricted.value:
                verified = False
            if not search_sub_type and type_resp['target'] == 'CompanySearch':
                # address = city = state = None
                domain_details = None
                if not query:
                    raise ErrorBadRequest(_('You must provide a email.'))
                if '@' in query:
                    domain, valid_email = self.check_and_validate_email(query)
                else:
                    domain = query
                    if not len(query.split('.')) >= 1:
                        domain = domain + '.com'
                try:
                    domain_details = whois.whois(domain)
                except:
                    result['search_query'] = search_query
                    return Response(result)
                if domain_details:

                    # content_country = domain_details.get('country', None)
                    # if content_country:
                    #     try:
                    #         content_country = Country.objects.get(code=content_country)
                    #     except:
                    #         content_country = None
                    # if content_country:
                    #     state = State.objects.filter(
                    #         country=content_country, name=domain_details.get('state', None)).first()
                    #     if state:
                    #         city = City.objects.filter(
                    #             state=state, country=content_country, name=domain_details.get('city', None)).first()
                    #         address = domain_details.get('address', None)
                    #         zipcode = domain_details.get('zipcode', None)
                    #         zipcode = Postcode.objects.filter(code=zipcode, country=content_country).first()
                    #         if city and address and zipcode:
                    #             address = Address(street1=address, city=city, postcode=zipcode.code)
                    #             address.source = GeoDataSource.objects.get(code='geonames')
                    #             address.save()
                    #         else:
                    #             address = None

                    name = domain_details.get('org', None)
                    name = name if name not in ['N/A', None] else domain_details.get('domain_name', domain)
                    if isinstance(name, list):
                        name = name[0]
                    name = name.split('.')[0] if name else None
                    if name:
                        form = NetworkCreateForm({'admin': self.user.id,
                                                  'networkType': CONFIGURATIONS[network_type]['value'],
                                                  'name': name,
                                                  'state': 1,
                                                  'verify': 'on' if verified else 'off'})

                        if form.is_valid():
                            network = form.save()
                            network.network_type = int(network.network_type)
                            network.validation_value = 'http://' + domain.lower()
                            # network.country = content_country
                            # network.address = address if address else None
                            # network.city = city if city else None
                            if not network.name_en and network.name_tr:
                                network.name = network.name_tr
                            network.verified = verified

                            try:
                                image_url = 'http://logo.clearbit.com/:%s' % network.validation_value
                                image = Upload.create_from_url(image_url, self.user)
                                network.logo = image
                            except:
                                pass
                            network.save()
                            network.share_url = generate_branch_io_share_url(network)
                            network.save()
                            form.save_m2m_relations(network)
                            if verified:
                                if self.user.is_authenticated:
                                    resp = NetworkSerializer(
                                        instance=network, user=self.user).data
                                    result['objects'] = [resp]
                            else:
                                content_request = Request.objects.filter(
                                    content_type=ContentType.objects.get_for_model(network),
                                    content_uid=network.pk, state=Request.States.ACTIVE.value).first()
                                if not content_request:
                                    content_request = Request.create(network, request_type)
                                    inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                                    network.create_inappnotifications(inappnotification_type, user=self.user)
                                    result['requests'] = RequestSerializer(
                                        instance=content_request, network=self.network,
                                        user=self.user, many=True).data if content_request else {}

            elif not search_sub_type and type_resp['target'] == 'GoogleSearch':
                url = "https://maps.googleapis.com/maps/api/place/textsearch/json?query=%s&key=%s&types=school" %\
                    (query, api_key)
                resp = requests.get(url).json()
                if 'results' in resp and len(resp['results']):
                    city = None
                    address = None
                    resp = resp['results'][0]
                    try:
                        lat = resp['geometry']['location']['lat']
                        lon = resp['geometry']['location']['lng']
                    except:
                        lat, lon = 0, 0
                    if lat and lon:
                        point = Point(lon, lat)
                        if City.objects.filter(point__contains=point).exists():
                            city = City.objects.filter(point__contains=point).first()

                    formatted_address = resp['formatted_address']
                    content_country = formatted_address.split(',')[-1].strip()
                    content_country = Country.objects.filter(name=content_country).first()
                    if city:
                        street1 = formatted_address.split(',')[0].strip()
                        street2 = formatted_address.split(',')[1].strip()
                        address = Address(street1=street1, street2=street2, city=city)
                        address.source = GeoDataSource.objects.get(code='geonames')
                        address.save()
                    if Network.objects.filter(name=resp['name'],
                                              network_type=CONFIGURATIONS[network_type]['value']).exists():
                        network = Network.objects.filter(
                            name=resp['name'], network_type=CONFIGURATIONS[network_type]['value']).first()
                        verified = network.verified
                    else:
                        form = NetworkCreateForm({'admin': self.user.id,
                                                  'networkType': CONFIGURATIONS[network_type]['value'],
                                                  'name': resp['name'],
                                                  'state': 1,
                                                  'verify': 'on' if verified else 'off'})

                        if form.is_valid():
                            network = form.save()
                            network.network_type = int(network.network_type)
                            network.validation_value = str(resp['id']).lower()
                            network.country = content_country
                            network.address = address if address else None
                            network.city = city if city else None
                            network.point = point
                            network.verified = verified
                            if 'photos' in resp:
                                photo_reference = resp['photos'][0]['photo_reference']
                                url = "https://maps.googleapis.com/maps/api/place/photo?"
                                params = {
                                    'photoreference': photo_reference,
                                    'sensor': 'false',
                                    'maxheight': 1600,
                                    'maxwidth': 1600,
                                    'key': api_key
                                }
                                url = url + urllib.urlencode(params)
                            try:
                                image_url = 'http://logo.clearbit.com/:%s' % network.validation_value
                                image = Upload.create_from_url(image_url, self.user)
                                network.logo = image
                            except:
                                pass
                            if not network.name_en and network.name_tr:
                                network.name = network.name_tr
                            network.save()
                            network.share_url = generate_branch_io_share_url(network)
                            network.save()
                            form.save_m2m_relations(network)
                    if verified:
                        if self.user.is_authenticated:
                            result['objects'] = [NetworkSerializer(instance=network).data]
                    else:
                        content_request = Request.objects.filter(
                            content_type=ContentType.objects.get_for_model(network),
                            content_uid=network.pk, state=Request.States.ACTIVE.value).first()
                        if not content_request:
                            content_request = Request.create(network, request_type)
                            inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                            network.create_inappnotifications(inappnotification_type, user=self.user)
                        result['requests'] = RequestSerializer(
                            instance=content_request, network=self.network,
                            user=self.user, many=True).data if content_request else {}
            else:
                if sub_type_resp.get('target'):
                    content_type = ContentType.objects.get(model=sub_type_resp.get('target').lower())
                else:
                    content_type = ContentType.objects.get(model=type_resp['target'].lower())
                content_request = None
                content = None
                target = sub_type_resp.get('target') if sub_type_resp else type_resp['target']
                content_types = content_type.model_class().objects.filter(country=country)
                filter_conditions = [Q(name__icontains=query)]
                content_types = content_types.filter(
                    reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else content_types
                if content_types.exists():
                    content = content_types[0]
                    if isinstance(content, Network) and content.verified:
                        result['objects'] = [NetworkSerializer(instance=network).data]
                    elif content.verified and\
                            country.get_network_permission(network_type) == Country.NetworkPermissions.Enabled.value:
                        if getattr(content, 'name', None):
                            name = content.name
                        elif getattr(content, 'website', None):
                            name = content.website
                        else:
                            name = query
                        form = NetworkCreateForm({'admin': self.user.id,
                                                 'networkType': CONFIGURATIONS[network_type]['value'],
                                                  'name': name,
                                                  'state': 1,
                                                  'verify': 'on'})
                        if form.is_valid():
                            network = form.save()
                            network.network_type = int(network.network_type)
                            network.validation_value = getattr(content, 'website', None)
                            network.country = content.country or country
                            network.logo = getattr(content, 'image', None) or getattr(content, 'logo', None)
                            if isinstance(content, City):
                                network.city = content
                                network.geostate = content.state
                            network.save()
                            network.share_url = generate_branch_io_share_url(network)
                            network.save()
                            if not network.name_en and network.name_tr:
                                network.name = network.name_tr
                            form.save_m2m_relations(network)
                            if self.user.is_authenticated:
                                result['objects'] = [NetworkSerializer(instance=network).data]
                    else:
                        if country.get_network_permission(network_type) in [
                                Country.NetworkPermissions.Restricted.value, Country.NetworkPermissions.Enabled.value]:
                            content_request = Request.objects.filter(
                                content_type=ContentType.objects.get_for_model(content),
                                content_uid=content.pk, state=Request.States.ACTIVE.value).first()
                            if not content_request:
                                content_request = Request.create(content, request_type)
                                if isinstance(content, Network):
                                    inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                                    content.create_inappnotifications(inappnotification_type, user=self.user)
                else:
                    if target != 'City' and country.get_network_permission(network_type) in [
                            Country.NetworkPermissions.Restricted.value, Country.NetworkPermissions.Enabled.value]:
                        content = content_type.model_class()()
                        content.name = query
                        if target == 'Network':
                            content.admin = self.user
                            content.name = content.validation_value = query
                        content.country = country
                        content.verified = False
                        content.save()
                        if country.get_network_permission(network_type) == Country.NetworkPermissions.Restricted.value:
                            content_request = Request.objects.filter(
                                content_type=ContentType.objects.get_for_model(content),
                                content_uid=content.pk, state=Request.States.ACTIVE.value).first()
                            if not content_request:
                                content_request = Request.create(content, request_type)
                                if isinstance(content, Network):
                                    inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                                    content.create_inappnotifications(inappnotification_type, user=self.user)
                result['requests'] = RequestSerializer(
                    instance=content_request, network=self.network,
                    user=self.user, many=True).data if content_request else {}
                result['search_query'] = search_query
        return Response(result)


class NetworkLocations(GenericView):
    initial = {'key': 'value'}
    template_name = 'networks_location_add.html'

    @method_decorator(network_edit_required)
    def dispatch(self, request, *args, **kwargs):
        return super(NetworkLocations, self).dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        # from django.http import HttpResponseForbidden
        network_uid = kwargs.get('network_uid')
        network = get_object_or_404(Network, pk=network_uid)
        success = True
        # if network.admin == request.user or request.user.is_staff:
        #     success = True
        return render(request, self.template_name, {'success': success,
                                                    'network': network,
                                                    'venue_ids': list(network.locations.all().values_list(
                                                        'venue_id', flat=True)),
                                                    'venue_list': network.locations.all(),
                                                    'client_id': settings.FOUR_SQ_CLIENT_ID,
                                                    'client_secret': settings.FOUR_SQ_CLIENT_SECRET})

    def post(self, request, *args, **kwargs):
        network_uid = kwargs.get('network_uid')
        network = get_object_or_404(Network, pk=network_uid)
        data = ast.literal_eval(request.POST.get('data'))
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
            elif (request.user == network.admin) or (member and (member.type == Member.Types.Admin.value)):
                network.locations.add(location)
            if request.is_ajax():
                return HttpResponse(json.dumps({'success': True}), content_type="application/json")
        return render(request, self.template_name, {'success': True,
                                                    'network': network,
                                                    'client_id': settings.FOUR_SQ_CLIENT_ID,
                                                    'client_secret': settings.FOUR_SQ_CLIENT_SECRET})

    def delete(self, request, *args, **kwargs):
        network_uid = self.kwargs.get("network_uid")
        received_json_data = json.loads(request.body.decode("utf-8"))
        network = get_object_or_404(Network, pk=network_uid)
        venue_id = received_json_data[0]['venueId']
        network.locations.filter(venue_id=venue_id).delete()
        network.delete_from_cache()
        if request.is_ajax():
                return HttpResponse(json.dumps({'success': True}), content_type="application/json")

        return render(request, self.template_name, {'success': True,
                                                    'network': network,
                                                    'client_id': settings.FOUR_SQ_CLIENT_ID,
                                                    'venue_id': venue_id,
                                                    'client_secret': settings.FOUR_SQ_CLIENT_SECRET})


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
    return user.groups.filter(name__in=['Admin', 'Staff']).exists()


def get_network_report(request):
    """Filter Networks based on given params and return report."""
    success = False
    if not staff_group_check(request.user):
        return JsonResponse({'success': success})

    if request.method == 'GET':
        network_type = request.GET.get('network_type')
        country = request.GET.get('country')
        time_frame = request.GET.get('time_frame')
        if network_type:
            result = []
            qs = Network.objects.filter(
                network_type=network_type, state=Network.States.Active.value, verified=True)
            if country and country != 'all':
                qs = qs.filter(country_id=country)
            for network in qs:
                member_qs = Member.objects.filter(network=network)
                new_member_qs = Member.objects.filter(network=network)
                sign_in_qs = Member.objects.filter(network=network)
                post_qs = Post.objects.filter(network=network, type=Post.Types.POST.value)
                buy_sell_qs = Post.objects.filter(network=network, type=Post.Types.OFFER.value)
                event_qs = Post.objects.filter(network=network, type=Post.Types.EVENT.value)
                comment_qs = Comment.objects.filter(content_uid__in=post_qs.values_list('pk'))
                likes_qs = Like.objects.filter(
                    Q(content_uid__in=post_qs.values_list('pk')) | Q(content_uid__in=comment_qs.values_list('pk')))
                todo_qs = ToDo.objects.filter(network=network)
                issue_qs = Issue.objects.filter(network=network)
                date_filter = None
                date_filter, end_time_filter = get_time_filter(time_frame)
                if date_filter:
                    # member_qs = member_qs.filter(joined__gte=date_filter)
                    new_member_qs = new_member_qs.filter(joined__gte=date_filter, joined__lte=end_time_filter)
                    # sign_in_qs = sign_in_qs.filter(network=network).filter(
                    #     posts_last_seen__gte=date_filter, posts_last_seen__lte=end_time_filter)
                    sign_in_qs = sign_in_qs.filter(network=network).filter(user__last_login__gte=date_filter)
                    post_qs = post_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    buy_sell_qs = buy_sell_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    event_qs = event_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    likes_qs = likes_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    comment_qs = comment_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    todo_qs = todo_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                    issue_qs = issue_qs.filter(created__gte=date_filter, created__lte=end_time_filter)
                result.append({
                    'name': network.name,
                    'members': member_qs.count(),
                    'new_members': new_member_qs.count(),
                    'sign_in': sign_in_qs.count(),
                    'posts': post_qs.count(),
                    'comments': comment_qs.count(),
                    'likes': likes_qs.count(),
                    'buy_sell': buy_sell_qs.count(),
                    'events': event_qs.count(),
                    'issues': issue_qs.count(),
                    'todo': todo_qs.count()
                })
            success = True
            return JsonResponse({'success': success, 'result': result})

        return JsonResponse({'success': success})


class NetworksReportView(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = 'reports.html'

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworksReportView, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworksReportView, self).get_context_data(**kwargs)
        network_types = [(settings.CONFIGURATIONS[i]['value'], i.title())for i in settings.CONFIGURATIONS.keys()]
        countries = Country.objects.all().values('name', 'code', 'pk')

        context.update({
            'network_types': network_types,
            'countries': countries,
            'time_frame_choices': TIMEFRAMECHOICES,
        })
        return context


class UniversityInvitesReport(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = 'university_stats.html'

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(UniversityInvitesReport, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(UniversityInvitesReport, self).get_context_data(**kwargs)
        network_type_university = 1
        universities = Network.objects.filter(
            network_type=network_type_university, state=Network.States.Active.value, verified=True).values('name', 'pk')
        context.update({
            'universities': universities,

            # 'invites': invites,
        })
        return context


def get_user_network_engagement_report(request):
    """Filter Networks based on given params and return report."""
    if not staff_group_check(request.user):
        return JsonResponse({'success': False})
    if request.method == 'GET':
        network_uid = request.GET.get('network_uid')
        network = Network.objects.get(uid=network_uid)
        d = datetime(day=16, month=10, year=2018)
        context = {}
        invites = []
        success = False
        user_data = {}
        for i in Invite.objects.filter(created__gte=d).values('invited_user', 'user', 'context_id').annotate(
                dcount=Count('invited_user')).order_by('-dcount'):
            invites.append(
                {
                    'invited_user': User.objects.get(id=i['invited_user']).profile.get_full_name,
                    'user': User.objects.get(id=i['user']).profile.get_full_name if i['user'] else None,
                    'network': getattr(Network.objects.filter(uid=network_uid).first(), 'name', ''),
                    'count': i['dcount']
                }
            )

        for post in network.posts_network.filter(
                created__gte=d).values('author', 'type').annotate(dcount=Count('author')).order_by('-dcount'):
            author = User.objects.get(id=post['author'])
            post_type = Post.Types.to_slug(post['type'])
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1

                user_data[author]['count'] += post['dcount']
            else:
                user_data[author] = {post_type: post['dcount'],
                                     'user': author.profile.get_full_name, 'count': post['dcount']}

        for folder in network.folders.filter(
                created__gte=d).values('name', 'user').annotate(dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=folder['user'])
            post_type = 'collection'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += folder['dcount']

            else:
                user_data[author] = {post_type: folder['dcount'],
                                     'user': author.profile.get_full_name, 'count': folder['dcount']}

        for channel in Channel.objects.filter(network=network).filter(
                created__gte=d).values('network', 'moderator').annotate(
                dcount=Count('moderator')).order_by('-dcount'):
            author = User.objects.get(id=channel['moderator'])
            post_type = 'channel'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += channel['dcount']

            else:
                user_data[author] = {post_type: channel['dcount'], 'user': author.profile.get_full_name,
                                     'count': channel['dcount']}

        for like in Like.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=d).values_list('uid', flat=True)).values('user', 'content_uid').annotate(
                dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=like['user'])
            post_type = 'like'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += like['dcount']

            else:
                user_data[author] = {post_type: like['dcount'],
                                     'user': author.profile.get_full_name, 'count': like['dcount']}

        for comment in Comment.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=d).values_list('uid', flat=True)).values('user', 'content_uid').annotate(
                dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=comment['user'])
            post_type = 'comment'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += comment['dcount']

            else:
                user_data[author] = {post_type: comment['dcount'],
                                     'user': author.profile.get_full_name, 'count': comment['dcount']}
        for todo in ToDo.objects.filter(
                network=network,
                created__gte=d).values('assignee', 'type').annotate(
                dcount=Count('assignee')).order_by('-dcount'):
            author = User.objects.filter(id=todo['assignee']).first()
            if not author:
                continue
            post_type = 'todo'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += todo['dcount']
            else:
                user_data[author] = {post_type: todo['dcount'],
                                     'user': author.profile.get_full_name, 'count': todo['dcount']}
        for issue in Issue.objects.filter(
                network=network,
                created__gte=d).values('assignee', 'type').annotate(
                dcount=Count('assignee')).order_by('-dcount'):
            author = User.objects.filter(id=issue['assignee']).first()
            if not author:
                continue
            post_type = 'issue'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += issue['dcount']
            else:
                user_data[author] = {post_type: issue['dcount'],
                                     'user': author.profile.get_full_name, 'count': issue['dcount']}
        context.update({
            'invites': list(invites),
            'stats': list(user_data.values())
        })

        success = True
        return JsonResponse({'success': success, 'result': context})

    return JsonResponse({'success': False})


class NetworkReferalReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = 'referals.html'

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworkReferalReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworkReferalReports, self).get_context_data(**kwargs)
        network_types = [(settings.CONFIGURATIONS[i]['value'], i.title())for i in settings.CONFIGURATIONS.keys()]
        countries = Country.objects.all().values('name', 'code', 'pk')

        context.update({
            'network_types': network_types,
            'countries': countries,
            'time_frame_choices': TIMEFRAMECHOICES,
        })

        return context


# @method_decorator(staff_group_check)
def get_networks_for_type(request):
    """Filter Networks based on given params and return report."""
    success = False
    if not staff_group_check(request.user):
        return JsonResponse({'success': success})
    if request.method == 'GET':
        network_type = request.GET.get('network_type')
        country = request.GET.get('country')
        qs = Network.objects.filter(state=Network.States.Active.value, verified=True).order_by('name')
        if not country == 'all':
            qs = qs.filter(country_id=country)
        if not network_type == 'all':
            qs = qs.filter(network_type=network_type)
        if qs.exists():
            success = True
            result = list(qs.values('uid', 'name'))
            return JsonResponse({'success': success, 'result': result})
        return JsonResponse({'success': success})


def get_network_referrals(request):
    """Referals report."""

    if not staff_group_check(request.user):
        return JsonResponse({'success': False})
    time_frame = request.GET.get('time_frame')
    network_uid = request.GET.get('network_uid')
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
        network = i.network.uid if i.network else ''
        user_networks = '{0}{1}'.format(i.invited_user.pk, str(network))
        if not data.get(user_networks):
            data[user_networks] = {}
            data[user_networks] = {
                'invited_user': i.invited_user.profile.get_full_name,
                'accepted': 1 if i.user else 0,
                'count': 1,
                'network': i.network.name if i.network else '',
            }
        else:
            current = data.get(user_networks)
            accepted = current['accepted']
            accepted = accepted + 1 if i.user else accepted
            count = current['count'] + 1
            network_name = current['network']
            data[user_networks] = {
                'invited_user': i.invited_user.profile.get_full_name,
                'count': count,
                'accepted': accepted,
                'network': network_name
            }
    invites = data.values()
    return JsonResponse({'invites': list(invites)})


class NetworkEngagementsReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = 'engagement_reports.html'

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(NetworkEngagementsReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(NetworkEngagementsReports, self).get_context_data(**kwargs)
        network_types = [(settings.CONFIGURATIONS[i]['value'], i.title())for i in settings.CONFIGURATIONS.keys()]
        countries = Country.objects.all().values('name', 'code', 'pk')

        context.update({
            'network_types': network_types,
            'countries': countries,
            'time_frame_choices': TIMEFRAMECHOICES,
        })

        return context


def get_engagements_for_network(request):
    """Engagement report."""

    if not staff_group_check(request.user):
        return JsonResponse({'success': False})
    time_frame = request.GET.get('time_frame')
    network_uid = request.GET.get('network_uid')
    date_filter, end_time_filter = get_time_filter(time_frame)
    context = {}
    invites = []
    success = False
    user_data = {}
    network = Network.objects.filter(uid=network_uid).first()
    if network:
        for post in network.posts_network.filter(
                created__gte=date_filter, created__lte=end_time_filter).values('author', 'type').annotate(
                dcount=Count('author')).order_by('-dcount'):
            author = User.objects.get(id=post['author'])
            # post_type = Post.Types.to_slug(post['type'])
            post_type = Post.Types.to_slug(post['type'])
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += post['dcount']
            else:
                user_data[author] = {post_type: post['dcount'],
                                     'user': author.profile.get_full_name, 'count': post['dcount']}

        for folder in network.folders.filter(
                created__gte=date_filter, created__lte=end_time_filter).values('name', 'user').annotate(
                dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=folder['user'])
            post_type = 'collection'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += folder['dcount']

            else:
                user_data[author] = {post_type: folder['dcount'],
                                     'user': author.profile.get_full_name, 'count': folder['dcount']}

        for channel in Channel.objects.filter(network=network).filter(
            created__gte=date_filter, created__lte=end_time_filter).values('network', 'moderator').annotate(
                dcount=Count('moderator')).order_by('-dcount'):
            author = User.objects.get(id=channel['moderator'])
            post_type = 'channel'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += channel['dcount']

            else:
                user_data[author] = {post_type: channel['dcount'],
                                     'user': author.profile.get_full_name, 'count': channel['dcount']}

        for like in Like.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=date_filter, created__lte=end_time_filter).values_list('uid', flat=True)).values(
                        'user', 'content_uid').annotate(
                dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=like['user'])
            post_type = 'like'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += like['dcount']

            else:
                user_data[author] = {post_type: like['dcount'],
                                     'user': author.profile.get_full_name, 'count': like['dcount']}

        for comment in Comment.objects.filter(
                content_uid__in=network.posts_network.filter(
                    created__gte=date_filter, created__lte=end_time_filter).values_list('uid', flat=True)).values(
                        'user', 'content_uid').annotate(
                dcount=Count('user')).order_by('-dcount'):
            author = User.objects.get(id=comment['user'])
            post_type = 'comment'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += comment['dcount']

            else:
                user_data[author] = {post_type: comment['dcount'],
                                     'user': author.profile.get_full_name, 'count': comment['dcount']}
        for todo in ToDo.objects.filter(
                network=network,
                created__gte=date_filter, created__lte=end_time_filter).values('assignee', 'type').annotate(
                dcount=Count('assignee')).order_by('-dcount'):
            author = User.objects.filter(id=todo['assignee']).first()
            if not author:
                continue
            post_type = 'todo'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += todo['dcount']
            else:
                user_data[author] = {post_type: todo['dcount'],
                                     'user': author.profile.get_full_name, 'count': todo['dcount']}
        for issue in Issue.objects.filter(
                network=network,
                created__gte=date_filter, created__lte=end_time_filter).values('assignee', 'type').annotate(
                dcount=Count('assignee')).order_by('-dcount'):
            author = User.objects.filter(id=issue['assignee']).first()
            if not author:
                continue
            post_type = 'issue'
            if author in user_data:
                user_data[author][post_type] = user_data[author][post_type] + 1 if post_type in user_data[author] else 1
                user_data[author]['count'] += issue['dcount']
            else:
                user_data[author] = {post_type: issue['dcount'],
                                     'user': author.profile.get_full_name, 'count': issue['dcount']}
        context.update({
            'invites': list(invites),
            'stats': list(user_data.values())
        })

        success = True
        return JsonResponse({'success': success, 'result': context})

    return JsonResponse({'success': success})


class UserReports(TemplateView):
    """Docstring for NetworksReportView."""

    template_name = 'user_report.html'

    @method_decorator(user_passes_test(staff_group_check))
    def dispatch(self, request, *args, **kwargs):
        """Override get dispatch."""
        return super(UserReports, self).dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Override get context data."""
        context = super(UserReports, self).get_context_data(**kwargs)
        context.update({
            'time_frame_choices': TIMEFRAMECHOICES,
        })

        return context


def get_user_details(request):
    """Engagement report."""
    if not staff_group_check(request.user):
        return JsonResponse({'success': False})
    query = request.GET.get('query')
    users = User.objects.filter(
        Q(username__icontains=query) |
        Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(email__icontains=query))
    data = []
    for user in users:
        memberships = Member.objects.filter(user=user)
        data.append({
            'uid': user.id,
            'name': user.profile.get_full_name,
            'username': user.username,
            'city': user.profile.city.name if user.profile.city else '',
            'country': user.profile.country.name if user.profile.country else '',
            'sex': user.profile.gender,
            'email': user.email,
            'sex': user.profile.gender,
            'last_sign': user.last_login.strftime("%d %B %Y, %H:%M:%S %p") if user.last_login else None,
            'joined': user.date_joined.strftime("%d %B %Y, %H:%M:%S %p"),
            'membership': memberships.count()
        })

    return JsonResponse({'data': data})


def get_user_membership_engagement_details(request):
    """Engagement report."""
    if not staff_group_check(request.user):
        return JsonResponse({'success': False})

    time_frame = request.GET.get('time_frame')
    user_id = request.GET.get('user_id')
    date_filter, end_time_filter = get_time_filter(time_frame)
    user_data = {}
    memberships = Member.objects.filter(user__id=user_id)

    for member in memberships.select_related('network'):
        network = member.network
        network_posts = network.posts_network.filter(
            created__gte=date_filter, created__lte=end_time_filter, author=member.user)
        for post_type_id, post_type_name in Post.Types.as_user_friendly():
            posts_count = network_posts.filter(type=post_type_id).count()
            post_type = post_type_name.lower()

            if member in user_data:
                user_data[member][post_type] = user_data[member][post_type] + posts_count \
                    if post_type in user_data[member] else posts_count
                user_data[member]['count'] += posts_count
            else:
                user_data[member] = {post_type: posts_count,
                                     'user': get_user_full_name(member.user), 'count': posts_count}

        folder_count = network.folders.filter(
            created__gte=date_filter, created__lte=end_time_filter, user=member.user).count()
        post_type = 'collection'
        if member in user_data:
            user_data[member][post_type] = user_data[member][post_type] +\
                folder_count if post_type in user_data[member] else folder_count
            user_data[member]['count'] += folder_count

        else:
            user_data[member] = {post_type: folder_count,
                                 'user': member.user.profile.get_full_name, 'count': folder_count}

        moderated_channel_count = Channel.objects.filter(
            network=network, created__gte=date_filter, created__lte=end_time_filter, moderator=member.user).count()

        if member in user_data:
            user_data[member]['channel'] = user_data[member]['channel'] +\
                moderated_channel_count if 'channel' in user_data[member] else moderated_channel_count
            user_data[member]['count'] += moderated_channel_count

        else:
            user_data[member] = {'channel': moderated_channel_count,
                                 'user': get_user_full_name(member.user), 'count': moderated_channel_count}
        joined_channel_count = ChannelMember.objects.filter(
            member=member,
            created__gte=date_filter, created__lte=end_time_filter).count()

        if member in user_data:
            user_data[member]['member_channel'] = user_data[member]['member_channel'] +\
                joined_channel_count if 'member_channel' in user_data[member] else joined_channel_count
            user_data[member]['count'] += joined_channel_count

        else:
            user_data[member] = {'member_channel': moderated_channel_count,
                                 'user': get_user_full_name(member.user), 'count': moderated_channel_count}
        posts_uid = network.posts_network.filter(
            created__gte=date_filter, created__lte=end_time_filter).values_list('uid', flat=True)
        comments_uid = Comment.objects.filter(
            content_uid__in=posts_uid).values_list('uid', flat=True)
        like_counted_tobe_list = list(posts_uid) + list(comments_uid)
        like_count = Like.objects.filter(
            user=member.user,
            content_uid__in=like_counted_tobe_list).count()
        if member in user_data:
            user_data[member]['like'] = user_data[member]['like'] +\
                like_count if 'like' in user_data[member] else like_count
            user_data[member]['count'] += like_count

        else:
            user_data[member] = {'like': like_count, 'user': get_user_full_name(member.user), 'count': like_count}

        comment_count = Comment.objects.filter(
            user=member.user,
            content_uid__in=network.posts_network.filter(
                created__gte=date_filter, created__lte=end_time_filter).values_list('uid', flat=True)).count()
        if member in user_data:
            user_data[member]['comment'] = user_data[member]['comment'] +\
                comment_count if 'comment' in user_data[member] else comment_count
            user_data[member]['count'] += comment_count

        else:
            user_data[member] = {'comment': comment_count,
                                 'user': get_user_full_name(member.user), 'count': comment_count}
        network_role_data = {
            'network': member.network.name,
            'role': member.member_role.role.name if member.member_role else ''
        }
        if user_data.get(member):
            user_data.get(member).update(network_role_data)
        else:
            user_data[member] = network_role_data

    return JsonResponse({'stats': list(user_data.values())})


class SubscriptionTemplateListViewBase(BaseView):
    # Lists all network departments.

    serializer_class = SubscriptionTemplateSerializer

    def get(self, request, network_uid):
        try:
            network = get_object_or_404(Network, pk=network_uid)
            queryset = network.membership_levels.all().order_by('name')
            query = self.request.GET.get('query', None)
            if query is None:
                resp = {'meta': {'total_count': queryset.count()},
                        'objects': [obj.summarized for obj in queryset]}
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
    serializer_class = UserNetworkNotificationSettingSerializer

    def get(self, request, network_uid):
        """Returns a list of networks associated with a account"""

        params = request.GET

        network = get_object_or_404(Network, pk=network_uid)

        queryset = UserNetworkNotificationSetting.objects.filter(network=network, user=self.user)
        query = params.get('query', '')
        if query:
            queryset = queryset.fulltext(query)

        return self.paginate(queryset)

    def post(self, request, network_uid):

        # user_agent = request.META.get('HTTP_USER_AGENT', '')
        network = get_object_or_404(Network, pk=network_uid)
        mute = UserNetworkNotificationSetting.objects.get_or_create(network=network, user=self.user)[0]
        mute_period = self.data.get('mute_period')
        if mute_period:
            mute.mute_period = UserNetworkNotificationSetting.MutePeriod.from_slug(mute_period)
        notification_type = self.data.get('notification_type')
        if notification_type:
            mute.notification_type = UserNetworkNotificationSetting.NotificationType.from_slug(notification_type)
        mute.mute_from = datetime.utcnow()
        mute.save()
        network.delete_from_cache()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class NetworkMuteDetailView(BaseView):
    """
    Lists all the networks.

    url: alpha/networks/<network_uid>/mute/<mute_uid>/

    """

    serializer_class = UserNetworkNotificationSettingSerializer

    def get(self, request, network_uid, mute_uid):
        """Returns a list of networks associated with a account"""

        network = get_object_or_404(Network, pk=network_uid)
        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        if mute.user != self.user and not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, network_uid, mute_uid):

        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        network = get_object_or_404(Network, pk=network_uid)
        if mute.user != self.user and not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        mute_period = self.data.get('mute_period')
        if mute_period:
            mute.mute_period = UserNetworkNotificationSetting.MutePeriod.from_slug(mute_period)
        notification_type = self.data.get('notification_type')
        if notification_type:
            mute.notification_type = UserNetworkNotificationSetting.NotificationType.from_slug(notification_type)
        mute.mute_from = datetime.utcnow()
        mute.save()
        network.delete_from_cache()
        serializer = UserNetworkNotificationSettingSerializer(
            instance=mute, network=self.network, user=self.user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, network_uid, mute_uid):
        network = get_object_or_404(Network, pk=network_uid)
        mute = get_object_or_404(UserNetworkNotificationSetting, pk=mute_uid)
        if mute.user != self.user and not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        mute.delete()
        network.delete_from_cache()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UsersForNetworkView(BaseView):

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        member = Member.objects.filter(user=self.user, network=network).first()
        query = request.GET.get('query', None)
        if query:
            queryset = Member.objects.filter(network=network,
                                             state=Member.States.Active.value).filter(
                Q(user__username__icontains=query) | Q(user__first_name__icontains=query) |
                Q(user__last_name__icontains=query))
        else:
            queryset = Member.objects.filter(network=network, state=Member.States.Active.value)
        if member.role and member.role.slug == 'external':
            channel_uids = ChannelMember.objects.filter(
                member=member).values_list('channel_id', flat=True)
            member_uids = ChannelMember.objects.filter(
                channel_id__in=channel_uids).values_list('member_id', flat=True)
            queryset = queryset.filter(
                uid__in=member_uids, member_role__role__slug='external')
        else:
            queryset = queryset.exclude(member_role__role__slug='external')

        channel = request.GET.get('channel', None)
        if channel:
            if Channel.objects.filter(uid=channel).first():
                member_uids = ChannelMember.objects.filter(channel_id=channel).values_list('member_id', flat=True)
                queryset = queryset.filter(uid__in=member_uids)
            else:
                raise ErrorBadRequest(_("Please provide a valid channel"))
        if request.GET.get('custom_privacy'):
            custom_privacy = ast.literal_eval(request.GET['custom_privacy'].strip())
            queryset = queryset.filter(user_id__in=custom_privacy)
        if request.GET.get('content_privacy'):
            content_privacy = ast.literal_eval(request.GET['content_privacy'].strip())
            queryset = queryset.filter(role_details__contains=custom_privacy)
        return self.paginate(queryset)


class ActiveMembersListView(BaseView):
    """docstring for ActiveMembersListView"""

    serializer_class = MemberBaseSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        post = None
        all_users = request.GET.get('all', None)
        post_uid = request.GET.get('post', None)
        if post_uid and not Post.objects.filter(network=network, uid=post_uid).exists():
            raise ErrorBadRequest('Invalid Post')
        else:
            post = Post.objects.filter(uid=post_uid).first()
        if all_users:
            active_users = UserActivityLog.objects.filter(
                network=network,
                post=post,
                start_time__date=datetime.now().date()).values_list('user', flat=True)
        else:
            active_users = UserActivityLog.objects.filter(
                end_time__isnull=True,
                network=network,
                post=post,
                start_time__date=datetime.now().date()).values_list('user', flat=True)
        queryset = Member.objects.filter(network=network, user__in=active_users)
        return self.paginate(queryset)

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        else:
            member = Member.objects.filter(user=self.user, network=network).first()

        data = self.data.get('data')
        end_time = None
        if not data:
            raise ErrorBadRequest('Invalid request')
        data = ast.literal_eval(data)
        if not data:
            if UserActivityLog.objects.filter(
                    network=network,
                    post=None,
                    end_time__isnull=True, start_time__date=datetime.now().date(),
                    user=self.user).exists():
                user_log = UserActivityLog.objects.filter(
                    network=network,
                    post=None,
                    end_time__isnull=True, start_time__date=datetime.now().date(),
                    user=self.user).first()
            else:
                user_log = UserActivityLog(
                    post=None,
                    network=network, user=self.user)
                user_log.start_time = datetime.now()
                user_log.save()
            if self.data.get('end'):
                user_log.end_time = datetime.now()
                end_time = user_log.end_time
                user_log.save()

        for item in data:
            if ToDoList.objects.filter(uid=item).exists():
                post = None
                todolist = ToDoList.objects.get(uid=item)
                if todolist.repeat_cycle == ToDoList.RepeatCycles.DAILY.value:
                    if Post.objects.filter(folder=todolist, created__date=date.today()).exists():
                        post = Post.objects.filter(folder=todolist, created__date=date.today()).first()
                elif todolist.repeat_cycle == ToDoList.RepeatCycles.WEEKLY.value:
                    today = date.today()
                    weekday = today.weekday()
                    start_delta = timedelta(days=weekday)
                    start_of_week = today - start_delta
                    if Post.objects.filter(
                        folder=todolist,
                            created__date__range=[start_of_week, today]).exists():
                        post = Post.objects.filter(
                            folder=todolist,
                            created__date__range=[start_of_week, today]).first()
                elif todolist.repeat_cycle == ToDoList.RepeatCycles.MONTHLY.value:
                    today = date.today()
                    start_of_month = today - timedelta(days=today.day - 1)
                    if Post.objects.filter(
                        folder=todolist,
                            created__date__range=[start_of_month, today]).exists():
                        post = Post.objects.filter(
                            folder=todolist,
                            created__date__range=[start_of_month, today]).first()
                else:
                    post = Post.objects.filter(folder=todolist).first()
                if not post:
                    post = Post.create_todolist_post(todolist)

                if UserActivityLog.objects.filter(
                        network=network,
                        post=post,
                        end_time__isnull=True, start_time__date=datetime.now().date(),
                        user=self.user).exists():
                    user_log = UserActivityLog.objects.filter(
                        network=network,
                        post=post,
                        end_time__isnull=True, start_time__date=datetime.now().date(),
                        user=self.user).first()
                else:
                    user_log = UserActivityLog(
                        post=post,
                        network=network, user=self.user)
                    user_log.start_time = datetime.now()
                    user_log.save()
                if self.data.get('end'):
                    user_log.end_time = datetime.now()
                    end_time = user_log.end_time
                    user_log.save()
                todos_uid = [str(uid) for uid in data[item]]
                if not self.data.get('end'):
                    comment_text = _("Good Morning! My todays tasks are:")
                else:
                    time_diff = end_time - user_log.start_time

                    total_hours = time_diff.seconds // 3600
                    total_minutes = (time_diff.seconds // 60) % 60
                    total_time = "%s.%s" % (total_hours, total_minutes)
                    comment_text = \
                        _("Good Bye! I worked for %(total_time)s hours today and I have completed following tasks:") \
                        % {'total_time': total_time}
                for todo in ToDo.objects.filter(uid__in=todos_uid):
                    if self.data.get('end'):
                        if todo.status != ToDo.Status.CLOSED.value:
                            todo.status = ToDo.Status.CLOSED.value
                            todo.closed_date = datetime.now()
                            todo.save()
                            slug = 'closed-todo'
                            validate_assign_reward.delay(
                                instance_id=todo.uid, instance_type='Issue', slug=slug,
                                user_id=todo.user_id, network_id=network.uid)

                    else:
                        if not user_log.tasks_uids:
                            user_log.tasks_uids = []
                        user_log.tasks_uids.append(str(todo.uid))
                        user_log.save()
                    comment_text += "\n • %s" % todo.title
                comment = Comment(
                    text=comment_text, user=self.user, network=network,
                    content=post,
                    post=post)
                member_id = member.uid if member else None
                comment.save()
                validate_assign_reward.delay(instance_id=comment.uid, instance_type='Comment',
                                             slug='start-end-day', member_id=member_id, user_id=self.user.id,
                                             network_id=network.uid)

            else:
                raise ErrorBadRequest('Invalid todolist uid %s' % item)

        serializer = MemberBaseSerializer(
            instance=member, network=network, user=self.user)
        response = serializer.data
        if end_time:
            response['total_hours'] = (end_time - user_log.start_time).total_seconds() // 3600
        return Response(response, status=status.HTTP_200_OK)


class MemberRewardsView(BaseView):
    """docstring for MemberRewardsView"""

    serializer_class = NetworkRewardSerializer

    def custom_paginate(self, queryset):
        """Paginator for all views."""
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, network=self.network,
                user=self.user, request_data=self.request.GET)
            d = serializer.data
            return self.get_paginated_response(d)
        else:
            serializer = self.serializer_class(
                queryset, many=True, network=self.network,
                user=self.user, request_data=self.request.GET)
        return Response(serializer.data)

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()

        queryset = Member.objects.filter(
            network=network, state=Member.States.Active.value).exclude(
            member_role__role__slug='external')
        # return self.paginate(queryset)

        serializer = NetworkRewardSerializer(
            queryset, many=True, network=network,
            request_data=request.GET,
            user=self.user
        )
        serializer_data = sorted(
            serializer.data, key=lambda k: k['current_rank'])
        data = {
            "count": len(serializer_data),
            "next": None,
            "previous": None,
            "offset": 0,
            "objects": serializer_data
        }
        return Response(data)


class UserStartDayTasks(BaseView):
    """docstring for MemberRewardsView"""

    serializer_class = ToDoSerializer

    def get(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        if not Member.objects.filter(user=self.user, network=network).exists():
            raise ErrorPermissions()
        tasks_uids = []
        for user_log in UserActivityLog.objects.filter(
                network=network,
                end_time__isnull=True, start_time__date=datetime.now().date(),
                user=self.user):
            if user_log.tasks_uids:
                tasks_uids.extend(user_log.tasks_uids)
        if not tasks_uids:
            raise ErrorBadRequest('User has not started day')
        queryset = ToDo.objects.filter(Q(network=network), Q(user=self.user)).filter(
            Q(assignee=self.user) | Q(assignee__isnull=True))
        queryset = queryset.filter(Q(uid__in=tasks_uids) | Q(closed_date__date=datetime.now().date()))
        return self.paginate(queryset)


class UserItemsCountForDatesListView(BaseView):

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

    def get(self, request, network_uid):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        network = get_object_or_404(Network, pk=network_uid)
        member = Member.objects.filter(network=network, user=self.user).first()
        if not member:
            raise ErrorPermissions()
        from_date, end_date = self.get_dates(request)

        tasks = ToDo.objects.filter(user=self.user, status=Issue.Status.OPEN.value, network=network)
        daily_tasks = tasks.filter(repeat_cycle=Issue.RepeatCycles.DAILY.value,
                                   created__date__range=[from_date, end_date]).annotate(
            date=TruncDay('created')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        one_off_tasks = tasks.filter(repeat_cycle=Issue.RepeatCycles.ONE_OFF.value,
                                     one_off__date__range=[from_date, end_date]).annotate(
            date=TruncDay('one_off')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        monthly_tasks = tasks.filter(repeat_cycle=Issue.RepeatCycles.MONTHLY.value,
                                     open_date__date__range=[from_date, end_date]).annotate(
            date=TruncDay('open_date')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        weekly_tasks = tasks.filter(repeat_cycle=Issue.RepeatCycles.WEEKLY.value,
                                    open_date__date__range=[from_date, end_date]).annotate(
            date=TruncDay('open_date')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        event_uids = RSVP.objects.filter(
            network=network, user=self.user,
            content_type=ContentType.objects.get_for_model(Post)).values_list('content_uid', flat=True)

        queryset = Post.objects.filter(
            network=network, author=self.user) | Post.objects.filter(uid__in=event_uids)

        posts = queryset.filter(
            network=network, author=self.user,
            type__in=[Post.Types.MEETING.value, Post.Types.EVENT.value],
            starts__date__range=[from_date, end_date],
            state=Post.States.ACTIVE.value).annotate(
            date=TruncDay('starts')).values("date").annotate(
            created_count=Count('uid')).order_by("-date")
        tmp_list = []
        for task in daily_tasks:
            task['type'] = ['task']
            tmp_list.append(task)
        daily_tasks = tmp_list
        # for task in one_off_tasks:
        #     task['type'] = ['task']
        #     daily_tasks.append(task)

        extra_lists = []
        for dtask in daily_tasks:
            for otask in one_off_tasks:
                if otask['date'] == dtask['date']:
                    dtask['created_count'] += otask['created_count']
                else:
                    extra_lists.append(
                        {'date': otask['date'], 'created_count': otask['created_count'], 'type': ['task']})

        daily_tasks.extend(extra_lists)
        dates = [i['date'].date() for i in daily_tasks]
        if weekly_tasks:
            for task in weekly_tasks:
                today = task['date'].date()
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
                        daily_tasks.append({'date': week_day, 'created_count': 1, 'type': ['task']})
        if monthly_tasks:
            for task in monthly_tasks:
                today = task['date'].date()
                end_of_month = today + relativedelta(day=1, months=+1, days=-1)
                start_of_month = today + relativedelta(day=1)
                if start_of_month < from_date:
                    start_of_month = from_date
                if end_of_month > end_date:
                    end_of_month = end_date
                for i in range((end_of_month - start_of_month).days):
                    week_day = start_of_month + timedelta(days=i)
                    if week_day not in dates:
                        daily_tasks.append({'date': week_day, 'created_count': 1, 'type': ['task']})
        if posts:
            for post in posts:
                week_day = post['date'].date()
                if week_day not in dates:
                    daily_tasks.append({'date': week_day, 'created_count': 1, 'type': ['post']})
                else:
                    for i in daily_tasks:
                        if i['date'] == week_day:
                            i['type'].append('post')

        return JsonResponse({"data": daily_tasks}, status=200)
