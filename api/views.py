import ast
from collections import OrderedDict

from rest_framework.response import Response
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import LimitOffsetPagination  # , _positive_int

from networks.models import Network, Member
from api.exceptions import ErrorPermissions, ErrorBadRequest, ErrorQuotaReached
from devices.log import Logger
# from devices.models import Device
# from rest_framework.utils.urls import replace_query_param
from api.serializers import BaseSerializer
from datetime import datetime
from django.contrib.auth.models import User
from django.db.utils import OperationalError


import hashlib
from django.core.cache import caches


def cached_count_queryset(queryset, timeout=60 * 60, cache_name='default'):
    """
        Return copy of queryset with queryset.count() wrapped to cache result for `timeout` seconds.
    """
    cache = caches[cache_name]
    queryset = queryset._chain()
    real_count = queryset.count

    def count(queryset):
        cache_key = 'query-count:' + hashlib.md5(str(queryset.query).encode('utf8')).hexdigest()

        # return existing value, if any
        value = cache.get(cache_key)
        if value is not None:
            return value

        # cache new value
        value = real_count()
        cache.set(cache_key, value, timeout)
        return value

    queryset.count = count.__get__(queryset, type(queryset))
    return queryset


class Pagination(LimitOffsetPagination):
    """Override Pagination to add additional fields."""

    # django_paginator_class = FasterDjangoPaginator
    # filtered_query = False

    def get_paginated_response(self, data):
        """Modify paginated respnse."""
        return Response(OrderedDict([
            ('count', self.count),
            ('next', self.get_next_link()),
            ('previous', self.get_previous_link()),
            ('offset', self.offset),
            ('objects', data)
        ]))

    # def paginate_queryset(self, queryset, *args, **kwargs):
    #     if hasattr(queryset, 'count') and not isinstance(queryset, list):
    #         queryset = cached_count_queryset(queryset)
    #     return super().paginate_queryset(queryset, *args, **kwargs)

    # @cached_property
    def get_count(self, queryset):
        """
        Determine an object count, supporting either querysets or regular lists.
        """
        try:
            return queryset.count()
        except (AttributeError, TypeError, OperationalError):
            return len(queryset)

    # def get_next_link(self):
    #     if self.offset + self.limit >= self.count and not self.filtered_query:
    #         return None

    #     url = self.request.build_absolute_uri()
    #     url = replace_query_param(url, self.limit_query_param, self.limit)

    #     offset = self.offset + self.limit
    #     return replace_query_param(url, self.offset_query_param, offset)

    # def get_limit(self, request):
    #     """Test."""
    #     if request._request.method == 'POST':
    #         if request.data.get('pagination'):
    #             pagination = request.data.get('pagination')
    #             return _positive_int(pagination.get('limit'))
    #     if self.limit_query_param:
    #         try:
    #             return _positive_int(
    #                 request.query_params[self.limit_query_param],
    #                 strict=True,
    #                 cutoff=self.max_limit
    #             )
    #         except (KeyError, ValueError):
    #             pass

    #     return self.default_limit

    # def get_offset(self, request):
    #     """Test."""
    #     if request._request.method == 'POST':
    #         if request.data.get('pagination'):
    #             pagination = request.data.get('pagination')
    #             return _positive_int(pagination.get('offset'))
    #     try:
    #         return _positive_int(
    #             request.query_params[self.offset_query_param],
    #         )
    #     except (KeyError, ValueError):
    #         return 0


