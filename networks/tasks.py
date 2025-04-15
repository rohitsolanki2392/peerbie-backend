import json
import time
import logging
import requests
from random import randint
from datetime import datetime, timedelta

# from django.template.defaultfilters import date

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials

from twilio.rest import Client, TwilioException
import peerbie.celery as peerbie_celery

from django.utils.translation import ugettext as _
from django.db import transaction, IntegrityError
from django.db.models.signals import post_save
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.utils import timezone
from django.db.models import Q
from django.core.cache import cache
from djangorestframework_camel_case.util import camelize

from django.utils import translation
from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import get_template
from networks.models import Member, Network, push_to_queue, notify_verification
from notifications.models import InAppNotificationType, InAppNotifications
from payments.models import RewardTrigger, Reward
from posts.models import Post
from posts.serializers import PostSerializer
from users.models import IdentityProvider, Profile
from utils.oauth import googleoauth, msoauth
from issues.models import ToDo, Project
from issues.serializers import ToDoSerializer, ProjectSerializer

try:
    from django_replicated.decorators import use_slave
except:

    def use_slave(fn):
        """dummy fn"""

        def inner(*args):
            fn(*args)

        return inner


TWILIO_NO = settings.TWILIO_NO
TWILIO_ACCOUNT_SID = settings.TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN = settings.TWILIO_AUTH_TOKEN


GOOGLE_OAUTH_CLIENT_ID = settings.GOOGLE_OAUTH_CLIENT_ID
GOOGLE_OAUTH_CLIENT_SECRET = settings.GOOGLE_OAUTH_CLIENT_SECRET
GOOGLE_OAUTH_SCOPE = "+".join(settings.GOOGLE_OAUTH_SCOPE)
GOOGLE_WEBHOOK_URL = settings.GOOGLE_WEBHOOK_URL

BASE_URL = settings.BASE_URL


logger = logging.getLogger("networks.tasks")


@peerbie_celery.app.task
def membership_verification_email(context, email, network_uid):
    # subject = "Membership, email verification"

    message = get_template("email/email_verification.html").render(context)
    if str(network_uid) == "9405571b-8df0-4ea6-80cf-5a4ff294874b":
        message = get_template("email/bucep_email_verification.html").render(context)
    msg = EmailMessage(context.get("subject"), message, to=[email], from_email=settings.DEFAULT_FROM_EMAIL)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def membership_invite_email(context, email):

    message = get_template("email/membership_invite_email.html").render(context)
    msg = EmailMessage(context.get("subject"), message, to=[email], from_email=settings.DEFAULT_FROM_EMAIL)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def membership_verification_sms(message, phone_number):
    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        message = client.api.account.messages.create(
            body=message,
            to=phone_number,  # Replace with your phone number
            from_=TWILIO_NO,
        )  # Replace with your Twilio number
        return {"status": "success", "message": "Text message sent successfully"}
    except TwilioException as e:
        return {"status": "failed", "message": e.msg}


@peerbie_celery.app.task
def update_membership(member_uid):
    for i in settings.LANGUAGES:
        translation.activate(i[0])
        if Member.objects.filter(uid=member_uid).exists():
            member = Member.objects.select_related("user", "member_role", "member_role__role").get(uid=member_uid)
            if hasattr(member.user, "profile") and member.member_role and member.member_role.role:
                formatted_role = "formatted_role_" + i[0]
                resp = member.member_role.role.summarized_for_user(member.user, member)
                setattr(member, formatted_role, resp["formattedRole"])
                primary_role = "primary_role_" + i[0]
                setattr(member, primary_role, resp["primaryRole"])
                member.save()
                member.network.delete_from_cache()
                print("Saving %s : %s" % (member.user, member.network_id))
            else:
                print("Member has no profile and role.. skipping save.. ")
        else:
            print("Member is found in db.. skipping save.. ")


