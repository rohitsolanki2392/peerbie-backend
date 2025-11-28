import requests
import logging
import pymongo

from datetime import datetime
from email.mime.image import MIMEImage

import peerbie.celery as peerbie_celery

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.contrib.gis.measure import D
from django.contrib.sites.models import Site
from django.contrib.sites.shortcuts import get_current_site
from django.core.mail import EmailMessage
from django.template.loader import get_template
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import ugettext as _
from django.utils import translation
from django.contrib.staticfiles import finders

from users.models import DailyLog, Profile
from twilio.rest import Client, TwilioException

PAYMENTS_SECRET = getattr(settings, "PAYMENTS_SCRIPTS_SECRET")
DEFAULT_RADIUS = D(mi=settings.DEFAULT_MAX_RADIUS_MI).m
TWILIO_NO = settings.TWILIO_NO
TWILIO_ACCOUNT_SID = settings.TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN = settings.TWILIO_AUTH_TOKEN

logger = logging.getLogger("users.tasks")


def call_email_script(url, name, data, on_success=""):
    "Calls one of the email scripts, catching all possible exceptions"
    try:
        r = requests.post(url, data=data)

        if r.status_code >= 400:
            # The script detected an error, log
            logger.error("%s failed to execute [%d]: %s", name, r.status_code, r.text)

        # Send out a success log if needed
        elif (r.status_code == 200) and on_success:
            logger.info("%s: %s", name, on_success)

    except requests.exceptions.RequestException as e:
        logger.error("Error while invoking %s script: %s", name, e.message)


def remove_duplicate_messages(messages):
    "Remove duplicates based on same content and action"
    # from offers.models import Offer
    # from events.models import Event
    from network_settings.models import Location  # contents = []

    message_list = []
    users_list = []
    message_slugs = {}
    for message in messages:
        if len(message_list) == 10:
            break
        if message_slugs in message.inappnotification_type.slug:
            message_slugs[message.inappnotification_type.slug] = []
        if (
            message.content not in message_slugs[message.inappnotification_type.slug]
            and (len(message_list) < 10)
            and message.user not in users_list
        ):
            message_list.append(message)
            message_slugs[message.inappnotification_type.slug].append(message.content)
            if message.user:
                users_list.append(message.user)
    return message_list


@peerbie_celery.app.task()
def send_daily_digest_email(context, user_email, network=False):
    try:
        subject = "PeerBie Daily Digest"
        from_email = settings.DEFAULT_FROM_EMAIL
        log = DailyLog(user=user_email, date=datetime.now().date())
        if network:
            log.network = context["user_data"]["network"]
            subject = "%s Daily Digest" % context["user_data"]["network"].name
            message = get_template("email/daily_digest_network.html").render(context)
        else:
            message = get_template("email/daily_digest.html").render(context)
        msg = EmailMessage(
            subject, message, to=["sudheerkdty@gmail.com"], from_email=from_email
        )
        msg.content_subtype = "html"
        msg.send()
        log.save()
        print("DD email succefully sent for %s" % user_email)
    except Exception as e:
        if network:
            print(
                "%s, %s - Error while sending email for email %s"
                % (context["user_data"]["network"], e, user_email)
            )
        else:
            print("%s, Error while sending email for email %s" % (e, user_email))


@peerbie_celery.app.task()
def update_last_seen(content_id, content_type="member"):
    from networks.models import Member

    if content_type == "member":
        if Member.objects.filter(uid=content_id).exists():
            Member.objects.filter(uid=content_id).update(posts_last_seen=datetime.utcnow())
    elif content_type == "profile":
        if Profile.objects.filter(id=content_id).exists():
            Profile.objects.filter(id=content_id).update(posts_last_seen=datetime.utcnow())
    elif content_type == "profile_last_seen":
        if Profile.objects.filter(id=content_id).exists():
            Profile.objects.filter(id=content_id).update(last_seen=datetime.utcnow())


@peerbie_celery.app.task
def password_reset_sms(message, phone_number):
    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        message = client.api.account.messages.create(
            body=message,
            to=phone_number,  # Replace with your phone number
            from_=TWILIO_NO,
        )  # Replace with your Twilio number
        print("password reset sms sent to", phone_number)
        return {"status": "success", "message": "Text message sent successfully"}
    except TwilioException as e:
        print("password reset sms  sending failed to", phone_number)
        return {"status": "failed", "error": e.msg}


