from datetime import datetime

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from twilio.rest import Client, TwilioException
import logging
from celery.decorators import task
from django.utils import translation
from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import get_template
from networks.models import Member
from notifications.models import InAppNotificationType, InAppNotifications
from payments.models import RewardTrigger, Reward
from posts.models import Post

TWILIO_NO = settings.TWILIO_NO
TWILIO_ACCOUNT_SID = settings.TWILIO_ACCOUNT_SID
TWILIO_AUTH_TOKEN = settings.TWILIO_AUTH_TOKEN

logger = logging.getLogger('networks.tasks')


@task
def membership_verification_email(context, email):
    # subject = "Membership, email verification"
    from_email = 'no-reply@peerbie.com'

    message = get_template('email/email_verification.html').render(context)
    msg = EmailMessage(context.get('subject'), message, to=[email], from_email=from_email)
    msg.content_subtype = 'html'
    msg.send()


@task
def membership_verification_sms(message, phone_number):
    try:
        client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
        message = client.api.account.messages.create(
            body=message,
            to=phone_number,    # Replace with your phone number
            from_=TWILIO_NO)    # Replace with your Twilio number
        return {"status": "success", "message": "Text message sent successfully"}
    except TwilioException as e:
        return {"status": "failed", "message": e.msg}


@task
def update_membership(member_uid):
    for i in settings.LANGUAGES:
        translation.activate(i[0])
        if Member.objects.filter(uid=member_uid).exists():
            member = Member.objects.select_related('user', 'member_role', 'member_role__role').get(uid=member_uid)
            if hasattr(member.user, 'profile') and member.member_role and member.member_role.role:
                formatted_role = 'formatted_role_' + i[0]
                resp = member.member_role.role.summarized_for_user(member.user, member)
                setattr(member, formatted_role, resp['formattedRole'])
                primary_role = 'primary_role_' + i[0]
                setattr(member, primary_role, resp['primaryRole'])
                member.save()
                print ("Saving %s : %s" % (member.user, member.network_id))
            else:
                print ('Member has no profile and role.. skipping save.. ')
        else:
            print ('Member is found in db.. skipping save.. ')


@task
def verify_member(member_uid):
    from .models import push_to_queue

    member = Member.objects.get(uid=member_uid)
    member.state = Member.States.Active.value
    member.save()
    push_to_queue(member)

    post = None
    if member.network.welcome and member.state == Member.States.Active.value:
        post = Post.create_welcome_post(member)

    inappnotification_type = InAppNotificationType.objects.get(slug='new-network-member')
    if not InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(Member),
            content_uid=member.uid, inappnotification_type=inappnotification_type).exists():
        member.create_inappnotifications(inappnotification_type, user=member.user, post=post)
    member.delete_from_cache()
    member.user.profile.delete_from_cache()
    if member.network.points_earning:
        if RewardTrigger.objects.filter(context_uid=str(member.network.uid), trigger='network-join',
                                        context=RewardTrigger.Contexts.NETWORK.value).exists():
            reward_trigger = RewardTrigger.objects.filter(
                context_uid=str(member.network.uid), trigger='network-join',
                context=RewardTrigger.Contexts.NETWORK.value).first()
            Reward.assign_to_user(user=member.user, reward_trigger=reward_trigger,
                                  context=RewardTrigger.Contexts.NETWORK.value, member=member,
                                  condition_table=member)


@task
def update_notification_last_read(member_uid=None, user_id=None):
    if user_id:
        user = User.objects.get(id=user_id)
        user.profile.notifications_last_seen = datetime.now()
        user.profile.save()
    elif member_uid:
        member = Member.objects.get(uid=member_uid)
        member.notifications_last_seen = datetime.now()
        member.save()

@task
def send_welcome_mail(email, language='tr'):

    from_email = 'no-reply@peerbie.com'

    template_name = 'email/email_template.html'
    subject = "PeerBie MyWork’eHoşgeldin!"
    image1 = 'https://media.peerbie.com/static/img/welcome_mail_1.png'
    image2 = 'https://media.peerbie.com/static/img/welcome_mail_2.png'
    btn_text = 'ŞimdiBaşla'
    en = language == 'en'
    if en:
        subject = "Welcome to PeerBie MyWork!"
        image2 = 'https://media.peerbie.com/static/img/welcome_mail_2_en.png'
        btn_text = 'Start now'

    data = {
        "en": en,
        "email": email,
        "title_message": subject,
        "message_body1": '',
        "message_body2": '',
        "btn_text": btn_text,
        "btn_url": 'https://my.peerbie.com/',
        "image1": image1,
        "image2": image2,
    }
    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=[email], from_email=from_email)
    msg.content_subtype = 'html'
    msg.send()


@task
def send_new_network_mail(network_name, admin_name, admin_phone, admin_email):

    from_email = 'no-reply@peerbie.com'
    to_email = 'sales@peerbie.com'

    template_name = 'email/email_template.html'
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
    data = {
        "en": True,
        "title_message": subject,
        'message_body1': message
    }

    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=[to_email], from_email=from_email)
    msg.content_subtype = 'html'
    msg.send()


def send_active_users_mail(member_queryset, to_email, subject):
    from_email = 'no-reply@peerbie.com'
    template_name = 'email/active_users.html'
    members = member_queryset.values(
        'network_id', 'network__name', 'user__username', 'user__first_name', 'user__last_name').order_by(
        'network__name')
    subject = 'Active users {}'.format(subject)
    data = {
        'members': members,
        "title_message": subject
    }
    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=from_email)
    msg.content_subtype = 'html'
    msg.send()