@peerbie_celery.app.task
def verify_member(member_uid):
    from .models import push_to_queue, UUIDEncoder
    from users.serializers import UserSerializer
    from uuid import UUID

    member = Member.objects.get(uid=member_uid)
    member.state = Member.States.Active.value
    member.save()
    member.network.delete_from_cache()

    data = UserSerializer(instance=member.user, network=member.network).data
    membership = {}
    membership["formatted_role"] = member.formatted_role
    membership["primary_role"] = member.primary_role
    membership["member_id"] = str(UUID(str(member.uid)))
    data["membership"] = membership

    body = json.dumps({"type": "verification", "user": data}, cls=UUIDEncoder)

    push_to_queue(body)

    post = None
    if member.network.welcome and member.state == Member.States.Active.value:
        post = Post.create_welcome_post(member)

    inappnotification_type = InAppNotificationType.objects.get(slug="new-network-member")
    if not InAppNotifications.objects.filter(
        content_type=ContentType.objects.get_for_model(Member),
        content_uid=member.uid,
        inappnotification_type=inappnotification_type,
    ).exists():
        member.create_inappnotifications(inappnotification_type, user=member.user, post=post)
    member.delete_from_cache()
    member.user.profile.delete_from_cache()
    if member.network.points_earning:
        if RewardTrigger.objects.filter(
            context_uid=str(member.network.uid),
            trigger="network-join",
            context=RewardTrigger.Contexts.NETWORK.value,
        ).exists():
            reward_trigger = RewardTrigger.objects.filter(
                context_uid=str(member.network.uid),
                trigger="network-join",
                context=RewardTrigger.Contexts.NETWORK.value,
            ).first()
            Reward.assign_to_user(
                user=member.user,
                reward_trigger=reward_trigger,
                context=RewardTrigger.Contexts.NETWORK.value,
                member=member,
                condition_table=member,
            )


@peerbie_celery.app.task
def update_notification_last_read(member_uid=None, user_id=None):
    if user_id:
        user = User.objects.get(id=user_id)
        Profile.objects.filter(user=user).update(notifications_last_seen=datetime.now())
    elif member_uid:
        Member.objects.filter(uid=member_uid).update(notifications_last_seen=datetime.now())


@peerbie_celery.app.task
def send_welcome_mail(email, language="tr"):

    template_name = "email/email_template.html"
    subject = "PeerBie MyWork’eHoşgeldin!"
    image1 = "https://media.peerbie.com/static/img/welcome_mail_1.png"
    image2 = "https://media.peerbie.com/static/img/welcome_mail_2.png"
    btn_text = "ŞimdiBaşla"
    en = language == "en"
    if en:
        subject = "Welcome to PeerBie MyWork!"
        image2 = "https://media.peerbie.com/static/img/welcome_mail_2_en.png"
        btn_text = "Start now"

    data = {
        "en": en,
        "email": email,
        "title_message": subject,
        "message_body1": "",
        "message_body2": "",
        "btn_text": btn_text,
        "btn_url": settings.WEB_URL,
        "image1": image1,
        "image2": image2,
    }
    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=[email], from_email=settings.DEFAULT_FROM_EMAIL)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def send_new_network_mail(network_name, admin_name, admin_phone, admin_email):

    to_email = ["sales@peerbie.com"]

    template_name = "email/email_template.html"
    subject = "New customer account"

    data = {
        "Network Name:": network_name,
        "Admin Name:": admin_name,
        "Admin Phone Number :": admin_phone,
        "Admin Email Address:": admin_email,
    }
    message = ""
    for key, value in data.items():
        message += "{0} {1} <br>".format(key, value)
    data = {"en": True, "title_message": subject, "message_body1": message}

    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=settings.DEFAULT_FROM_EMAIL)
    msg.content_subtype = "html"
    msg.send()


def send_active_users_mail(member_queryset, to_email, subject, bcc=[]):
    template_name = "email/active_users.html"
    members = member_queryset.values(
        "network_id",
        "network__name",
        "user__username",
        "user__first_name",
        "user__last_name",
    ).order_by("network__name")
    subject = "Active users {}".format(subject)
    data = {"members": members, "title_message": subject}
    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=settings.DEFAULT_FROM_EMAIL, bcc=bcc)
    msg.content_subtype = "html"
    msg.send()


# ************************* USER PROVISIONING ************************* #