@peerbie_celery.app.task()
def send_welcome_email(user, network, password, country, lang=None):
    from networks.models import Network
    from geo.models import Country

    if country:
        country = Country.objects.filter(uid=country).only("default_locale").first()
        language = country.default_locale
        if language:
            translation.activate(language.code)
    elif lang:
        translation.activate(lang)
    user = User.objects.get(id=user)
    from_email = settings.DEFAULT_FROM_EMAIL
    log = DailyLog(user=user, date=datetime.now().date())
    if network:
        network = Network.objects.get(uid=network)
        log.network = network

    context = {
        "network_name": network.name if network else "PeerBie",
        "android_link": network.and_app_url
        if network
        else "https://mywork.peerbie.com",
        "ios_link": network.ios_app_url if network else "https://mywork.peerbie.com",
        "username": user.username,
        "password": password,
        "message_intro": _("Thanks for registering with %(network)s.")
        % {"network": network.name if network else "PeerBie"},
        "message_text": _(
            "In order to get the most out of your app, be sure to download it and sign in."
        )
        + _("Android and IOS store links."),
        "password_text_message": _(
            "In order to sign in to your app, use the following."
        ),
        "username_text": _("username"),
        "password_text": _("password"),
    }
    network_name = network.name if network else "PeerBie"
    subject = _("Welcome to %(network)s!") % {"network": network_name}

    if network and str(network.uid) == "9405571b-8df0-4ea6-80cf-5a4ff294874b":
        message = get_template("email/bucep_welcome_email.html").render(context)

    else:
        message = get_template("email/welcome_email.html").render(context)
    msg = EmailMessage(subject, message, to=[user.email], from_email=from_email)
    msg.content_subtype = "html"
    with open(finders.find("img/appstore.png"), "rb") as f:
        appstore_icon = f.read()
    appstore_icon = MIMEImage(appstore_icon)
    appstore_icon.add_header("Content-ID", "<appstore_icon>")

    msg.attach(appstore_icon)
    msg.send()
    log.save()
    translation.activate("en")
    print("Welcome email succefully sent for %s" % user.email)


@peerbie_celery.app.task
def create_user_identity_in_mongo(user, insert=True):
    from users.serializers import ImageSerializer

    client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
    db = client.PeerbieChatDB
    profile = Profile.objects.select_related("user", "image").get(user_id=user)
    if profile.images.exists():
        profile_pic = ImageSerializer(instance=profile.images.all()[0]).data[
            "thumbnails"
        ]["120"]
    else:
        profile_pic = (
            ImageSerializer(instance=profile.image).data["thumbnails"]["120"]
            if profile.image_id
            else ""
        )
    networks = [
        str(uid)
        for uid in profile.user.network_member.all().values_list(
            "network_id", flat=True
        )
    ]
    user_data = {
        "username": str(profile.uid),
        "name": profile.get_full_name,
        "pic": profile_pic,
        "groups": [],
        "networks": networks,
    }

    try:
        if not insert:
            db_user = db.users.find_one({"username": str(profile.uid)})
            if not db_user:
                insert = True
    except:
        pass

    if insert:
        resp = db.users.insert(user_data)
    else:
        resp = db.users.find_one_and_update({"username": str(profile.uid)}, {"$set": user_data}, upsert=True)
    return resp


@peerbie_celery.app.task
def delete_user_info_from_mongo(user_id, network_id=None):
    """Remove user info from mongodb"""

    client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
    db = client.PeerbieChatDB

    user = User.objects.get(id=user_id)
    mongo_user = db.users.find_one({"username": str(user.profile.uid)})

    if not network_id:
        db.users.remove({"username": str(user.profile.uid)})
        db.conversations.update(
            {"participants": mongo_user["_id"]},
            {"$pull": {"participants": mongo_user["_id"]}},
            multi=True,
        )
    else:
        db.conversations.update(
            {"participants": mongo_user["_id"], "networkId": network_id},
            {"$pull": {"participants": mongo_user["_id"]}},
            multi=True,
        )

        # db.conversations.remove({ "networkId": network_id, "user": mongo_user._id})


@peerbie_celery.app.task
def send_no_activity_email(content, email, index):
    subject = content.get("subject")
    template = content.get("template")
    from_email = settings.DEFAULT_FROM_EMAIL

    message = get_template(template).render(content)
    # image_name_index = index + 1 if index <= 3 else index + 2  # to skip 5
    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    # with open(finders.find('img/email_{0}.jpg'.format(image_name_index)), 'rb') as f:
    #     email_content = f.read()
    #     email_content = MIMEImage(email_content)
    #     email_content.add_header('Content-ID', '<email_content>')
    #     msg.attach(email_content)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def send_onboard_activity_email(content, email):
    subject = content.get("subject")
    template = content.get("template")
    from_email = settings.DEFAULT_FROM_EMAIL
    message = content.get("message")

    # image_name_index = index + 1 if index <= 3 else index + 2  # to skip 5
    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    msg.content_subtype = "html"
    send_count = msg.send()
    return send_count


@peerbie_celery.app.task
def unsubscribe_email(email):
    user = User.objects.filter(email=email).first()
    if user and user.profile:
        user.profile.unsubscribe_mails = True
        user.profile.save()


