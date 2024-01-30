from django.utils.translation import ugettext as _
from rest_framework.exceptions import APIException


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
        super(ErrorParameterNeeded, self).__init__(*args, message, **kwargs)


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
    default_detail = "Parameters are not in specified Format"


class ErrorContentArchived(APIException):
    status_code = 400
    default_code = "error_archived_content"
    default_detail = _("Error, You are trying to perform action on archived content.")


class ErrorQuotaReached(APIException):
    status_code = 402
    default_code = "error_quota_reached"
    default_detail = _("Sorry, Your quota limit has exhausted.")


class ErrorAppIsInUse(APIException):
    status_code = 403
    default_detail = _("The App is in Published status. Modification is not allowed")
    default_code = "error_app_in_use"