def get_creds(network_id, provider):
    """Get the token from db"""
    creds = None
    spt = None
    if provider == "azure":
        provider = IdentityProvider.Providers.AZURE_AD.value
        if IdentityProvider.objects.filter(network_id=network_id, provider=provider).exists():
            spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
            token_info = spt.token_info
            # If there are no (valid) credentials available, let the user log in.
            expires_in = datetime.strptime(token_info["expiry"], "%Y-%m-%dT%H:%M:%S")
            if not token_info or expires_in < datetime.now():
                if token_info["refresh_token"]:
                    token = token_info["refresh_token"]
                    token_info = msoauth.refresh_token(token)

                    spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
                    creds = spt.token_info
                    creds["expiry"] = (datetime.now() + timedelta(seconds=token_info["expires_in"])).strftime(
                        "%Y-%m-%dT%H:%M:%S"
                    )
                    creds["token"] = token_info["access_token"]
                    creds["access_token"] = token_info["access_token"]
                    spt.token_info = creds
                    spt.save()
                else:
                    raise ValueError("Not authenticated!")
            else:
                creds = token_info
    else:
        provider = IdentityProvider.Providers.GOOGLE.value
        if IdentityProvider.objects.filter(network_id=network_id, provider=provider).exists():
            spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
            token_info = spt.token_info
            token_info.update(
                {
                    "client_id": GOOGLE_OAUTH_CLIENT_ID,
                    "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
                }
            )
            creds = Credentials.from_authorized_user_info(token_info, GOOGLE_OAUTH_SCOPE)
            # If there are no (valid) credentials available, let the user log in.
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    token = creds.refresh_token
                    token_info = googleoauth.refresh_token(GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET, token)

                    spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
                    new_token = spt.token_info
                    new_token["expiry"] = (datetime.now() + timedelta(seconds=token_info["expires_in"])).strftime(
                        "%Y-%m-%dT%H:%M:%S"
                    )
                    new_token["token"] = token_info["access_token"]
                    new_token["access_token"] = token_info["access_token"]
                    spt.token_info = new_token
                    spt.save()

                    new_token.update(
                        {
                            "client_id": GOOGLE_OAUTH_CLIENT_ID,
                            "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
                        }
                    )
                    creds = Credentials.from_authorized_user_info(new_token, GOOGLE_OAUTH_SCOPE)
                else:
                    raise ValueError("Not authenticated!")

    return creds, spt


@peerbie_celery.app.task
def provision_user(network_id, invite=False, provider="google", sync=False):
    """Import user from google workplace and AD."""

    network = Network.objects.only("admin", "name").get(uid=network_id)

    member_count = Member.objects.filter(network=network, state=Member.States.Active.value).count()

    if provider == "google":
        provision_gsuite_users(network, invite, provider, member_count, sync)
    else:
        provision_ad_users(network, invite, provider, member_count, sync)


def provision_ad_users(network, invite, provider, member_count, sync):
    """Import users from Active directory."""
    creds, spt = get_creds(network.uid, provider)

    if sync:
        users_url = spt.delta_link
    else:
        users_url = "https://graph.microsoft.com/v1.0/users/delta"

    headers = {"Authorization": "Bearer {}".format(creds["token"])}

    res = requests.get(users_url, headers=headers).text
    user_response_data = json.loads(res)

    if not user_response_data["value"]:
        print("No users in the domain.")
        body = json.dumps(
            {
                "type": "user-provision",
                "userId": str(network.admin_id),
                "networkId": str(network.uid),
                "success": False,
            }
        )
    else:
        # disconnecting from sending verification email
        post_save.disconnect(notify_verification, sender=Member, dispatch_uid="member_post_save")

        for user in user_response_data["value"]:
            print("{0}".format(user["userPrincipalName"]))
            if "@removed" in user:
                if Profile.objects.filter(azure_ad_user_id=user["id"]).exists():
                    u = Profile.objects.filter(azure_ad_user_id=user["id"]).first().user
                    print("Removing user : ", u.username, user["id"])
                    u.delete()
                elif User.objects.filter(username=user["userPrincipalName"]).exists():
                    u = User.objects.filter(username=user["userPrincipalName"]).first().user
                    print("Removing user : ", u.username, user["id"])
                    u.delete()
                continue

            if not User.objects.filter(username=user["userPrincipalName"]).exists():
                print("Creating user : {0}".format(user["userPrincipalName"]))
                print(user)
                user["primaryEmail"] = user["userPrincipalName"]
                create_user_account(user, network, member_count, invite)

        if "@odata.deltaLink" in user_response_data:
            spt.delta_link = user_response_data["@odata.deltaLink"]
            spt.save()

        while "@odata.nextLink" in user_response_data:
            if "@odata.nextLink" in user_response_data:
                users_url = user_response_data["@odata.nextLink"]
            user_response_data = json.loads(requests.get(users_url, headers=headers).text)

            for user in user_response_data["value"]:
                print("{0}".format(user["userPrincipalName"]))
                if not User.objects.filter(username=user["userPrincipalName"]).exists():
                    print("Creating user : {0}".format(user["userPrincipalName"]))
                    user["primaryEmail"] = user["userPrincipalName"]
                    create_user_account(user, network, member_count, invite)
            if "@odata.deltaLink" in user_response_data:
                spt.delta_link = user_response_data["@odata.deltaLink"]
                spt.save()

        spt.last_sync = datetime.now()
        spt.save()

        print("User import completed")

        # connecting back
        post_save.connect(notify_verification, sender=Member, dispatch_uid="member_post_save")

        body = json.dumps(
            {
                "type": "user-provision",
                "userId": str(network.admin_id),
                "networkId": str(network.uid),
                "success": True,
            }
        )

    push_to_queue(body)