@peerbie_celery.app.task
def payment_reminder_email(email, network, language="tr"):
    from_email = settings.DEFAULT_FROM_EMAIL

    template_name = "email/subscription_reminder.html"
    subject = f"{network} için deneme sürenizin bitmesine 3 gün kaldı!"
    if language == "en":
        template_name = "email/subscription_reminder_en.html"
        subject = f"Your free trial for {network} is expiring in 3 days!"

    message = get_template(template_name).render({"email": email, "network": network})
    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def account_deletion_reminder_email(email, network, language="tr"):
    """To remind users with networks whose plan expired 85 days ago."""
    from_email = settings.DEFAULT_FROM_EMAIL
    template_name = "email/account_deletion.html"
    subject = f"{network} hesabınız 5 gün içinde silinecek!"
    if language == "en":
        template_name = "email/account_deletion_en.html"
        subject = f"Your {network} account will be deleted in 5 days."

    message = get_template(template_name).render({"email": email, "network": network})
    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def send_info_email(data):
    subject = "Task updated by user: %s" % data.get("updated_user")
    message = "Task %s has been updated from %s to %s\nLine no: %s" % (
        data.get("uid"),
        data.get("old_status"),
        data.get("status"),
        data.get("saved_from"),
    )
    email = EmailMessage(subject, message, to=["kishorekdty@gmail.com"])
    email.send()


@peerbie_celery.app.task
def update_visible_user_count(data):
    from posts.models import Post
    from generic.models import Comment

    content_uid = data.get("content_uid")
    content_type = data.get("content_type")
    username = data.get("username")
    user = User.objects.get(profile__uid=username)
    if content_type == "Post":
        content = Post.objects.get(uid=content_uid)
        if user not in content.visited_users.all():
            content.visited_users.add(user)
        if content.last_comment:
            comment = content.last_comment
            if user not in comment.visited_users.all():
                comment.visited_users.add(user)
                comment.delete_from_cache()
                parent = comment.get_parent()
                if parent:
                    parent.delete_from_cache()
    if content_type == "Comment":
        comment = Comment.objects.get(uid=content_uid)
        if user not in comment.visited_users.all():
            comment.visited_users.add(user)
            comment.delete_from_cache()
            parent = comment.get_parent()
            if parent:
                parent.delete_from_cache()


@peerbie_celery.app.task
def send_email_re_verify_mail(username, email, language="tr", network_uid=""):

    from_email = settings.DEFAULT_FROM_EMAIL
    user = User.objects.filter(username=username).first()
    token_generator = PasswordResetTokenGenerator()
    current_site = Site.objects.all()[0]
    base_url = current_site.domain
    site_name = current_site.name
    domain = current_site.domain
    c = {
        "email": user.email,
        "domain": domain,
        "site_name": site_name,
        "uid": urlsafe_base64_encode(force_bytes(user.pk)),
        "user": user,
        "token": token_generator.make_token(user),
        "protocol": "https",
        "language": language,
    }
    reset_url = reverse(
        "email_reverify", kwargs={"uidb64": c.get("uid"), "token": c.get("token")}
    )
    reset_url = "{0}?l={1}".format(reset_url, language)
    reset_url = "{0}{1}".format(domain, reset_url)
    if not reset_url.startswith("http"):
        reset_url = "https://" + reset_url
    template_name = "email/email_template.html"
    subject = "Eposta adresinizi doğrulayın"
    image1 = "https://media.peerbie.com/static/img/welcome_mail_1.png"
    # image2 = 'https://media.peerbie.com/static/img/welcome_mail_2.png'
    message_body2 = "Yakın zamanda e-postanızı değiştirdiniz. Lütfen e-posta adresinizi buradan doğrulayın."
    btn_text = "Şimdi doğrulayın"
    en = language == "en"
    if en:
        subject = "Verify Your Email!"
        # image2 = 'https://media.peerbie.com/static/img/welcome_mail_2_en.png'
        btn_text = "Verify now"
        message_body2 = (
            "You have changed your email recently. Please verify your email here."
        )

    data = {
        "en": en,
        "email": email,
        "title_message": subject,
        "message_body1": "",
        "message_body2": message_body2,
        "btn_text": btn_text,
        "btn_url": reset_url,
        "image1": image1,
        "image2": None,
        "verification_link": reset_url,
    }
    # message = get_template(template_name).render(data)

    message = get_template("email/email_verification.html").render(data)
    if str(network_uid) == "9405571b-8df0-4ea6-80cf-5a4ff294874b":
        message = get_template("email/bucep_email_verification.html").render(data)

    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    msg.content_subtype = "html"
    msg.send()


@peerbie_celery.app.task
def verify_email(user_id):
    """Verify email of a user."""
    Profile.objects.filter(user__id=user_id).update(email_verified=True)


# @peerbie_celery.app.task
def send_verification_email(context, email):
    try:
        from_email = settings.DEFAULT_FROM_EMAIL

        message = get_template("email/email_otp.html").render(context)
        msg = EmailMessage(
            context.get("subject"), message, to=[email], from_email=from_email
        )
        msg.content_subtype = "html"
        msg.send()
        return {"status": "success", "message": "Email sent successfully"}
    except Exception as e:
        return {"status": "failed", "message": e.msg}