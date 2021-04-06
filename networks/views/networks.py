import ast
# import copy
import json
import re
from functools import reduce

import whois
import requests
# import urllib
import dateutil.parser as dparser

from urllib.parse import urlparse

# from django.db.models.functions import Cast
from rest_framework import generics
# import dateutil.parser as dparser
# from collections import OrderedDict
from datetime import datetime, timedelta, date
from django.db.models.functions.datetime import TruncDay
from dateutil.relativedelta import relativedelta

from django.utils.translation import ugettext as _
from django.utils.decorators import method_decorator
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
from notifications.models import InAppNotificationType, UserNetworkNotificationSetting

# from users.forms import ExternalUserSignupForm
from posts.models import Post
from ..models import Network, Member, ChannelMember, Channel, UserActivityLog
from network_settings.models import NetworkRole
from ..forms import NetworkForm, NetworkCreateForm, LocationForm

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView

from uuid import UUID, uuid4
from ..decorators import network_edit_required

from geo.models import City, Country
#  Address, GeoDataSource
from generic.models import Request, Invite, RequestType, Like, Comment, RSVP
# from events.models import Event
# from offers.models import Offer

from uploads.views.uploads import GalleryListView
# from uploads.models import Upload
from folders.models import Folder, ToDoList
from issues.models import Product, Project, ToDo, Issue

from networks.serializers import NetworkSerializer, MemberBaseSerializer
from network_settings.serializers import SubscriptionTemplateSerializer
from posts.serializers import CategorySerializer
from issues.serializers import ProductSerializer, ProjectSerializer
from notifications.serializers import UserNetworkNotificationSettingSerializer
from generic.serializers import RequestSerializer
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import get_tokens_for_user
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
        name = data.get('name')
        if Network.objects.filter(name=name).exists():
            raise ErrorBadRequest('Network with name %s exists' % name)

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
        # if type_resp is None:
        sub_type = data.get('sub_type', '')
        channel_type = sub_type.upper()
        if network_type and sub_type:
            for k, j in CONFIGURATIONS[network_type].items():
                if k == 'sub_type':
                    for sub_type in j:
                        if sub_type == channel_type:
                            sub_type_resp = j[sub_type]

        data['networkType'] = type_resp['value']
        if sub_type_resp:
            data['subType'] = sub_type_resp['value']
        else:
            data['subType'] = '5.0'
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