def provision_gsuite_users(network, invite, provider, member_count, sync):
    """Import user using the Admin SDK Directory API.
    https://developers.google.com/admin-sdk/directory/v1/guides/manage-users
    """
    creds, spt = get_creds(network.uid, provider)
    if not creds:
        print("No credentials found!")
        body = json.dumps(
            {
                "type": "user-provision",
                "userId": str(network.admin_id),
                "networkId": str(network.uid),
                "success": False,
            }
        )
    else:
        service = build("admin", "directory_v1", credentials=creds)

        # Call the Admin SDK Directory API
        print("Network {0} [{1}] : Getting all users in the domain".format(network.name, network.uid))
        results = service.users().list(customer="my_customer", orderBy="email").execute()
        users = results.get("users", [])

        if not users:
            print("No users in the domain.")
            body = json.dumps(
                {
                    "type": "user-provision",
                    "userId": str(network.admin_id),
                    "networkId": str(network.uid),
                    "success": False,
                }
            )
        else:
            # disconnecting from sending verification email
            post_save.disconnect(notify_verification, sender=Member, dispatch_uid="member_post_save")

            for user in users:
                print("{0}".format(user["primaryEmail"]))
                if not User.objects.filter(username=user["primaryEmail"]).exists():
                    print("Creating user : {0}".format(user["primaryEmail"]))
                    create_user_account(user, network, member_count, invite)
            print("User import completed")

            if not sync:
                # Enable change event webhook to get the changes in users
                payload = {
                    "id": str(network.uid),
                    "type": "web_hook",
                    "address": GOOGLE_WEBHOOK_URL,
                    "kind": "api#channel",
                }
                domain = network.domain_set.filter(verified=True).first()
                if domain:
                    domain_name = domain.name
                else:
                    domain_name = users[0]["primaryEmail"].split("@")[1]
                res = service.users().watch(body=payload, domain=domain_name).execute()
                logger.info("Setting google webhook--------------")
                logger.info(str(res))
                # Response Eg:
                # {'kind': 'api#channel',
                #  'id': 'f1f72d60-33d7-448d-b3a0-8df514895727',
                #  'resourceId': 'OXoBQyjm5c2p9gNKpmW75YVPH_Y',
                #  'resourceUri': 'https://admin.googleapis.com/admin/directory/v1/users?alt=json&domain=peerbie.com',
                #  'expiration': '1634021031000'}

                spt.delta_link = str(res)
                spt.save()

            # connecting back
            post_save.connect(notify_verification, sender=Member, dispatch_uid="member_post_save")

            body = json.dumps(
                {
                    "type": "user-provision",
                    "userId": str(network.admin_id),
                    "networkId": str(network.uid),
                    "success": True,
                }
            )

            spt.last_sync = datetime.now()
            spt.save()
    push_to_queue(body)


def create_membership(user, network, member_count, invite):
    from network_settings.models import MemberRole, NetworkRole

    # create network membership
    member = Member(user=user, network=network)

    if not invite:
        member.invite_status = Member.InviteStatus.Uninvited.value
        member.save()
        return

    verification_code = str(randint(100000, 999999))
    verify_link = "%s/alpha/membership_verification/?code=%s&member_uid=%s&email=%s" % (
        BASE_URL,
        verification_code,
        str(member.uid),
        user.email,
    )
    expiry_in_hours = 48

    language = "en"

    translation.activate(language)

    if language == "tr":
        site_url = "https://tr.peerbie.com/"
    else:
        site_url = '"https://peerbie.com/'

    context = {
        "subject": _("%(network_name)s created an account for you") % {"network_name": network.formatted_name},
        "full_name": _("Hi %(fullname)s ") % {"fullname": user.profile.get_full_name},
        "welcome_to": _("You are invited to Peerbie MyWork") % {"network_name": network.formatted_name},
        "body": _("%(network_name)s has set up your Peerbie MyWork profile. Log in to get started.")
        % {"network_name": network.formatted_name},
        "memberships": _("%(members)s members") % {"members": member_count},
        "button_text_1": _("Join Your Team"),
        "button_text_2": _("Join Today"),
        "thanks": _("- Thanks"),
        "more_info": _(
            "Please check the below details, in case you're having trouble recogonizing this organization."
        ),
        "peerbie_url": site_url,
        "verification_link": verify_link,
        "expiry_in_hours": expiry_in_hours,
        "network_name": network.formatted_name,
        "footer": _("Sent by %(network)s MyWork %(email)s ")
        % {"network": network.formatted_name, "email": settings.DEFAULT_FROM_EMAIL},
    }

    if NetworkRole.objects.filter(
        network=network,
        role__network_type=network.network_type,
        role__default_role=True,
    ).exists():
        role = (
            NetworkRole.objects.filter(
                network=network,
                role__network_type=network.network_type,
                role__default_role=True,
            )
            .first()
            .role
        )
        member_role = MemberRole(role=role, content=member)
        member_role.save()
        member.member_role = member_role

    member.verification_expires = datetime.utcnow() + timedelta(hours=expiry_in_hours)
    member.verification_code = verification_code
    member.verification_email = user.email
    member.invite_status = Member.InviteStatus.Invited.value
    member.save()
    member.delete_from_cache()
    network.delete_from_cache()

    membership_invite_email.delay(context, user.email)

    print(verify_link)


