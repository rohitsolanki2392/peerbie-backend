from django.utils.translation import ugettext as _
from collections import OrderedDict

from rest_framework.response import Response

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import LimitOffsetPagination, _positive_int
from rest_framework.exceptions import APIException

from networks.models import Network, Member


class ErrorNotFound(APIException):
    status_code = 404
    default_code = "error_not_found"


class ErrorBadRequest(APIException):
    status_code = 400
    default_code = "error_bad_request"


class ErrorUser(APIException):
    status_code = 403
    default_detail = _("User credentials don't match those of an existing user")
    default_code = "error_user_does_not_exist"


class ErrorCredentials(APIException):
    status_code = 403
    default_detail = _("Only logged-in users can perform this operation")
    default_code = "error_not_logged_in"


class ErrorPermissions(APIException):
    status_code = 403
    default_detail = _("The specified user can't perform this operation")
    default_code = "error_permissions"


class ErrorAccessLevel(APIException):
    status_code = 403
    default_detail = "Wrong access level requested"
    default_code = "error_wrong_access_level"


class ErrorParameterNeeded(APIException):
    status_code = 400
    default_code = "error_parameter_needed"

    def __init__(self, parameter_name, *args, **kwargs):
        message = "Parameter '%s' is required" % parameter_name
        super(ErrorParameterNeeded, self).__init__(*args, content=message, **kwargs)


class ErrorPaymentRequired(APIException):
    status_code = 402
    default_code = "error_payment_required"
    default_detail = _("Payment failed")


class ErrorContentPrivacy(APIException):
    status_code = 400
    default_code = "error_content_privacy"
    default_detail = _("Error in Content Privacy Provided.")


class ErrorCustomPrivacy(APIException):
    status_code = 400
    __default_error_code__ = "error_custom_privacy"
    default_detail = _("Error in Custom Privacy Provided.")


class ErrorMembershipPrivacy(APIException):
    status_code = 400
    default_code = "error_membership_privacy"
    default_detail = _("Error in Membership Privacy Provided.")


class ErrorBadParameters(APIException):
    """Custom exceptions."""

    status_code = 400
    default_detail = 'Parameters are not in specified Format'


class Pagination(LimitOffsetPagination):
    """Override Pagination to add additional fields."""

    def get_paginated_response(self, data):
        """Modify paginated respnse."""
        return Response(OrderedDict([
            ('count', self.count),
            ('next', self.get_next_link()),
            ('previous', self.get_previous_link()),
            ('offset', self.offset),
            ('results', data)
        ]))

    def get_limit(self, request):
        """Test."""
        if request._request.method == 'POST':
            if request.data.get('pagination'):
                pagination = request.data.get('pagination')
                return _positive_int(pagination.get('limit'))
        if self.limit_query_param:
            try:
                return _positive_int(
                    request.query_params[self.limit_query_param],
                    strict=True,
                    cutoff=self.max_limit
                )
            except (KeyError, ValueError):
                pass

        return self.default_limit

    def get_offset(self, request):
        """Test."""
        if request._request.method == 'POST':
            if request.data.get('pagination'):
                pagination = request.data.get('pagination')
                return _positive_int(pagination.get('offset'))
        try:
            return _positive_int(
                request.query_params[self.offset_query_param],
            )
        except (KeyError, ValueError):
            return 0


class BaseView(generics.GenericAPIView):
    """A APIView derivative Base Class for Authentication."""

    permission_classes = (IsAuthenticated,)
    queryset = ''
    pagination_class = Pagination
    network = None
    member = None

    def initial(self, request, *args, **kwargs):
        """Check if the requesting user has authorization to view contents."""

        network_uid = request.GET.get('app_id', None)
        self.network = Network.objects.filter(uid=network_uid).first()
        if network_uid and not self.network:
            raise ErrorPermissions
        if request.user and self.network:
            if not Member.objects.filter(user=request.user, network=self.network).exists():
                raise ErrorPermissions
            else:
                self.member = Member.objects.filter(user=request.user, network=self.network).first()

        return super(BaseView, self).initial(request, *args, **kwargs)