class GalleryForNetworkListView(GalleryListView):
    PARENT_CLASS = Network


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
        domain_details = {}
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
            # if country.get_network_permission(network_type) == Country.NetworkPermissions.Enabled.value:
            #     verified = True
            # elif country.get_network_permission(network_type) == Country.NetworkPermissions.Restricted.value:
            #     verified = False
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
                    result['domain_details'] = domain_details
                    return Response(result)
                    # if domain_details:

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

                    # name = domain_details.get('org', None)
                    # name = name if name not in ['N/A', None] else domain_details.get('domain_name', domain)
                    # if isinstance(name, list):
                    #     name = name[0]
                    # name = name.split('.')[0] if name else None
                    # if name:
                    #     form = NetworkCreateForm({'admin': self.user.id,
                    #                               'networkType': CONFIGURATIONS[network_type]['value'],
                    #                               'name': name,
                    #                               'state': 1,
                    #                               'verify': 'on' if verified else 'off'})

                    #     if form.is_valid():
                    #         network = form.save()
                    #         network.network_type = int(network.network_type)
                    #         network.validation_value = 'http://' + domain.lower()
                    #         # network.country = content_country
                    #         # network.address = address if address else None
                    #         # network.city = city if city else None
                    #         if not network.name_en and network.name_tr:
                    #             network.name = network.name_tr
                    #         network.verified = verified

                    #         try:
                    #             image_url = 'http://logo.clearbit.com/:%s' % network.validation_value
                    #             image = Upload.create_from_url(image_url, self.user)
                    #             network.logo = image
                    #         except:
                    #             pass
                    #         network.save()
                    #         network.share_url = generate_branch_io_share_url(network)
                    #         network.save()
                    #         form.save_m2m_relations(network)
                    #         if verified:
                    #             if self.user.is_authenticated:
                    #                 resp = NetworkSerializer(
                    #                     instance=network, user=self.user).data
                    #                 result['objects'] = [resp]
                    #         else:
                    #             content_request = Request.objects.filter(
                    #                 content_type=ContentType.objects.get_for_model(network),
                    #                 content_uid=network.pk, state=Request.States.ACTIVE.value).first()
                    #             if not content_request:
                    #                 content_request = Request.create(network, request_type)
                    #                 inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                    #                 network.create_inappnotifications(inappnotification_type, user=self.user)
                    #                 result['requests'] = RequestSerializer(
                    #                     instance=content_request, network=self.network,
                    #                     user=self.user, many=True).data if content_request else {}

            elif not search_sub_type and type_resp['target'] == 'GoogleSearch':
                url = "https://maps.googleapis.com/maps/api/place/textsearch/json?query=%s&key=%s&types=school" %\
                    (query, api_key)
                resp = requests.get(url).json()
                if 'results' in resp and len(resp['results']):
                    # city = None
                    # address = None
                    resp = resp['results'][0]
                    result['search_results'] = resp
                    # try:
                    #     lat = resp['geometry']['location']['lat']
                    #     lon = resp['geometry']['location']['lng']
                    # except:
                    #     lat, lon = 0, 0
                    # if lat and lon:
                    #     point = Point(lon, lat)
                    #     if City.objects.filter(point__contains=point).exists():
                    #         city = City.objects.filter(point__contains=point).first()

                    # formatted_address = resp['formatted_address']
                    # content_country = formatted_address.split(',')[-1].strip()
                    # content_country = Country.objects.filter(name=content_country).first()
                    # if city:
                    #     street1 = formatted_address.split(',')[0].strip()
                    #     street2 = formatted_address.split(',')[1].strip()
                    #     address = Address(street1=street1, street2=street2, city=city)
                    #     address.source = GeoDataSource.objects.get(code='geonames')
                    #     address.save()
                    # if Network.objects.filter(name=resp['name'],
                    #                           network_type=CONFIGURATIONS[network_type]['value']).exists():
                    #     network = Network.objects.filter(
                    #         name=resp['name'], network_type=CONFIGURATIONS[network_type]['value']).first()
                    #     verified = network.verified
                    # else:
                    #     form = NetworkCreateForm({'admin': self.user.id,
                    #                               'networkType': CONFIGURATIONS[network_type]['value'],
                    #                               'name': resp['name'],
                    #                               'state': 1,
                    #                               'verify': 'on' if verified else 'off'})

                    #     if form.is_valid():
                    #         network = form.save()
                    #         network.network_type = int(network.network_type)
                    #         network.validation_value = str(resp['id']).lower()
                    #         network.country = content_country
                    #         network.address = address if address else None
                    #         network.city = city if city else None
                    #         network.point = point
                    #         network.verified = verified
                    #         if 'photos' in resp:
                    #             photo_reference = resp['photos'][0]['photo_reference']
                    #             url = "https://maps.googleapis.com/maps/api/place/photo?"
                    #             params = {
                    #                 'photoreference': photo_reference,
                    #                 'sensor': 'false',
                    #                 'maxheight': 1600,
                    #                 'maxwidth': 1600,
                    #                 'key': api_key
                    #             }
                    #             url = url + urllib.urlencode(params)
                    #         try:
                    #             image_url = 'http://logo.clearbit.com/:%s' % network.validation_value
                    #             image = Upload.create_from_url(image_url, self.user)
                    #             network.logo = image
                    #         except:
                    #             pass
                    #         if not network.name_en and network.name_tr:
                    #             network.name = network.name_tr
                    #         network.save()
                    #         network.share_url = generate_branch_io_share_url(network)
                    #         network.save()
                    #         form.save_m2m_relations(network)
                    # if verified:
                    #     if self.user.is_authenticated:
                    #         result['objects'] = [NetworkSerializer(instance=network).data]
                    # else:
                    #     content_request = Request.objects.filter(
                    #         content_type=ContentType.objects.get_for_model(network),
                    #         content_uid=network.pk, state=Request.States.ACTIVE.value).first()
                    #     if not content_request:
                    #         content_request = Request.create(network, request_type)
                    #         inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                    #         network.create_inappnotifications(inappnotification_type, user=self.user)
                    #     result['requests'] = RequestSerializer(
                    #         instance=content_request, network=self.network,
                    #         user=self.user, many=True).data if content_request else {}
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
                    # elif content.verified and\
                    #         country.get_network_permission(network_type) == Country.NetworkPermissions.Enabled.value:
                    #     if getattr(content, 'name', None):
                    #         name = content.name
                    #     elif getattr(content, 'website', None):
                    #         name = content.website
                    #     else:
                    #         name = query
                    #     form = NetworkCreateForm({'admin': self.user.id,
                    #                              'networkType': CONFIGURATIONS[network_type]['value'],
                    #                               'name': name,
                    #                               'state': 1,
                    #                               'verify': 'on'})
                    #     if form.is_valid():
                    #         network = form.save()
                    #         network.network_type = int(network.network_type)
                    #         network.validation_value = getattr(content, 'website', None)
                    #         network.country = content.country or country
                    #         network.logo = getattr(content, 'image', None) or getattr(content, 'logo', None)
                    #         if isinstance(content, City):
                    #             network.city = content
                    #             network.geostate = content.state
                    #         network.save()
                    #         network.share_url = generate_branch_io_share_url(network)
                    #         network.save()
                    #         if not network.name_en and network.name_tr:
                    #             network.name = network.name_tr
                    #         form.save_m2m_relations(network)
                    #         if self.user.is_authenticated:
                    #             result['objects'] = [NetworkSerializer(instance=network).data]
                    # else:
                    #     if country.get_network_permission(network_type) in [
                    #             Country.NetworkPermissions.Restricted.value, Country.NetworkPermissions.Enabled.value]:
                    #         content_request = Request.objects.filter(
                    #             content_type=ContentType.objects.get_for_model(content),
                    #             content_uid=content.pk, state=Request.States.ACTIVE.value).first()
                    #         if not content_request:
                    #             content_request = Request.create(content, request_type)
                    #             if isinstance(content, Network):
                    #                 inappnotification_type = InAppNotificationType.objects.get(slug='network-request')
                    #                 content.create_inappnotifications(inappnotification_type, user=self.user)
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
            queryset = queryset.filter(role_details__contains=content_privacy)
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
            member_role__role__slug='external').select_related('user', 'user__profile')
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