@transaction.atomic
def create_user_account(user, network, member_count, invite):
    """Create user account"""

    try:
        with transaction.atomic():
            # create user account
            new_user = User.objects.create(username=user["primaryEmail"])
            if "name" in user:
                first_name, *last_name = user["name"]["fullName"].split()
                last_name = " ".join(last_name)
            else:
                first_name, last_name = user["displayName"], None

            new_user.email = user["primaryEmail"]
            new_user.first_name = first_name
            if last_name:
                new_user.last_name = last_name

            new_user.set_unusable_password()
            new_user.save()

            if "id" in user:
                profile = new_user.profile
                profile.azure_ad_user_id = user["id"]
                profile.save()

            create_membership(new_user, network, member_count, invite)

    except IntegrityError as e:
        print("IntegrityError in import user :", user["primaryEmail"], e)
        logger.error("IntegrityError in import user :", user["primaryEmail"], e)


def send_reminder_invite_email(member):

    if not member:
        return
    if member and (
        member.invite_status != Member.InviteStatus.Invited.value or member.verification_expires < datetime.utcnow()
    ):
        return
    verification_code = member.verification_code
    email = member.verification_email
    network = member.network
    profile = member.user.profile
    member_count = 1
    verify_link = "%s/alpha/membership_verification/?code=%s&member_uid=%s&email=%s" % (
        BASE_URL,
        verification_code,
        str(member.uid),
        email,
    )
    expiry_in_hours = 48

    language = profile.language.code or "en"

    translation.activate(language)

    if language == "tr":
        site_url = "https://tr.peerbie.com/"
    else:
        site_url = '"https://peerbie.com/'

    context = {
        "subject": _("%(network_name)s created an account for you") % {"network_name": network.formatted_name},
        "full_name": _("Hi %(fullname)s ") % {"fullname": profile.get_full_name},
        "welcome_to": _("You are invited to Peerbie MyWork") % {"network_name": network.formatted_name},
        "body": _("%(network_name)s has set up your Peerbie MyWork profile. Log in to get started.")
        % {"network_name": network.formatted_name},
        "memberships": _("%(members)s members") % {"members": member_count},
        "button_text_1": _("Join Your Team"),
        "button_text_2": _("Join Today"),
        "thanks": _("- Thanks"),
        "more_info": _(
            "Please check the below details, in case you're having trouble recogonizing this organization."
        ),
        "peerbie_url": site_url,
        "verification_link": verify_link,
        "expiry_in_hours": expiry_in_hours,
        "network_name": network.formatted_name,
        "footer": _("Sent by %(network)s MyWork %(email)s ")
        % {"network": network.formatted_name, "email": settings.DEFAULT_FROM_EMAIL},
    }
    membership_invite_email.delay(context, email)


@peerbie_celery.app.task
def mark_member_invited(member_uid):
    """Mark a member as invited"""
    member = Member.objects.get(uid=member_uid)
    # Set invite status to accepted
    member.invite_status = Member.InviteStatus.Invited.value
    member.save()


