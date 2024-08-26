import re
import logging
import time
import jwt
from random import randint
from datetime import datetime, timedelta
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

# from django.contrib.auth.forms import UserCreationForm
# from django.contrib.auth.password_validation import validate_password
from coreapi import Field

from django.views.generic import View as GenericView
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from django.core.mail import EmailMessage
from django.template.loader import get_template

from django.utils.translation import ugettext as _
from django.utils import translation
from django.shortcuts import render
from django.contrib.auth.models import User
from django.db.models import Q
from django.conf import settings
from rest_framework.schemas import AutoSchema
from validate_email import validate_email

from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from api.views import BaseView
from api.exceptions import ErrorBadRequest
from geo.models import Locale, City, Country
from users.forms import UserSignupForm
from users.models import (
    Profile,
    ContactInformation,
    PartnerStackProfile,
    EmailValidation,
)
from generic.models import Invite
from notifications.models import InAppNotificationType

from users.serializers import ProfileSerializer
from networks.tasks import membership_verification_sms
from rest_framework_simplejwt.tokens import RefreshToken
from users.tasks import send_verification_email
from payments.models import CouponCode
from users.tasks import send_welcome_email

logger = logging.getLogger("user registration")

platform_list = [
    "WEB",
    "IPHONE",
    "ANDROID",
    "EXTERNAL",
    "WEB-AND",
    "WEB-IPHONE",
    "BULK",
    "MOBILE-WEB",
]
ANDROID_PATTERN = re.compile(r"Android")
IPHONE_PATTERN = re.compile(r"iPhone|iPad")