class BaseView(generics.GenericAPIView):
    """A APIView derivative Base Class for Authentication."""

    permission_classes = (IsAuthenticated,)
    queryset = ''
    pagination_class = Pagination
    network = None
    member = None
    user = None
    serializer_class = BaseSerializer
    data = {}
    point = None

    def paginate(self, queryset):
        """Paginator for all views."""
        s = datetime.now()
        page = self.paginate_queryset(queryset)
        e = datetime.now()
        if page is not None:
            serializer = self.serializer_class(
                page, many=True, user=self.user, member=self.member,
                network=self.network, log=True)
            s = datetime.now()
            d = serializer.data
            e = datetime.now()
            return self.get_paginated_response(d)
        else:
            serializer = self.serializer_class(
                queryset, many=True, user=self.user, member=self.member,
                network=self.network)
        return Response(serializer.data)

    def initial(self, request, *args, **kwargs):
        """Check if the requesting user has authorization to view contents."""

        super(BaseView, self).initial(request, *args, **kwargs)
        self.network = None
        self.member = None
        self.user = request.user
        self.data = request.GET.copy()
        if request.method == 'POST':
            self.data = request.POST.copy()
        elif request.method == 'PUT':
            self.data = request.data.copy()
        else:
            self.data = request.data.copy()
        if not self.data:
            self.data = request.data.copy()
        network_uid = None
        if isinstance(self.data, dict):

            network_uid = self.data.get("app_id", None) or self.data.get("network_uid", None) or \
                          self.data.get("network", None) or self.data.get("network_id", None)
        if not network_uid and request.resolver_match.kwargs.get("network_uid", None):
            network_uid = request.resolver_match.kwargs.get("network_uid")
        # if not network_uid:
        #     if '/posts/?' in request.get_full_path() and len(request.path.split('/')) > 3:
        #         network_uid = request.path.split('/')[3]

        if network_uid:
            try:
                self.network = Network.objects.filter(uid=network_uid).only(
                    'uid', 'name', 'country', 'pinned_post', 'network_type',
                    'state', 'verified', 'admin').first()
            except Exception as e:

                print (e)
                network_uid = None

            if not self.network:
                raise ErrorPermissions

        if 'content_privacy' in self.data:
            try:
                self.data['content_privacy'] = ast.literal_eval(self.data['content_privacy'])
            except:
                raise ErrorBadRequest('Invalid Content Privacy')

        if 'custom_privacy' in self.data:
            try:
                self.data['custom_privacy'] = ast.literal_eval(self.data['custom_privacy'].strip())
            except:
                raise ErrorBadRequest('Invalid Custom Privacy')

        if 'privacy_settings' in self.data:
            try:
                self.data['privacy_settings'] = ast.literal_eval(self.data['privacy_settings'].strip())
            except:
                raise ErrorBadRequest('Invalid Privacy Settings')

        if request.method == "POST" and self.network and self.network.subscription_template and self.network.plan_quotas:
            if request.resolver_match.url_name in ['user-todos', 'todolist-todos']:
                if 0 < self.network.subscription_template.number_of_todos <= self.network.plan_quotas.get(
                        "number_of_todos",0):
                    raise ErrorQuotaReached("Sorry, You cannot create more tasks.")

            elif request.resolver_match.url_name == "user-networks-root":
                if 0 < self.network.subscription_template.number_of_admins <= self.network.plan_quotas.get(
                        "number_of_admins", 0):
                    raise ErrorQuotaReached("Sorry, You cannot create more members.")
            elif request.resolver_match.url_name == "network-projects":
                if 0 < self.network.subscription_template.number_of_projects <= self.network.plan_quotas.get(
                        "number_of_projects", 0):
                    raise ErrorQuotaReached("Sorry, You cannot create more projects.")
            elif request.resolver_match.url_name == "uploads-root":
                try:
                    if int(self.network.subscription_template.file_size) >= self.network.plan_quotas.get(
                            "file_size", 0):
                        raise ErrorQuotaReached("Sorry, Your file upload limit has exceeded.")
                except:
                    pass
            elif request.resolver_match.url_name == "apps-list":
                if 0 < self.network.subscription_template.number_of_custom_flows <= self.network.plan_quotas.get(
                        "number_of_custom_flows", 0):
                    raise ErrorQuotaReached("Sorry, You cannot create more custom flows.")
            elif request.resolver_match.url_name == "network-products":
                if 0 < self.network.subscription_template.number_of_products <= self.network.plan_quotas.get(
                        "number_of_products", 0):
                    raise ErrorQuotaReached("Sorry, You cannot create more products.")
            elif request.resolver_match.url_name == "network-customers":
                if 0 < self.network.subscription_template.number_of_customers <= self.network.plan_quotas.get(
                        "number_of_customers", 0):
                    raise ErrorQuotaReached("Sorry, You cannot create more customers.")

        if request.user and request.user.is_authenticated:
            self.user = User.objects.select_related('profile', 'profile__image').get(id=request.user.id)
            if self.network:
                if Member.objects.filter(user=request.user, network=self.network).exists():
                    self.member = Member.objects.filter(
                        user=request.user,
                        network=self.network).select_related('network', 'user', "member_role").first()

        return super(BaseView, self).initial(request, *args, **kwargs)


    def finalize_response(self, request, response, *args, **kwargs):
        """
        Override that logs the device/user information if available. This should
        actually be implemented as middleware, but unfortunately django-rest-framework
        overrides the authentication mechanism.
        """
        # Performs device logging

        try:
            user = self.user if self.user and self.user.is_authenticated else None
            Logger.log(self, user=user)
        except:
            user = None

        return super(BaseView, self).finalize_response(request, response, *args, **kwargs)