@peerbie_celery.app.task
def send_task_reminder_mail(member_id, to_email=None):
    """Send task reminder."""
    member = Member.objects.get(uid=member_id)
    tasks = member.get_grouped_tasks()
    if not to_email:
        to_email = [member.user.email]
    if not to_email or not tasks:
        print("No email or tasks")
        return
    profile = member.user.profile
    if profile:
        if profile.language:
            lang = profile.language.code
            if not lang and profile.country.code == "tr":
                lang = "tr"
            if lang:
                translation.activate(lang)
    from_email = settings.DEFAULT_FROM_EMAIL
    template_name = "email/task_reminder.html"
    subject = _("Hi %(username)s, did you forget to start your day?") % {"username": member.user.get_full_name()}
    # subject = '{0}, did you forget to start your day?'.format(member.user.get_full_name())
    title = _("Here are pending tasks for %(network)s now.") % {"network": member.network.name}
    text_tasks = _("Tasks")
    data = {
        "tasks": tasks,
        "subject": subject,
        "title": title,
        "network": member.network.name,
        "user": member.user,
        "text_tasks": text_tasks,
        "date": member.user.profile.localized_time(),
    }
    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=from_email)
    msg.content_subtype = "html"
    msg.send()
    translation.deactivate()


def refresh_post_feed_cache(network_id, member_id):
    member = (
        Member.objects.using(settings.SLAVE_DB_NAME)
        .select_related("network", "user", "member_role", "member_role__role")
        .only(
            "user__id",
            "user__first_name",
            "network__uid",
            "role_details",
            "membership_level",
            "posts_last_seen",
            "state",
            "member_role",
            "member_role__role",
        )
        .get(uid=member_id)
    )
    network = Network.objects.using(settings.SLAVE_DB_NAME).get(uid=network_id)
    thirthy_days_ago = timezone.now() - timedelta(days=30)

    base_queryset = Post.current_posts.using(settings.SLAVE_DB_NAME).filter(
        network_id=network_id, collection_post=False
    )
    base_queryset = base_queryset.filter(Q(state=Post.States.ACTIVE.value) | Q(state=Post.States.SOLD.value))

    queryset = base_queryset.filter(visible_users__contains=[member.user.id])
    queryset = queryset.filter(
        Q(created__gte=thirthy_days_ago) | Q(modified__gte=thirthy_days_ago) 
        | Q(uid=network.pinned_post_id)
    )
    if member.member_role_id and member.member_role.role.slug == "external":
        queryset = queryset.exclude(welcome_post=True)

    post_count = queryset.distinct().count()
    if post_count:
        print(f"Cache posts for member {member.user.first_name}. Post count : {post_count}")
        queryset = queryset.select_related("network", "channel", "folder")
        queryset = (
            queryset.with_pinned_post(network.uid)
            .filter(visible_users__contains=[member.user.id])
            .annotate_for_user(member.user)
            .order_by("-pinned", "-order_updated")
            .distinct()
        )
        queryset = queryset[:20]

        serialized_posts = PostSerializer(
            queryset,
            many=True,
            user=member.user,
            member=member,
            network=network,
            log=False,
        ).data
        serialized_posts = camelize(serialized_posts)
        post_data = {"count": post_count, "data": serialized_posts}
        key = f"N:{network.uid}-M:{member.uid}-POSTS"
        cache.set(key, post_data, timeout=82800)  # cache for 23 hrs