class RegistrationView(BaseView):
    """
    Endpoint for new users to sign up to system.

    url: alpha/accounts/signup/

    form: users.forms.SimpleRegistrationForm
    """

    #
    # Utility methods
    #
    permission_classes = (AllowAny,)

    fields = [
        {
            "name": "username",
            "required": False,
            "description": "Username",
            "schema": coreschema.String(),
        },
        {
            "name": "phone_number",
            "required": False,
            "description": "Phone Number",
            "schema": coreschema.String(),
        },
        {
            "name": "city",
            "required": False,
            "description": "City Uid",
            "schema": coreschema.String(),
        },
        {
            "name": "platform",
            "required": False,
            "description": "Platform",
            "schema": coreschema.String(),
        },
        {
            "name": "country",
            "required": False,
            "description": "Country Uid",
            "schema": coreschema.String(),
        },
        {
            "name": "language",
            "required": False,
            "description": "Language",
            "schema": coreschema.String(),
        },
        {
            "name": "appsumo",
            "required": False,
            "description": "Appsumo code",
            "schema": coreschema.String(),
        },
        {
            "name": "payment_method_id",
            "required": False,
            "description": "Payment Method uid",
            "schema": coreschema.String(),
        },
        {
            "name": "partnerstack",
            "required": False,
            "description": "Partnerstack login",
            "schema": coreschema.String(),
        },
        {
            "name": "password",
            "required": True,
            "description": "Password",
            "schema": coreschema.String(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    @property
    def mapped_post_data(self):
        """
        Maps app-friendly keys to form-friendly ones.
        """
        data = self.data
        captcha_id = data.get("captcha_id", None)
        captcha_value = data.get("captcha_value", None)

        data["captcha_0"] = captcha_id
        data["captcha_1"] = captcha_value

        if "username" not in data:
            if "phone_number" not in data and "email" not in data:
                raise ErrorBadRequest(_("Invalid request"))
            if "phone_number" in data:
                if User.objects.filter(username=data["phone_number"]).exists():
                    raise ErrorBadRequest(
                        _("A user with that phone number already exists.")
                    )
                data["username"] = data["phone_number"]
            else:
                if User.objects.filter(username=data["email"]).exists():
                    raise ErrorBadRequest(_("A user with that email already exists."))
                data["username"] = data["email"]

        return data

    def post(self, request):
        """
        Process the form sent by the app.

        """
        user_agent = request.META.get("HTTP_USER_AGENT", "")
        city_uid = self.mapped_post_data.get("city", None)
        platform = self.mapped_post_data.get("platform", None)

        country = self.mapped_post_data.get("country", None)
        language = self.mapped_post_data.get("language", None)
        phone_number = self.mapped_post_data.get("phone_number", None)
        appsumo_code = self.data.get("appsumo", None)
        f6s_code = self.data.get("f6s_code", None)
        ces_code = self.data.get("ces", None)
        payment_method = self.data.get("payment_method_id", None)
        partnerstack = self.data.get("partnerstack", None)
        city = None
        email = None

        if f6s_code and not payment_method:
            raise ErrorBadRequest(_("Missing payment details for code redemption"))
        if ces_code and not payment_method:
            raise ErrorBadRequest(_("Missing payment details for code redemption"))
        if (
            appsumo_code
            and not CouponCode.objects.filter(
                code=appsumo_code, active=True, coupon_type=CouponCode.APPSUMO
            ).exists()
        ):
            raise ErrorBadRequest(_("Invalid appsumo code"))
        if (
            f6s_code
            and not CouponCode.objects.filter(
                code=f6s_code, active=True, coupon_type=CouponCode.F6S
            ).exists()
        ):
            raise ErrorBadRequest(_("Invalid F6S code"))
        if (
            ces_code
            and not CouponCode.objects.filter(
                code=ces_code, active=True, coupon_type=CouponCode.CES
            ).exists()
        ):
            raise ErrorBadRequest(_("Invalid CES code"))
        if platform and platform not in platform_list:
            raise ErrorBadRequest(_("Specified platform is not found"))

        if city_uid:
            if not City.objects.filter(uid=city_uid).exists():
                raise ErrorBadRequest(_("Specified location not found"))
            else:
                city = City.objects.get(uid=city_uid)
        if country:
            if not Country.objects.filter(uid=country).exists():
                raise ErrorBadRequest(_("Specified country not found"))
            else:
                country = Country.objects.get(uid=country)
        if language:
            if not Locale.objects.filter(id=language).exists():
                raise ErrorBadRequest(_("Specified language not found"))
            else:
                language = Locale.objects.get(id=language)
        password = self.data.get("password") or self.data.get("password1")
        user_form = UserSignupForm(data=self.data)
        if not user_form.is_valid():
            raise ErrorBadRequest(user_form.errors)
        new_user = User.objects.create(
            username=self.data["username"], password=password
        )
        new_user.set_password(password)
        if validate_email(self.data["username"]):
            email = new_user.email = self.data["username"]
        new_user.save()
        profile = Profile.objects.get(user=new_user)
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
            code.activate(new_user)
            profile.source = Profile.Sources.APPSUMO.value
        elif f6s_code and payment_method:
            code = CouponCode.objects.filter(
                code=f6s_code, active=True, coupon_type=CouponCode.F6S
            ).first()
            if code:
                success, response = code.activate(new_user, payment_method)
                profile.source = Profile.Sources.F26.value
                if not success:
                    new_user.delete()
                    raise ErrorBadRequest(_(response))

        elif ces_code and payment_method:
            code = CouponCode.objects.filter(
                code=ces_code, active=True, coupon_type=CouponCode.CES
            ).first()
            if code:
                success, response = code.activate(new_user, payment_method)
                profile.source = Profile.Sources.CES.value
                if not success:
                    new_user.delete()
                    raise ErrorBadRequest(_(response))

        logger.info("profile: %s", str(profile))
        # logger.info('user_agent :%s', user_agent)

        if ContactInformation.objects.filter(
            Q(user_contact__user__isnull=True),
            Q(email=new_user.username)
            | Q(phone1=new_user.username)
            | Q(email=new_user.email),
        ).exists():
            contact = ContactInformation.objects.filter(
                Q(user_contact__user__isnull=True),
                Q(email=new_user.username)
                | Q(phone1=new_user.username)
                | Q(email=new_user.email),
            )[0]
            profile.contact = contact
            contact.user = new_user
            contact.save()

        if platform:
            profile.user_platform = platform
        else:
            if ANDROID_PATTERN.search(user_agent):
                profile.user_platform = "ANDROID"
            elif IPHONE_PATTERN.search(user_agent):
                profile.user_platform = "IPHONE"
            else:
                profile.user_platform = "WEB"
        if city:
            profile.city = city
            if city.timezone:
                profile.timezone = city.timezone.name
        else:
            city = City.objects.filter(country=country, timezone__isnull=False).first()
            if city:
                profile.timezone = city.timezone.name

        if country:
            profile.country = country
        if language:
            profile.language = language
        else:
            languages = (
                Locale.objects.filter(
                    id__in=country.locales.filter(closest__isnull=False).values_list(
                        "closest", flat=True
                    )
                )
                if country
                else None
            )
            if languages and Locale.objects.get(lcid="en-us") in languages:
                profile.language = Locale.objects.get(lcid="en-us")
            elif languages:
                profile.language = languages[0]
        if phone_number:
            profile.phone_number = phone_number
        profile.save()

        # Do some work on inviation
        if Invite.objects.filter(
            method_value=new_user.username, state=Invite.States.ACTIVE.value
        ).exists():
            invite = (
                Invite.objects.filter(
                    method_value=new_user.username, state=Invite.States.ACTIVE.value
                )
                .order_by("created")
                .first()
            )
            # if invite:
            #     reward_trigger = RewardTrigger.objects.get(slug='signup-invite')
            #     Reward.assign_to_user(user=invite.invited_user, credit_value=reward_trigger.amount,
            #                           reward_trigger=reward_trigger)

            Invite.objects.filter(
                method_value=new_user.username, state=Invite.States.ACTIVE.value
            ).update(**{"state": Invite.States.ARCHIVED.value, "user": new_user})
            Invite.objects.filter(
                method_value=new_user.username, state=Invite.States.ACTIVE.value
            ).update(user=new_user)
            inappnotification_type = InAppNotificationType.objects.get(
                slug="invitee-joins"
            )
            if invite.context == Invite.ContextTypes.NETWORK.value and invite.network:
                invite.create_inappnotifications(inappnotification_type, new_user)

        refresh = RefreshToken.for_user(new_user)
        data = ProfileSerializer(instance=profile).data
        data["refresh"] = str(refresh)
        data["access"] = str(refresh.access_token)
        data["expires"] = (datetime.now() + refresh.access_token.lifetime).strftime(
            "%Y-%m-%d %H:%M:00+0000"
        )
        lang = request.POST.get("l")
        # if email:
        #     send_welcome_email.delay(
        #         str(profile.user.id),
        #         self.network.uid if self.network else None,
        #         password,
        #         country=None,
        #         lang=lang,
        #     )

        return Response(data)


class PreSignUpView(BaseView):

    permission_classes = (AllowAny,)
    schema = ManualSchema(
        fields=[
            coreapi.Field(
                "platform", required=True, location="path", schema=coreschema.String()
            ),
            coreapi.Field(
                "country_code",
                required=True,
                location="path",
                schema=coreschema.String(),
            ),
            coreapi.Field(
                "phone", required=True, location="path", schema=coreschema.String()
            ),
            coreapi.Field(
                "email", required=True, location="path", schema=coreschema.String()
            ),
        ]
    )

    def post(self, request):
        platform = self.data.get("platform", None)
        if platform and platform not in platform_list:
            raise ErrorBadRequest(_("Specified platform is not found"))
        platform = "web" if platform and "WEB" in platform else "phone"
        country_code = self.data.get("country_code", None)
        phone_number = self.data.get("phone", None)
        email = self.data.get("email", None)
        if email:
            platform = "web"
        if platform == "phone":
            if not (phone_number and country_code):
                raise ErrorBadRequest(_("Invalid Phone number"))
            else:
                phone_number = country_code + phone_number
                if User.objects.filter(username=phone_number.replace("+", "")).exists():
                    raise ErrorBadRequest(_("User with phone number already exists"))
                if not phone_number.startswith("+"):
                    phone_number = "+" + phone_number
            verification_code = str(randint(100000, 999999))
            print(verification_code)
            message = _(
                "Verification code is  %s for your signup request on PeerBie"
                % verification_code
            )

            result = membership_verification_sms(message, phone_number)
            return Response(
                {
                    "status": result["status"],
                    "verificationCode": "%s" % str(verification_code),
                    "validatePeriod": 15,
                    "message": result["message"],
                }
            )
        else:
            if not email:
                raise ErrorBadRequest(_("Invalid email"))
            if not validate_email(email):
                raise ErrorBadRequest(
                    _("Please provide a valid email adddress. (validation failed)")
                )
            if User.objects.filter(Q(username=email) | Q(email=email)).exists():
                raise ErrorBadRequest(_("User with email already exists"))
            from django.utils.safestring import mark_safe

            language = self.data.get("l")
            if language:
                translation.activate(language)
            if language and "tr" in language:
                peerbie_url = "https://tr.peerbie.com/"
            else:
                peerbie_url = '"https://peerbie.com/'
            # EmailValidation.objects.filter(email=email).delete()
            email_verification = EmailValidation(
                email=email, expiry=datetime.now() + timedelta(minutes=20)
            )
            email_verification.save()
            email_verification = EmailValidation.objects.get(uid=email_verification.uid)

            verify_link = "https://api.peerbie.com/alpha/email_verify/?token=%s" % str(
                email_verification.uid
            )

            from django.utils.safestring import mark_safe

            context = {
                "subject": _("Membership, email verification"),
                "full_name": _("Hello,"),
                "welcome_to": _("Welcome to PeerBie"),
                "recieved_request": _("We received your request to join PeerBie "),
                "confirm_text": _(
                    "Please confirm your email address by clicking on the button below"
                ),
                "confirm": _("Click here to confirm"),
                "thanks": _("- Thanks"),
                "find_more": _(
                    "By the way if you're wondering where you can find more of this"
                ),
                "visit": mark_safe(_("visit %(peerbie_url)s ") % {"peerbie_url": ""}),
                "peerbie_url": peerbie_url,
                "verification_link": verify_link,
                "footer": _("Sent by Peerbie app %(email)s ")
                % {"email": settings.DEFAULT_FROM_EMAIL},
            }

            from_email = "no-reply@peerbie.com"
            message = get_template("email/email_verification.html").render(context)
            if (
                self.network
                and str(self.network.uid) == "9405571b-8df0-4ea6-80cf-5a4ff294874b"
            ):
                message = get_template("email/bucep_email_verification.html").render(
                    context
                )

            msg = EmailMessage(
                context.get("subject"), message, to=[email], from_email=from_email
            )
            msg.content_subtype = "html"
            msg.send()
            return Response(
                {
                    "status": "Success",
                    "verificationCode": "000000",
                    "validatePeriod": 15,
                    "message": "Email Sent successfully",
                }
            )
            # return Response({'status': "sucess", 'validatePeriod': 15, 'message': "Email Sent successfully"})


class CheckUserView(BaseView):
    permission_classes = (AllowAny,)

    fields = [
        {
            "name": "country_code",
            "required": True,
            "description": "Country Code",
            "schema": coreschema.String(),
        },
        {
            "name": "phone_number",
            "required": True,
            "description": "Phone Number",
            "schema": coreschema.String(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    def post(self, request):
        country_code = self.data.get("country_code", None)
        phone_number = self.data.get("phone", None)
        if not (phone_number and country_code):
            raise ErrorBadRequest(_("Invalid Phone number"))
        else:
            phone_number = country_code + phone_number
            if User.objects.filter(username=phone_number.replace("+", "")).exists():
                message = _("User with phone number already exists")
            else:
                message = _("User doesn't exists")

        return Response({"message": message})


class PatnerStackSignUpView(BaseView):
    permission_classes = (AllowAny,)

    fields = [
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
            "name": "email",
            "required": False,
            "description": "Email",
            "schema": coreschema.String(),
        },
        {
            "name": "ps",
            "required": False,
            "description": "PartnerStack",
            "schema": coreschema.Boolean(),
        },
        {
            "name": "phone",
            "required": False,
            "description": "Phone",
            "schema": coreschema.String(),
        },
        {
            "name": "org",
            "required": False,
            "description": "org",
            "schema": coreschema.String(),
        },
        {
            "name": "no_emp",
            "required": False,
            "description": "No of employees",
            "schema": coreschema.String(),
        },
        {
            "name": "call_me",
            "required": False,
            "description": "Call Me",
            "schema": coreschema.String(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    def post(self, request):
        first_name = self.data.get("first_name", "")
        last_name = self.data.get("last_name", "")
        email = self.data.get("email", "")
        partnerstack = self.data.get("ps", False)
        phone = self.data.get("phone", "")
        org = self.data.get("org", "")
        no_emp = self.data.get("no_emp", "")
        call_me = self.data.get("call_me", "")

        if email and not PartnerStackProfile.objects.filter(email=email).exists():
            profile = PartnerStackProfile(
                email=email, first_name=first_name, last_name=last_name
            )
            profile.save()

        if partnerstack and partnerstack in [True, "true", "TRUE", "True"]:
            subject = "PartnerStack Demo request by %s" % email
        else:
            subject = "Demo request by %s" % email
        body = (
            "There is a new demo request from %(first_name)s %(last_name)s with email: %(email)s\
        Additional Information Phone: %(phone)s, Organisation: %(org)s, \
        Number of Employees: %(no_emp)s, Call me: %(call_me)s"
            % {
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "phone": phone,
                "org": org,
                "no_emp": no_emp,
                "call_me": "Yes" if call_me == "true" else "No",
            }
        )

        from_email = settings.DEFAULT_FROM_EMAIL
        msg = EmailMessage(
            subject, body, to=["sales@peerbie.com"], from_email=from_email
        )
        # msg.content_subtype = 'html'
        msg.send()
        return Response({"status": "success"})


class EmailVerification(GenericView):
    initial = {"key": "value"}
    template_name = "email_verification.html"

    @method_decorator(csrf_exempt)
    def dispatch(self, request, *args, **kwargs):
        lang = request.GET.get("l") or request.POST.get("l")
        if lang:
            translation.activate(lang)
        return super(EmailVerification, self).dispatch(request, *args, **kwargs)

    def get(self, request, *args, **kwargs):
        token = request.GET.get("token")
        verified = False
        message = _("Sorry Invalid link.")
        success = False
        if not token:
            result = {
                "success": True,
                "message": "Please send a valid token",
                "verified": False,
            }
            return render(request, self.template_name, result)
        try:
            email_validation = EmailValidation.objects.filter(uid=token).first()
        except:
            email_validation = None
        if email_validation:
            if email_validation.expiry >= datetime.now():
                user = User.objects.filter(username=email_validation.email).first()
                if user and user.profile:
                    user.profile.email_verified = True
                    user.profile.save()
                    message = _("Your email is successfully verified.")
                    success = True
                    verified = True
            else:
                message = _("Sorry, Verification link expired")
                success = False
            email_validation.delete()
        else:
            message = _("Sorry Invalid link.")
            success = False

        result = {"success": success, "message": message, "verified": verified}
        return render(request, self.template_name, result)