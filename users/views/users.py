from datetime import datetime
from uuid import uuid4
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
from social_django.utils import psa
from social_core.exceptions import AuthForbidden, AuthFailed, AuthAlreadyAssociated

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.models import User
from django.contrib.auth.models import update_last_login
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.views import PasswordContextMixin, INTERNAL_RESET_SESSION_TOKEN
from django.shortcuts import get_object_or_404
from django.urls import reverse_lazy, reverse
from django.utils import translation
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.utils.http import urlsafe_base64_decode
from django.utils.translation import ugettext as _, LANGUAGE_SESSION_KEY
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse, HttpResponseRedirect
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import FormView, TemplateView
from djangorestframework_camel_case.parser import CamelCaseJSONParser

from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.permissions import AllowAny


from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest
from generic.models import ValidationError
from geo.geo_utils import get_country
from geo.models import City, Country
from users.serializers import (
    AgentProfileSerializer,
    ProfileSerializer,
    ContactInformationSerializer,
    AuthTokenObtainPairSerializer,
    AuthTokenRefreshSerializer,
)
from notifications.serializers import (
    UserNotificationSerializer,
    UserContentNotificationSerializer,
)
from notifications.models import UserNotification, UserContentNotification
from users.models import Profile, ContactInformation, PasswordResetToken
from networks.models import Member, Network
from users.forms import ProfileForm, PeerPasswordResetForm, UserModel
from users.tasks import create_user_identity_in_mongo, verify_email
from devices.tasks import update_device_badge_count
from geoip2.errors import AddressNotFoundError
from payments.models import CouponCode
from uploads.models import Upload
from geo.models import Locale, Timezone
import pytz




class NoUnderscoreBeforeNumberCamelCaseJSONParser(CamelCaseJSONParser):
    json_underscoreize = {"no_underscore_before_number": True}