@use_slave
def refresh_todo_feed_cache(network_id, member_id):
    from functools import reduce

    member = (
        Member.objects.select_related("network", "user", "member_role", "member_role__role")
        .only(
            "user__id",
            "user__first_name",
            "network__uid",
            "role_details",
            "membership_level",
            "posts_last_seen",
            "state",
            "member_role",
            "member_role__role",
        )
        .get(uid=member_id)
    )
    network = Network.objects.get(uid=network_id)
    three_months = datetime.now() - timedelta(days=90)
    today = datetime.today()

    todo_queryset = (
        ToDo.objects.filter(network=network, created__gte=three_months)
        .filter(Q(folder__archived=False) | Q(folder__isnull=True))
        .filter(Q(user=member.user) | Q(assignee=member.user))
        .distinct()
    )

    # assigned=true&date=2023-07-10&active_filter=true
    filter_conditions = [
        Q(from_time__date__lte=today, to_time__date__gte=today),
        Q(status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value, ToDo.Status.PAUSED.value]),
    ]

    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    today_queryset = todo_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(today_queryset.values_list("uid", flat=True))
    today_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if today_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {today_queryset}")
        queryset = today_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"D:{str(today)}-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned = true & open = true & upcoming = true
    filter_conditions = [
        Q(status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value, ToDo.Status.PAUSED.value])
        & Q(to_time__date__gt=today)
    ]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    upcoming_queryset = todo_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(upcoming_queryset.values_list("uid", flat=True))
    upcoming_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if upcoming_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {upcoming_queryset}")
        queryset = upcoming_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"UPCOMING-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned = true & past = true
    filter_conditions = [Q(status=ToDo.Status.OPEN.value) & Q(to_time__date__lt=today)]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    past_queryset = todo_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(past_queryset.values_list("uid", flat=True))
    past_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if past_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {past_queryset}")
        queryset = past_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"PAST-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned = true & completed = true & closed = true
    filter_conditions = [Q(status=ToDo.Status.CLOSED.value)]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    completed_queryset = todo_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(completed_queryset.values_list("uid", flat=True))
    completed_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if completed_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {completed_queryset}")
        queryset = completed_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"COMPLETED-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    assigned_to_queryset = (
        ToDo.objects.filter(network=network, created__gte=three_months)
        .filter(Q(folder__archived=False) | Q(folder__isnull=True))
        .filter(Q(user=member.user) | Q(assignee=member.user))
        .exclude(~Q(assignee=member.user) & Q(assignee__isnull=False))
    )

    # assigned_to=true&date=2023-07-10&active_filter=true
    filter_conditions = [
        Q(from_time__date__lte=today, to_time__date__gte=today),
        Q(status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value, ToDo.Status.PAUSED.value]),
    ]

    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    today_queryset = assigned_to_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(today_queryset.values_list("uid", flat=True))
    today_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if today_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {today_queryset}")
        queryset = today_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"ASSIGNED_TO_D:{str(today)}-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned_to = true & open = true & upcoming = true
    filter_conditions = [
        Q(status__in=[ToDo.Status.OPEN.value, ToDo.Status.IN_PROGRESS.value, ToDo.Status.PAUSED.value])
        & Q(to_time__date__gt=today)
    ]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    upcoming_queryset = assigned_to_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(upcoming_queryset.values_list("uid", flat=True))
    upcoming_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if upcoming_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {upcoming_queryset}")
        queryset = upcoming_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"ASSIGNED_TO_UPCOMING-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned_to = true & past = true
    filter_conditions = [Q(status=ToDo.Status.OPEN.value) & Q(to_time__date__lt=today)]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    past_queryset = assigned_to_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(past_queryset.values_list("uid", flat=True))
    past_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if past_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {past_queryset}")
        queryset = past_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"ASSIGNED_TO_PAST-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs

    # assigned_to = true & completed = true & closed = true
    filter_conditions = [Q(status=ToDo.Status.CLOSED.value)]
    sub_tasks = ToDo.sub_tasks.filter(assignee=member.user, network=network, created__gte=three_months)
    sub_tasks = sub_tasks.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids = list(sub_tasks.values_list("content_uid", flat=True))
    completed_queryset = assigned_to_queryset.filter(reduce(lambda a, b: a & b, filter_conditions))
    parent_uids.extend(completed_queryset.values_list("uid", flat=True))
    completed_queryset = ToDo.objects.filter(uid__in=parent_uids)
    if completed_queryset.exists():
        print(f"Cache todos for member {member.user.first_name}. Post count : {completed_queryset}")
        queryset = completed_queryset.select_related("network", "channel", "folder")
        queryset = queryset.annotate_for_user(member.user).order_by("start_time", "to_time").distinct()
        queryset = queryset[:20]

        serialized_todos = ToDoSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_todos = camelize(serialized_todos)
        todo_data = {"count": today_queryset, "data": serialized_todos}
        key = f"ASSIGNED_TO_COMPLETED-N:{network.uid}-M:{member.uid}-TODOS"
        cache.set(key, todo_data, timeout=82800)  # cache for 23 hrs


@use_slave
def refresh_project_feed_cache(network_id, member_id):
    member = (
        Member.objects.select_related("network", "user", "member_role", "member_role__role")
        .only(
            "user__id",
            "user__first_name",
            "network__uid",
            "role_details",
            "membership_level",
            "posts_last_seen",
            "state",
            "member_role",
            "member_role__role",
        )
        .get(uid=member_id)
    )
    network = Network.objects.get(uid=network_id)

    archived_projects = (
        Project.archived_objects.filter(network=network, visible_users__in=member.user.id)
        .select_related("user", "user__profile", "user__profile__image", "channel")
        .distinct()
    )
    projects = (
        Project.active_objects.filter(network=network, visible_users__in=member.user.id)
        .select_related("user", "user__profile", "user__profile__image", "channel")
        .distinct()
    )
    archived_projects_count = archived_projects.count()
    projects_count = projects.count()
    if archived_projects_count:
        print(f"Cache archived projects for member {member.user.first_name}. Post count : {archived_projects_count}")
        queryset = archived_projects.select_related("network", "channel")
        queryset = queryset.annotate_for_user(member.user).order_by("-created").distinct()
        queryset = queryset[:20]

        serialized_projects = ProjectSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_projects = camelize(serialized_projects)
        project_data = {"count": archived_projects_count, "data": serialized_projects}
        key = f"N:{network.uid}-M:{member.uid}-ARCHIVED-PROJECTS"
        cache.set(key, project_data, timeout=82800)  # cache for 23 hrs

    if projects_count:
        print(f"Cache archived projects for member {member.user.first_name}. Project count : {projects_count}")
        queryset = projects.select_related("network", "channel")
        queryset = queryset.annotate_for_user(member.user).order_by("-created").distinct()
        queryset = queryset[:20]

        serialized_projects = ProjectSerializer(
            queryset, many=True, user=member.user, member=member, network=network, log=False
        ).data
        serialized_projects = camelize(serialized_projects)
        project_data = {"count": projects_count, "data": serialized_projects}
        key = f"N:{network.uid}-M:{member.uid}-PROJECTS"
        cache.set(key, project_data, timeout=82800)  # cache for 23 hrs


@peerbie_celery.app.task
def refresh_post_feed_cache_task(network_id, member_id):
    refresh_post_feed_cache(network_id, member_id)


@peerbie_celery.app.task
def refresh_todo_feed_cache_task(network_id, member_id):
    refresh_todo_feed_cache(network_id, member_id)


@peerbie_celery.app.task
def refresh_project_feed_cache_task(network_id, member_id):
    refresh_project_feed_cache(network_id, member_id)


@peerbie_celery.app.task
def update_todo_cache(todo_id):
    todo = ToDo.objects.get(uid=todo_id)
    days = datetime.now() - timedelta(days=20)
    members = Member.objects.filter(
        user__in=todo.visible_users.filter(last_login__gte=days), network=todo.network, state=1
    )
    for member in members:
        refresh_project_feed_cache(str(member.network_id), str(member.uid))


@peerbie_celery.app.task
def update_project_cache(project_id):
    project = Project.objects.get(uid=project_id)
    days = datetime.now() - timedelta(days=20)
    members = Member.objects.filter(
        user__in=project.visible_users.filter(last_login__gte=days), network=project.network, state=1
    )
    for member in members:
        refresh_project_feed_cache(str(member.network_id), str(member.uid))


@peerbie_celery.app.task
def update_visible_contents_of_channel(channel_id, user_id):

    from networks.models import Channel
    from folders.models import Folder, ToDoList
    from issues.models import Issue, ToDo, Product, Project, Customer
    from posts.models import Post

    if isinstance(user_id, str):
        user_id = int(user_id)

    channel = Channel.objects.get(uid=channel_id)
    obj_list = []
    for obj in Folder.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Folder.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in ToDoList.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    ToDoList.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in Issue.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Issue.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in Project.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Project.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in Product.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Product.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in ToDo.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    ToDo.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in Customer.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Customer.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)

    obj_list = []
    for obj in Post.objects.filter(network=channel.network, channel=channel):
        if user_id in obj.visible_users:
            obj.visible_users.remove(user_id)
            obj_list.append(obj)
    Post.objects.bulk_update(obj_list, ["visible_users"], batch_size=500)


@peerbie_celery.app.task
def add_member_to_mailchimp(member_id):
    from utils.helpers import call_mailchimp
    from network_settings.models import Department

    member = Member.objects.get(uid=member_id)

    # Wait to update the role and department
    time.sleep(15)

    ulevel = "Member"
    if member.type == Member.Types.Admin.value or member.network.admin == member.user:
        ulevel = "Admin"

    department = ""
    if member.role_details and member.role_details.get("department"):
        department = Department.objects.filter(uid=member.role_details.get("department")).first().name
    else:
        time.sleep(15)
        member.refresh_from_db()
        if member.role_details and member.role_details.get("department"):
            department = Department.objects.filter(uid=member.role_details.get("department")).first().name

    social_auth = member.user.social_auth.first()
    social_reg_method = ""
    if social_auth:
        if "google" in social_auth.provider:
            social_reg_method = "Google"
        else:
            social_reg_method = "Apple"

    call_mailchimp(
        {
            "email_address": member.user.email,
            "status": "subscribed",
            "merge_fields": {
                "FNAME": member.user.first_name,
                "LNAME": member.user.last_name,
                "WORKSPACE": member.network.name,
                "TITLE": member.primary_role if member.primary_role else "",
                "DEPT": department,
                "ULEVEL": ulevel,
                "USERID": str(member.user_id),
                "LASTLOGIN": member.user.last_login if member.user.last_login else "",
                "PLATFORM": member.user.profile.user_platform if member.user.profile.user_platform else "",
                "METHOD": social_reg_method,
            },
        }
    )