class UserListView(BaseView):
    """
    User Types Listng View.

    A BaseView derivative class with token authentication,
    for listing user types. Values are predefined.

    """

    fields = [
        {
            "name": "name",
            "required": False,
            "description": "User Fullname",
            "schema": coreschema.String(),
        },
        {
            "name": "username",
            "required": False,
            "description": "Username is unique",
            "schema": coreschema.String(),
        },
        {
            "name": "mute_settings",
            "required": False,
            "description": "Mute Settings",
            "schema": coreschema.Object(),
        },
        {
            "name": "daily_digest_settings",
            "required": False,
            "description": "Daily digest settings ",
            "schema": coreschema.Object(),
        },
        {
            "name": "contacts_mute",
            "required": False,
            "description": "Contacts Mute",
            "schema": coreschema.Object(),
        },
        {
            "name": "tags",
            "required": False,
            "description": "tags",
            "schema": coreschema.Array(),
        },
        {
            "name": "posts_last_seen",
            "required": True,
            "description": "Posts Last Seen",
            "schema": coreschema.String(),
        },
        {
            "name": "zoom_linked",
            "required": True,
            "description": "Zoom Link",
            "schema": coreschema.String(),
        },
        {
            "name": "zoom_expires",
            "required": True,
            "description": "Zoom Exipres",
            "schema": coreschema.String(),
        },
        {
            "name": "date_joined",
            "required": True,
            "description": "Date Joined",
            "schema": coreschema.String(),
        },
        {
            "name": "membership_count",
            "required": True,
            "description": "Membership",
            "schema": coreschema.Integer(),
        },
        {
            "name": "images",
            "required": True,
            "description": "Images",
            "schema": coreschema.Array(),
        },
        {
            "name": "country",
            "required": True,
            "description": "Country",
            "schema": coreschema.Object(),
        },
        {
            "name": "current_location",
            "required": True,
            "description": "Current Location",
            "schema": coreschema.Object(),
        },
        {
            "name": "hometown_location",
            "required": True,
            "description": "Home Town Location",
            "schema": coreschema.String(),
        },
        {
            "name": "phone_number",
            "required": True,
            "description": "Phone Number",
            "schema": coreschema.String(),
        },
        {
            "name": "unread_in_app_notifications_count",
            "required": False,
            "description": "Unread Inapp Notifiications",
            "schema": coreschema.Integer(),
        },
        {
            "name": "first_name",
            "required": True,
            "description": "First Name",
            "schema": coreschema.String(),
        },
        {
            "name": "last_name",
            "required": True,
            "description": "Last Name",
            "schema": coreschema.String(),
        },
        {
            "name": "email",
            "required": True,
            "description": "email",
            "schema": coreschema.String(),
        },
        {
            "name": "muted",
            "required": True,
            "description": "Muted",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "gender",
            "required": True,
            "description": "Gender",
            "schema": coreschema.String(),
        },
        {
            "name": "dob",
            "required": True,
            "description": "dob",
            "schema": coreschema.String(),
        },
        {
            "name": "availability_status",
            "required": True,
            "description": "Availability Status",
            "schema": coreschema.String(),
        },
        {
            "name": "timezone",
            "required": True,
            "description": "timezone",
            "schema": coreschema.String(),
        },
        {
            "name": "email_verified",
            "required": True,
            "description": "email_verified",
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

    serializer_class = ProfileSerializer
    # parser_classes = (NoUnderscoreBeforeNumberCamelCaseJSONParser,)

    def get(self, request, format=None):
        """Get the list of  user types defined in the system."""
        queryset = Profile.objects.all()
        return self.paginate(queryset)


class UserDetailView(BaseView):
    """docstring for UserDetailView"""

    serializer_class = ProfileSerializer

    def get(self, request, username, format=None):
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        profile = (
            Profile.objects.select_related("user")
            .prefetch_related("images")
            .get(user=user)
        )
        network = self.network
        network_id = request.GET.get("network")
        if network_id and Network.objects.filter(uid=network_id).exists():
            network = Network.objects.get(uid=network_id)
            if not Member.objects.filter(user=user, network=network).exists():
                raise ErrorPermissions()

        serializer = ProfileSerializer(instance=profile, network=network)
        data = {"near": self.data.get("near", "")}
        data["username"] = self.user.profile.uid
        data["token"] = self.data.get("token") or self.data.get("gcmid")
        data["udid"] = self.data.get("udid")
        update_device_badge_count.delay(data)
        return Response(serializer.data)

    def put(self, request, username, format=None):
        """Allows updates on the user profile"""
        # Load user and make sure the current user can modify it
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user == user:
            raise ErrorPermissions()

        email = self.data.get("email", None)
        phone1 = self.data.get("phone1", None)
        phone2 = self.data.get("phone2", None)
        mobile = self.data.get("mobile", None)
        work_email = self.data.get("work_email", None)
        work_phone = self.data.get("work_phone", None)
        partnerstack = self.data.get("partnerstack", None)
        appsumo_code = self.data.get("appsumo", None)

        last_name = self.data.get("last_name", None)
        first_name = self.data.get("first_name", None)
        cover_image_uid = self.data.get("cover_image", None)

        profile = user.profile
        contact = profile.contact

        zoom_token = self.data.get("zoomToken", None)

        if zoom_token:
            profile.zoom_token = zoom_token
        
        language_code = self.data.get("language")
        if language_code:
            language = Locale.objects.filter(lcid=language_code).first()
            if not language:
                return Response({"error": "Invalid language code"}, status=status.HTTP_400_BAD_REQUEST)
            profile.language = language
        
        timezone_name = self.data.get("timezone")
        if timezone_name:
            # Check if the timezone_name is valid by checking its existence in pytz.all_timezones
            if timezone_name in pytz.all_timezones:
                profile.timezone = timezone_name
            else:
                # Return an error response if the timezone is invalid
                return Response({"error": "Invalid timezone"}, status=status.HTTP_400_BAD_REQUEST)
       
        # Update contact information
        contact.email = email or contact.email
        contact.phone1 = phone1 or contact.phone1
        contact.phone2 = phone2 or contact.phone2
        contact.mobile = mobile or contact.mobile
        contact.work_phone = work_phone or contact.work_phone
        contact.work_email = work_email or contact.work_email
        contact.first_name = first_name or contact.first_name
        contact.last_name = last_name or contact.last_name
        contact.save()

        if self.data.get("availability_status"):
            profile.availability_status = self.data.get("availability_status")

        # Create the form
        form = ProfileForm(self.data, instance=user)

        # Check form and return the right status
        if not form.is_valid():
            raise ErrorBadRequest(form.errors)

        # Save and invalidate cached copy
        form.save()
        if self.data.get("phone_number"):
            profile.phone_number = self.data.get("phone_number")
        if self.data.get("gender"):
            profile.gender = self.data.get("gender")
        if cover_image_uid and Upload.objects.filter(uid=cover_image_uid).exists():
            profile.cover_image = Upload.objects.get(uid=cover_image_uid)
        if partnerstack:
            profile.source = Profile.Sources.PARTNERSTACK.value
        elif (
            appsumo_code
            and CouponCode.objects.filter(
                code=appsumo_code, active=True, coupon_type="appsumo"
            ).exists()
        ):
            code = CouponCode.objects.get(
                code=appsumo_code, active=True, coupon_type="appsumo"
            )
            code.activate(user)
            profile.source = Profile.Sources.APPSUMO.value
        profile.save()

        # Change user network mute settings
        mute = self.data.get("mute", None)
        daily_digest = self.data.get("daily_digest", None)
        contacts_mute = self.data.get("contacts_mute", None)
        # mute a specific content or user
        # mute_content_uid = self.data.get('mutecontentUid', None)
        # mute_content_type = self.data.get('mutecontentType', None)
        # muted_user_uid = self.data.get('muteUserUid', None)

        if mute is not None:
            if mute == "none":
                # unmute all networks.
                UserNotification.objects.filter(
                    user=self.user, network__isnull=False, mute=True
                ).filter(
                    network_id__in=Member.objects.filter(user=user).values_list(
                        "network_id", flat=True
                    )
                ).update(
                    mute=False
                )
            else:
                if mute == "all":
                    network_ids = Member.objects.filter(user=user).values_list(
                        "network_id", flat=True
                    )
                else:
                    network_ids = [uid.strip() for uid in mute.split("|")]
                if network_ids:
                    try:
                        Network.objects.filter(uid__in=network_ids)
                    except:
                        raise ErrorBadRequest("Invalid mute params passed")

                    for network in Network.objects.filter(uid__in=network_ids):
                        if Member.objects.filter(user=user, network=network).exists():
                            if UserNotification.objects.filter(
                                user=user, network=network
                            ).exists():
                                user_notification = UserNotification.objects.filter(
                                    user=user, network=network
                                ).first()
                            else:
                                user_notification = (
                                    UserNotification.objects.get_or_create(
                                        user=user, network=network
                                    )[0]
                                )
                            user_notification.mute = True

                            user_notification.save()
                    UserNotification.objects.filter(
                        user=self.user, network__isnull=False, mute=True
                    ).exclude(network_id__in=network_ids).update(mute=False)

        if daily_digest is not None:
            if daily_digest == "none":
                # unmute all networks.
                UserNotification.objects.filter(
                    user=self.user, network__isnull=False, daily_digest=True
                ).filter(
                    network_id__in=Member.objects.filter(user=user).values_list(
                        "network_id", flat=True
                    )
                ).update(
                    daily_digest=False
                )
            else:
                if daily_digest == "all":
                    network_ids = Member.objects.filter(user=user).values_list(
                        "network_id", flat=True
                    )
                else:
                    network_ids = [uid.strip() for uid in daily_digest.split("|")]
                if network_ids:
                    for network in Network.objects.filter(uid__in=network_ids):
                        if Member.objects.filter(user=user, network=network).exists():
                            if UserNotification.objects.filter(
                                user=user, network=network
                            ).exists():
                                user_notification = UserNotification.objects.filter(
                                    user=user, network=network
                                ).first()
                            else:
                                user_notification = (
                                    UserNotification.objects.get_or_create(
                                        user=user, network=network
                                    )[0]
                                )
                            user_notification.daily_digest = True
                            user_notification.save()
                    UserNotification.objects.filter(
                        user=self.user, network__isnull=False, daily_digest=True
                    ).exclude(network_id__in=network_ids).update(daily_digest=False)

        if contacts_mute is not None:
            if contacts_mute in [False, "false", 0, "False", "0"]:
                UserNotification.objects.filter(
                    user=self.user, contact__isnull=False, mute=True
                ).update(mute=False)
            else:
                if contacts_mute in ["all", "true", 1, True, "True", "1"]:
                    contact_ids = ContactInformation.objects.filter(
                        imported_users=user
                    ).values_list("uid", flat=True)
                else:
                    contact_ids = [uid.strip() for uid in contacts_mute.split("|")]
                existing_contact_ids = UserNotification.objects.filter(
                    user=user, contact_id__isnull=False
                ).values_list("contact_id", flat=True)
                if len(existing_contact_ids) > len(contact_ids):
                    non_existing_ids = set(existing_contact_ids) - set(contact_ids)
                else:
                    non_existing_ids = set(contact_ids) - set(existing_contact_ids)
                for contact in ContactInformation.objects.filter(
                    uid__in=non_existing_ids
                ):
                    user_notification = UserNotification.objects.get_or_create(
                        user=user, contact=contact
                    )[0]
                    user_notification.mute = True
                    user_notification.save()
                UserNotification.objects.filter(
                    user=self.user, contact_id__in=contact_ids
                ).update(mute=True)
                UserNotification.objects.filter(
                    user=self.user, contact__isnull=False, mute=True
                ).exclude(contact_id__in=contact_ids).update(mute=False)

        # update_layer_identity_for_user.delay(self.user)
        create_user_identity_in_mongo.delay(str(self.user.id), insert=False)
        profile.delete_from_cache()

        return Response(
            ProfileSerializer(instance=profile).data, status=status.HTTP_200_OK
        )

    def delete(self, request, username):
        from payments.models import Reward
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user == user:
            raise ErrorPermissions()
        Member.objects.filter(user=user).delete()
        Reward.objects.filter(user=user).delete()
        user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserMuteView(BaseView):
    """docstring for UserMuteView"""

    serializer_class = UserNotificationSerializer

    def get(self, request, username, format=None):
        """Get the user's details"""
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        network_uid = request.POST.get("network_uid", None)

        queryset = UserNotification.objects.filter(user=user).select_related(
            "user", "user__profile"
        )
        if network_uid:
            network = Network.objects.filter(uid=network_uid).first()
            if network:
                queryset = queryset.filter(network=network)
        return self.paginate(queryset)

    def post(self, request, username):
        """Allows updates on the user profile"""
        # Load user and make sure the current user can modify it
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user == user:
            raise ErrorPermissions()
        # Change user network mute settings
        network_uid = request.POST.get("network_uid", None)
        if not network_uid:
            raise ErrorBadRequest("Please send network_uid")
        network = get_object_or_404(Network, pk=network_uid)

        user_notification = UserNotification.objects.filter(
            user=user, network=network
        ).first()
        if not user_notification:
            user_notification = UserNotification.objects.create(
                user=user, network=network
            )
        mute_period = self.data.get("mute_period")
        if mute_period:
            user_notification.mute_period = UserNotification.MutePeriod.from_slug(
                mute_period
            )
        notification_type = self.data.get("notification_type")
        if notification_type:
            user_notification.notification_type = (
                UserNotification.NotificationType.from_slug(notification_type)
            )
        notification_method = self.data.get("notification_method")
        if notification_method:
            user_notification.notification_method = [
                meth.strip() for meth in notification_method.split(",")
            ]
        if self.data.get("daily_digest") and self.data.get("daily_digest") in [
            True,
            "true",
            "True",
            "1",
            1,
        ]:
            user_notification.daily_digest = True
        user_notification.mute_from = datetime.utcnow()

        user_notification.mute = True
        user_notification.save()
        response_data = UserNotificationSerializer(instance=user_notification)
        return Response(response_data.data, status=status.HTTP_201_CREATED)


class UserVisibilityView(BaseView):
    """Docstring."""

    def get(self, request, username, format=None):
        """Get the user's details"""
        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        members = Member.objects.filter(user=user).values("uid", "visibility")
        visibility_list = []
        for member in members:
            visibility_list.append(
                {"uid": member["uid"], "visibility": member["visibility"]}
            )
        return JsonResponse({"success": True, "data": visibility_list}, status=200)

    def post(self, request, username, format=None):
        """Allows updates on the user profile"""
        # Load user and make sure the current user can modify it
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user == user:
            raise ErrorPermissions()

        membership_uids = self.data.get("member_uid", None)
        visibility = self.data.get("visibility")
        visibility_list = []
        # Change user network visibility settings
        if membership_uids:
            for member_uid in [uid.strip() for uid in membership_uids.split(",")]:
                member = Member.objects.filter(uid=member_uid).first()
                if member:
                    if visibility in [True, 1, "1", "True", "true"]:
                        member.visibility = True
                    else:
                        member.visibility = False
                    member.save()
                    visibility_list.append(
                        {"uid": member.uid, "visibility": member.visibility}
                    )

            return JsonResponse({"success": True, "data": visibility_list}, status=200)
        raise ErrorBadRequest(_("memberUid is not found"))


class ChangePasswordView(BaseView):
    """
    Endpoint for updating user password

    url: /alpha/users/<username>/password/change/

    parameters:
        username,
        apiKey,
        old_password,
        new_password1,
        new_password2,

    """

    serializer_class = ProfileSerializer

    def put(self, request, username):
        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user == user:
            raise ErrorPermissions()
        form = PasswordChangeForm(user=user, data=self.data)
        if form.is_valid():
            form.save()
            serializer = ProfileSerializer(instance=user.profile)
            return Response(serializer.data, status=status.HTTP_200_OK)
        raise ErrorBadRequest(form.errors)


class UserContentMuteView(BaseView):
    """
    Lists all the networks.

    url: alpha/users/<username>/mutecontents/
    """

    serializer_class = UserContentNotificationSerializer

    def get(self, request, username):
        """Returns a list of networks associated with a account"""

        params = request.GET

        profile = get_object_or_404(Profile.objects.only("id"), uid=username)
        user = profile.user
        queryset = UserContentNotification.objects.filter(user=user)
        network = params.get("network", None)
        if network and Network.objects.filter(uid=network).exists():
            network = Network.objects.only("uid").get(uid=network)
            queryset = queryset.filter(network=network)

        query = params.get("query", "")
        if query:
            queryset = queryset.fulltext(query)

        return self.paginate(queryset)

    def post(self, request, username):

        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        mute = UserContentNotification(user=user)
        network_uid = self.data.get("network_uid", None)
        content_uid = self.data.get("content_uid", None)
        content_type = self.data.get("content_type", None)

        if network_uid and Network.objects.filter(uid=network_uid).exists():
            network = Network.objects.get(uid=network_uid)
            mute.network = network
        if content_type and content_uid:
            mute.content_type = ContentType.objects.get(model=content_type)
            mute.content_uid = content_uid
        mute.save()
        if not mute.network and (mute.content and mute.content.network):
            mute.network = mute.content.network
            mute.save()
        serializer = UserContentNotificationSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class UserContentMuteDetailView(BaseView):
    """
    Get the mute record and allows to edit and delete the details.

    url: alpha/users/<username>/mutecontents/<mute_uid>/

    """

    serializer_class = UserContentNotificationSerializer

    def get(self, request, username, mute_uid):
        mute = get_object_or_404(UserContentNotification, pk=mute_uid)

        serializer = UserContentNotificationSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, mute_uid):
        mute = get_object_or_404(UserContentNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()
        mute.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserMuteDetailView(BaseView):
    """
    Get the mute record and allows to edit and delete the details.

    url: alpha/users/<username>/mute/<mute_uid>/

    """

    serializer_class = UserNotificationSerializer

    def get(self, request, username, mute_uid):
        mute = get_object_or_404(
            UserNotification.objects.select_related("user").only("user__username"),
            pk=mute_uid,
        )
        if mute.user.profile.uid != username:
            raise ErrorPermissions()

        serializer = UserNotificationSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, username, mute_uid):
        mute = get_object_or_404(UserNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()

        data = self.data.copy()
        mute_period = data.get("mute_period")
        if mute_period:
            mute.mute_period = UserNotification.MutePeriod.from_slug(mute_period)
        notification_type = data.get("notification_type")
        if notification_type:
            mute.notification_type = UserNotification.NotificationType.from_slug(
                notification_type
            )
        notification_method = data.get("notification_method")
        if notification_method:
            mute.notification_method = [
                meth.strip() for meth in notification_method.split(",")
            ]

        mute.mute_from = datetime.utcnow()
        mute.save()
        mute = UserNotification.objects.get(uid=mute_uid)

        serializer = UserNotificationSerializer(
            instance=mute, network=self.network, user=self.user
        )
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, username, mute_uid):
        mute = get_object_or_404(UserNotification, pk=mute_uid)
        if mute.user != self.user:
            raise ErrorPermissions()
        mute.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ContactsListView(BaseView):
    """
    Lists all the contacts imported by the user. No Pagination is provided for this endpoint.

    url: alpha/users/<username>/contacts/

    form: users.forms.ContactInformationForm

    Note: Pass the parameters in form as a single string in the format
    key=value separated by comma and delimited by "|" symbol.
    This endpoint also allows to associate or disassociate contacts with the user.
    """

    serializer_class = ContactInformationSerializer

    def get(self, request, username):

        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        if not self.user.profile.uid == username:
            raise ErrorPermissions()

        queryset = ContactInformation.objects.filter(
            user_contact__user__isnull=False, imported_users=user
        )

        return self.paginate(queryset)

    def post(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()
        # contacts = self.data.get('contacts', None)
        # result = []
        # for contact in contacts.split("|"):
        #     data = {}
        #     for item in contact.split(","):
        #         j = item.split("=")
        #         k = iter(j)
        #         d = dict(zip(k, k))
        #         data.update(d)
        #     if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
        #         contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
        #     elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
        #         contact = ContactInformation.objects.filter(email=data['email'])[0]
        #     else:
        #         form = ContactInformationForm(data)
        #         if form.is_valid():
        #             contact = form.save()
        #     if not isinstance(contact, ContactInformation):
        #         continue
        #     contact.first_name = contact.first_name or data.get('firstname', None)
        #     contact.last_name = contact.last_name or data.get('lastname', None)
        #     contact.email = contact.email or data.get('email', None)
        #     contact.phone1 = contact.phone1 or data.get('phone', None)
        #     if not contact.user and User.objects.filter(
        #         Q(username=contact.phone1) | Q(username=contact.email) |
        #             Q(email=contact.email)).exists():
        #         user = User.objects.filter(
        #             Q(username=contact.phone1) | Q(username=contact.email) | Q(email=contact.email))[0]
        #         user.profile.contact = contact
        #         contact.save()
        #         user.profile.save()

        #     if contact.user:
        #         if self.user != contact.user:
        #             tag = Tag.objects.get_or_create(label='friend', user=self.user)[0]
        #             contact.tags.add(tag)

        #     contact.save()
        #     if self.user not in contact.imported_users.all():
        #         contact.imported_users.add(self.user)
        #         contact.save()
        #     result.append(contact.first_name)

        return Response({"success": "ok"}, status=status.HTTP_200_OK)

    def put(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()

        # contacts = self.data.get('contacts', None)
        associated = []
        # if contacts is not None:
        #     for contact in contacts.split("|"):
        #         data = {}
        #         for item in contact.split(","):
        #             j = item.split("=")
        #             k = iter(j)
        #             d = dict(zip(k, k))
        #             data.update(d)
        #         if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
        #             contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
        #         elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
        #             contact = ContactInformation.objects.filter(email=data['email'])[0]
        #         else:
        #             form = ContactInformationForm(data)
        #             if form.is_valid():
        #                 contact = form.save()
        #             if not isinstance(contact, ContactInformation):
        #                 continue
        #             contact.first_name = contact.first_name or data.get('firstname', None)
        #             contact.last_name = contact.last_name or data.get('lastname', None)
        #             contact.email = contact.email or data.get('email', None)
        #             contact.phone1 = contact.phone1 or data.get('phone', None)
        #         if not contact.user and User.objects.filter(
        #             Q(username=contact.phone1) | Q(username=contact.email) |
        #                 Q(email=contact.email)).exists():
        #             user = User.objects.filter(
        #                 Q(username=contact.phone1) | Q(username=contact.email) |
        #                 Q(email=contact.email))[0]
        #             user.profile.contact = contact
        #             contact.save()
        #             user.profile.save()

        #         if contact.user:
        #             if self.user != contact.user:
        #                 tag = Tag.objects.get_or_create(label='friend', user=self.user)[0]
        #                 if tag not in contact.tags.all():
        #                     contact.tags.add(tag)

        #         contact.save()
        #         if self.user not in contact.imported_users.all():
        #             contact.imported_users.add(self.user)
        #             contact.save()
        #         associated.append(contact.first_name)

        # disassociate = self.data.get('disassociate', None)
        disassociated = []
        # if disassociate is not None:
        #     for items in disassociate.split("|"):
        #         data = {}
        #         for item in items.split(","):
        #             j = item.split("=")
        #             k = iter(j)
        #             d = dict(zip(k, k))
        #             data.update(d)
        #         if 'phone' in data and ContactInformation.objects.filter(phone1=data['phone']).exists():
        #             contact = ContactInformation.objects.filter(phone1=data['phone'])[0]
        #         elif 'email' in data and ContactInformation.objects.filter(email=data['email']).exists():
        #             contact = ContactInformation.objects.filter(email=data['email'])[0]
        #         else:
        #             contact = None
        #         if contact and self.user in contact.imported_users.all():
        #             contact.imported_users.remove(self.user)
        #             for tag in Tag.objects.filter(user=self.user):
        #                 if tag in contact.tags.all():
        #                     contact.tags.remove(tag)
        #             contact.save()

        #             disassociated.append(contact.first_name)
        return Response(
            {"associated": len(associated), "disassociated": len(disassociated)},
            status=status.HTTP_200_OK,
        )


class CurrentUserView(BaseView):
    """
    Return logged in user info. This view is basically used in after sso loggin
    """

    permission_classes = (AllowAny,)

    def get(self, request):
        refresh = RefreshToken.for_user(request.user)
        data = ProfileSerializer(instance=request.user.profile).data
        data["refresh"] = str(refresh)
        data["access"] = str(refresh.access_token)
        data["expires"] = (datetime.now() + refresh.access_token.lifetime).strftime(
            "%Y-%m-%d %H:%M:00+0000"
        )
        return Response(data)


class AuthTokenObtainPairView(TokenObtainPairView):
    serializer_class = AuthTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        data = request.POST.copy()
        username = data.get("username")
        password = data.get("password")
        user = User.objects.filter(Q(username=username) | Q(email=username)).first()
        if not user:
            raise ErrorBadRequest(_("Invalid username."))
        if user and not user.check_password(password):
            raise ErrorBadRequest(_("Invalid password."))
        result = super().post(request, *args, **kwargs)
        if user:
            update_last_login(None, user)
            device_token = request.POST.get("device_token") or request.POST.get(
                "deviceToken"
            )
            if not device_token:
                # print("login-alert", user.username)
                from user_agents import parse

                agent = parse(request.META.get("HTTP_USER_AGENT", ""))
                if not agent.is_pc:
                    device_name = "{0}-{1}({2})".format(
                        agent.device.brand, agent.device.model, agent.os.family
                    )
                else:
                    device_name = "{0}-{1}({2})".format(
                        agent.browser.family,
                        agent.browser.version_string,
                        agent.os.family,
                    )

                near_params = data.get("near")
                try:
                    from django.contrib.gis.geos import Point

                    lst = near_params.strip().split(",")
                    lat, lon = (float(lst[0]), float(lst[1]))
                    point = Point(lon, lat)
                except:
                    point = None
                    lat = lon = None

                from django.contrib.gis.measure import D

                city = city_name = None
                if point:
                    city = City.objects.filter(
                        point__distance_lte=(point, D(m=500))
                    ).first()
                if city:
                    city_name = city.name
                    city_name = (
                        city_name + ", {0}".format(city.country.name)
                        if city.country
                        else city_name
                    )
                if not (lat and lon) and not city_name:
                    import requests

                    client_ip_address = (
                        request.META.get("HTTP_X_FORWARDED_FOR")
                        or request.META["REMOTE_ADDR"]
                    )
                    from django.contrib.gis.geoip2 import GeoIP2

                    g = GeoIP2()
                    try:
                        city_data = g.city(client_ip_address)
                        city_name = city_data.get("city")
                        lat = city_data.get("latitude")
                        lon = city_data.get("longitude")
                    except AddressNotFoundError:
                        url = "https://ipapi.co/{0}/json/".format("client_ip_address")
                        try:
                            response = requests.get(url)
                            if response.status_code == 200:
                                city_name = response.json().get("city")
                        except:
                            pass
                if not city_name and (lat and lon):
                    import requests

                    ip_location_url = "http://api.geonames.org/findNearbyPlaceNameJSON?lat={0}&lng={1}&username={2}".format(
                        lat, lon, settings.GEONAMES_USERNAME
                    )
                    response = requests.get(ip_location_url)
                    city_data = response.json().get("geonames")
                    if city_data:
                        country_name = city_data[0].get("countryName")
                        city_name = city_data[0].get("name") or city_data[0].get(
                            "toponymName"
                        )
                        city_name = city_name + ", " + country_name
                    else:
                        import overpy

                        api = overpy.Overpass()
                        response = api.query(
                            """
                            [out:json];
                            node['place'](around:1000,{0}, {1});
                            out;
                            """.format(
                                lat, lon
                            )
                        )
                        if response.nodes:
                            city_name = response.nodes[0].tags.get("name")
                from django.contrib.sites.models import Site

                if user.profile.country and user.profile.country.default_locale:
                    country = user.profile.country
                    language = country.default_locale
                    if language:
                        translation.activate(language.code)
                elif user.profile.language:
                    language = user.profile.language.code
                    translation.activate(language)
                from devices.tasks import login_alert_email

                site = Site.objects.all()[0]
                base_url = site.domain
                context = {
                    "password_reset_url": "{0}{1}".format(
                        base_url, reverse("auth_password_reset")
                    ),
                    "subject": _("Security alert"),
                    "footer": _(
                        "You received this email to let you know about important changes to your PeerBie account."
                    ),
                    "activity": _("Reset my password"),
                    "username": user.username,
                    "device": device_name,
                    "time": datetime.utcnow().strftime("%Y-%m-%d %H:%M"),
                    "location": city_name or "",
                    "message_title": _("New device signed in to"),
                    "message": _(
                        "Your Peerbie Account was just signed in to from a new device."
                    )
                    + _("You're getting this email to make sure it was you."),
                }

                login_alert_email.delay(context, user.email)
                udid = uuid4().hex
                result.data["device_token"] = udid
                translation.activate("en")
        return result


class AuthTokenRefreshView(TokenRefreshView):
    serializer_class = AuthTokenRefreshSerializer

    def post(self, request, *args, **kwargs):
        result = super().post(request, *args, **kwargs)
        if result.data.get("access"):
            try:
                validated_token = AccessToken(result.data.get("access"))
                user_id = validated_token.get("user_id")
                user = User.objects.filter(id=user_id).first()
                update_last_login(None, user)
            except Exception:
                print("error updating last_login")
        return result


class PeerPasswordResetView(PasswordContextMixin, FormView):
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.html"
    extra_email_context = None
    form_class = PeerPasswordResetForm
    from_email = None
    html_email_template_name = None
    subject_template_name = "registration/password_reset_subject.txt"
    success_url = reverse_lazy("password_reset_done")
    title = _("Password reset")
    token_generator = default_token_generator

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        lat = self.request.GET.get("lat", None)
        lon = self.request.GET.get("lon", None)
        try:
            if lat and lon:
                country = get_country(lat=lat, lon=lon, ip_address=None)
                context.update({"selected_country": country})
            else:
                client_ip_address = (
                    self.request.META.get("HTTP_X_FORWARDED_FOR")
                    or self.request.META["REMOTE_ADDR"]
                )
                country = get_country(lat=None, lon=None, ip_address=client_ip_address)
                context.update({"selected_country": country})
        except:
            pass
        context.update(
            {
                "countries": Country.objects.all()
                .exclude(country_code__isnull=True)
                .values("country_code", "name")
            }
        )
        return context

    @method_decorator(csrf_protect)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def form_valid(self, form):
        opts = {
            "use_https": self.request.is_secure(),
            "token_generator": self.token_generator,
            "from_email": self.from_email,
            "email_template_name": self.email_template_name,
            "subject_template_name": self.subject_template_name,
            "request": self.request,
            "html_email_template_name": self.html_email_template_name,
            "extra_email_context": self.extra_email_context,
        }
        form.save(**opts)
        return super().form_valid(form)


# INTERNAL_RESET_SESSION_TOKEN = '_password_reset_token'


@csrf_exempt
def set_password_custom(request, **kwargs):
    password_reset_url = get_object_or_404(PasswordResetToken, uid=kwargs.get("token"))
    language = translation.get_language_from_request(request)
    if "?l=" in password_reset_url.token:
        language = password_reset_url.token.split("l=")[1]
    if language not in ["en", "tr"]:
        language = "tr"
    translation.activate(language)
    request.session[LANGUAGE_SESSION_KEY] = language
    request.LANGUAGE_CODE = translation.get_language()
    return HttpResponseRedirect(password_reset_url.token)


class PeerBiePasswordResetConfirmView(PasswordContextMixin, FormView):
    form_class = SetPasswordForm
    post_reset_login = False
    post_reset_login_backend = None
    reset_url_token = "set-password"
    success_url = reverse_lazy("password_reset_complete")
    template_name = "registration/password_reset_confirm.html"
    title = _("Enter new password")
    token_generator = default_token_generator

    @method_decorator(sensitive_post_parameters())
    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        assert "uidb64" in kwargs and "token" in kwargs

        language = translation.get_language_from_request(self.request)
        # if '?l=' in password_reset_url:
        #     language = password_reset_url.split('l=')[1]
        translation.activate(language)
        self.request.LANGUAGE_CODE = translation.get_language()
        self.validlink = False
        self.user = self.get_user(kwargs["uidb64"])

        if self.user is not None:
            try:
                if self.user.profile:
                    language = self.user.profile.language.code
                    if language not in ["en", "tr"]:
                        language = "tr"
                    translation.activate(language)
                    self.request.session[LANGUAGE_SESSION_KEY] = language
                    self.request.LANGUAGE_CODE = language
            except:
                pass
            token = kwargs["token"]
            if token == self.reset_url_token:
                session_token = self.request.session.get(INTERNAL_RESET_SESSION_TOKEN)
                if self.token_generator.check_token(self.user, session_token):
                    # If the token is valid, display the password reset form.
                    self.validlink = True
                    return super().dispatch(*args, **kwargs)
            else:
                if self.token_generator.check_token(self.user, token):
                    # Store the token in the session and redirect to the
                    # password reset form at a URL without the token. That
                    # avoids the possibility of leaking the token in the
                    # HTTP Referer header.
                    self.request.session[INTERNAL_RESET_SESSION_TOKEN] = token
                    redirect_url = self.request.path.replace(
                        token, self.reset_url_token
                    )
                    return HttpResponseRedirect(redirect_url)

        # Display the "Password reset unsuccessful" page.
        return self.render_to_response(self.get_context_data())

    def get_user(self, uidb64):
        try:
            # urlsafe_base64_decode() decodes to bytestring
            uid = urlsafe_base64_decode(uidb64).decode()
            user = UserModel._default_manager.get(pk=uid)
        except (
            TypeError,
            ValueError,
            OverflowError,
            UserModel.DoesNotExist,
            ValidationError,
        ):
            user = None
        return user

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.user
        return kwargs

    def form_valid(self, form):
        user = form.save()
        del self.request.session[INTERNAL_RESET_SESSION_TOKEN]
        if self.post_reset_login:
            auth_login(self.request, user, self.post_reset_login_backend)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.validlink:
            context["validlink"] = True
        else:
            context.update(
                {
                    "form": None,
                    "title": _("Password reset unsuccessful"),
                    "validlink": False,
                }
            )
        return context


class UnsubscribeView(TemplateView):
    template_name = "registration/unsubscribe_form.html"

    def get_context_data(self, **kwargs):
        context = super(UnsubscribeView, self).get_context_data(**kwargs)
        context.update(
            {
                "email": self.request.GET.get("email_id", "")
                or self.request.GET.get("email", "")
            }
        )
        return context

    def post(self, request, *args, **kwargs):
        email = request.POST.get("email")
        users = User.objects.filter(email=email)
        for user in users:
            if user and user.profile:
                user.profile.unsubscribe_mails = True
                user.profile.save()
        messages.success(request, "Abonelik iptali Başarılı")
        return self.get(request, *args, **kwargs)


class PeerBieEmailConfirmView(TemplateView):
    template_name = "registration/email_verification_done.html"
    token_generator = default_token_generator

    @method_decorator(sensitive_post_parameters())
    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        assert "uidb64" in kwargs and "token" in kwargs

        language = translation.get_language_from_request(self.request)
        translation.activate(language)
        self.request.LANGUAGE_CODE = translation.get_language()
        self.validlink = False
        self.user = self.get_user(kwargs["uidb64"])

        if self.user is not None:
            try:
                if self.user.profile:
                    language = self.user.profile.language.code
                    if language not in ["en", "tr"]:
                        language = "tr"
                    translation.activate(language)
                    self.request.session[LANGUAGE_SESSION_KEY] = language
                    self.request.LANGUAGE_CODE = language
            except:
                pass
            token = kwargs["token"]

            if self.token_generator.check_token(self.user, token):
                # Store the token in the session and redirect to the
                # password reset form at a URL without the token. That
                # avoids the possibility of leaking the token in the
                # HTTP Referer header.
                self.validlink = True
                verify_email.delay(self.user.id)
                # redirect_url = self.request.path.replace(token, self.reset_url_token)
                # return HttpResponseRedirect(redirect_url)

        # Display the "Password reset unsuccessful" page.
        return self.render_to_response(self.get_context_data())

    def get_user(self, uidb64):
        try:
            # urlsafe_base64_decode() decodes to bytestring
            uid = urlsafe_base64_decode(uidb64).decode()
            user = UserModel._default_manager.get(pk=uid)
        except (
            TypeError,
            ValueError,
            OverflowError,
            UserModel.DoesNotExist,
            ValidationError,
        ):
            user = None
        return user

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if self.validlink:
            context.update(
                {
                    "form": None,
                    "title": _("Email Verification Success"),
                    "message": _("You have successfully verified the email."),
                    "validlink": False,
                }
            )
        else:
            context.update(
                {
                    "form": None,
                    "title": _("Email Verification unsuccessful"),
                    "message": _(
                        "Please check the link. The verification link is broken or expired."
                    ),
                    "validlink": False,
                }
            )
        return context


class UserSampleResponseView(BaseView):
    """Docstring."""

    def get(self, request, username, network_uid, slug):
        """Get the user's details"""
        import json
        import pika

        profile = get_object_or_404(Profile, uid=username)
        user = profile.user
        # network = get_object_or_404(Network, pk=network_uid)
        if slug == "forgot-start-day":
            message = _(
                "Good Morning %(user)s! Forgot to start your day?"
                % {"user": profile.get_full_name}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": "",
                    "slug": "forgot-start-day",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "create-todo-tasks":
            message = _(
                "Good Morning %(user)s! Add some tasks?"
                % {"user": profile.get_full_name}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": "",
                    "slug": "create-todo-tasks",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "start-day-done":
            message = _(
                "Good Morning %(user)s! Great start :-)"
                % {"user": profile.get_full_name}
            )
            message2 = _(
                "%(user)s, you have %(count)s tasks today"
                % {"user": profile.get_full_name, "count": 10}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": message2,
                    "slug": "start-day-done",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "pending-tasks-complete":
            message = _(
                "Good Afternoon %(user)s! Forgot to complete tasks?"
                % {"user": profile.get_full_name}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": "",
                    "slug": "pending-tasks-complete",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "tasks-completed":
            message = _(
                "Good Afternoon %(user)s! Going great so far!"
                % {"user": profile.get_full_name}
            )
            message2 = _(
                "%(user)s, you have %(count)s tasks today"
                % {"user": profile.get_full_name, "count": 10}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": message2,
                    "slug": "tasks-completed",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "forgot-end-day":
            message = _(
                "Good Evening %(user)s! Forgot to End Day?"
                % {"user": profile.get_full_name}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": "",
                    "slug": "forgot-end-day",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "congrats-end-day":
            message = _(
                "Good Evening %(user)s! Great Job!" % {"user": profile.get_full_name}
            )
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": "",
                    "slug": "congrats-end-day",
                    "networkId": str(network_uid),
                }
            )
        elif slug == "tomorrow-tasks":
            message = _(
                "%(user)s, you have %(count)s tasks tomorrow!"
                % {"user": profile.get_full_name, "count": 10}
            )
            message2 = _("%(user)s, good night!" % {"user": profile.get_full_name})
            body = json.dumps(
                {
                    "type": "custom-message",
                    "message": message,
                    "userId": user.id,
                    "message2": message2,
                    "slug": "tomorrow-tasks",
                    "networkId": str(network_uid),
                }
            )
        else:
            raise ErrorBadRequest("Invalid request")

        parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
        connection = pika.BlockingConnection(parameters)
        channel = connection.channel()
        channel.queue_declare(
            queue="socketio-queue", durable=True, exclusive=False, auto_delete=False
        )
        channel.basic_publish(exchange="", routing_key="socketio-queue", body=body)
        connection.close()
        return JsonResponse({"success": True, "data": {}}, status=200)


class SocialAppSignupView(BaseView):
    """
    Helper API to support sign up using google/apple for mobile APPs
    params: access_token
    url: users/signup-by-token/<google-oauth2>/

    """

    fields = [
        {
            "name": "access_token",
            "required": True,
            "description": "Access toke on google/apple",
            "schema": coreschema.String(),
        },
        {
            "name": "backend",
            "required": True,
            "description": "google-oauth2/apple",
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

    permission_classes = (AllowAny,)
    serializer_class = ProfileSerializer

    allowed_methods = ["post"]

    @method_decorator(psa("social:complete"))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)

    def post(self, request, backend):
        token = request.data.get("access_token")
        if not token:
            return Response(
                {"error": "access_token is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            user = request.backend.do_auth(token)
        except AuthForbidden:
            return Response(
                {"error": "Invalid access_token"}, status=status.HTTP_400_BAD_REQUEST
            )
        except AuthFailed:
            return Response(
                {"error": "Token validation failed"}, status=status.HTTP_400_BAD_REQUEST
            )
        except AuthAlreadyAssociated:
            return Response(
                {"error": "This account is already in use"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if user:
            profile = Profile.objects.get(user=user)
            refresh = RefreshToken.for_user(user)
            data = ProfileSerializer(instance=profile).data
            data["refresh"] = str(refresh)
            data["access"] = str(refresh.access_token)
            data["expires"] = (datetime.now() + refresh.access_token.lifetime).strftime(
                "%Y-%m-%d %H:%M:00+0000"
            )

            return Response(data, status=status.HTTP_200_OK)

        return Response(
            {"error": "Error in processing the request"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    

class AIAgentsListView(BaseView):
    """
    API to get the list of AI agents available in the system.
    """

    serializer_class = AgentProfileSerializer

    def get(self, request, format=None):
        """Get the list of  user types defined in the system."""
        queryset = Profile.objects.filter(is_ai_agent=True, ai_agent_config__isnull=False)
        network_id = request.query_params.get("network_id", None)
        if network_id:
            network = Network.objects.filter(uid=network_id).first()
            if not network:
                return Response(
                    {"error": "Invalid network_id"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            else:
                member = Member.objects.filter(network=network, user=request.user).first()
                if not member:
                    return Response(
                        {"error": "User is not a member of the network"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                members = Member.objects.filter(network=network, user__in=queryset.values_list("user", flat=True))
                queryset = queryset.filter(user__in=members.values_list("user", flat=True))
        return self.paginate(queryset)