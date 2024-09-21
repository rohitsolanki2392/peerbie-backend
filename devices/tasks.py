# import json
import logging

# import time
import pymongo
from bson import ObjectId
from datetime import datetime

from celery.decorators import task
from django.contrib.contenttypes.models import ContentType
from django.conf import settings

# from django.contrib.contenttypes.models import ContentType
from django.contrib.gis.geos import Point
from django.core.mail import EmailMessage
from django.db.models import Q
from django.template.loader import get_template

# from django.utils.translation import ugettext as _
# from django.utils import translation
from django.contrib.auth.models import User, update_last_login

# from utils.layer_client import PlatformClient
from folders.models import FolderContents
from devices.models import OnDemandNotification, Device, Record
from posts.models import Post
from relationships.models import Relationship
from networks.models import Network, Member, ChannelMember
from issues.models import ToDo
from notifications.models import (
    InAppNotificationType,
    UserNotification,
    UserContentNotification,
    UserNetworkNotificationSetting,
    InAppNotifications,
    UsersInAppNotification,
)

from geo.geo_utils import find_distance_between_points

from django.contrib.staticfiles import finders
from email.mime.image import MIMEImage
from generic.models import (
    Like,
    Share,
    Comment,
    Rating,
    Flag,
    Follow,
    Purchase,
    RSVP,
    Dislike,
    Reminder,
    Welcome,
)
from utils.constants import BONUS_REWARD_SLUG
from utils.helpers import get_privacy_filtered_results
from users.models import Profile

from devices.notifications_settings.fcm_new import send_batch_data_messages

logger = logging.getLogger("celery.tasks.device_tasks")
RECORD_LOCATION_DISTANCE = getattr(settings, "DEVICE_RECORD_LOCATION_DISTANCE_M", 100)


@task
def login_alert_email(content, email):
    subject = content.get("subject")

    message = get_template("email/login_alert.html").render(content)
    msg = EmailMessage(subject, message, to=[email], from_email=settings.DEFAULT_FROM_EMAIL)
    with open(finders.find("img/date.png"), "rb") as f:
        time_icon = f.read()
        time_icon = MIMEImage(time_icon)
        time_icon.add_header("Content-ID", "<time_icon>")
        msg.attach(time_icon)
    with open(finders.find("img/location.png"), "rb") as f:
        location_icon = f.read()
        location_icon = MIMEImage(location_icon)
        location_icon.add_header("Content-ID", "<location_icon>")
        msg.attach(location_icon)
    with open(finders.find("img/device1.png"), "rb") as f:
        device_icon = f.read()
        device_icon = MIMEImage(device_icon)
        device_icon.add_header("Content-ID", "<device_icon>")
        msg.attach(device_icon)
    with open(finders.find("img/account.png"), "rb") as f:
        account_icon = f.read()
        account_icon = MIMEImage(account_icon)
        account_icon.add_header("Content-ID", "<account_icon>")
        msg.attach(account_icon)
    msg.content_subtype = "html"
    msg.send()


@task
def send_ondemand_notification(user_id, ondemand_noti_uid, network, user=None):
    "Sends notifications to all relevant devices"

    device_user = User.objects.get(id=user_id)
    ondemand_notification = OnDemandNotification.objects.get(uid=ondemand_noti_uid)
    devices = device_user.devices.filter(
        Q(network_id=network) | Q(network__isnull=True)
    )

    android_device_tokens = list(
        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
    ios_device_tokens = list(devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
    web_device_tokens = list(devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
    send_batch_data_messages(devices, ondemand_notification.notification_payload)

    ondemand_notification.targetedDevices = devices.count()
    ondemand_notification.save()


def log_notification(user, notification):
    create_log = True
    if isinstance(notification.content, Comment):
        notifications = InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(Comment),
            content_uid=notification.content_uid,
        ).exclude(uid=notification.uid)
        if UsersInAppNotification.objects.filter(
            user=user, notification__in=notifications
        ).exists():
            create_log = False
    if create_log:
        un = UsersInAppNotification(user=user, notification=notification)
        un.save()


@task
def send_notifications(content):
    content = InAppNotifications.objects.get(uid=content)
    network = content.network
    if content.inappnotification_type.type == InAppNotificationType.Types.ACCOUNT.value:
        send_notification = True
        phone_notifications = True
        if isinstance(content.content, Relationship):
            user = content.content.to_user
        else:
            user = content.user
        if content.inappnotification_type.slug == "new-channel-member-request":
            user = content.channel.moderator
        if content.inappnotification_type.slug == "new-member-request":
            user = network.admin

        if content.inappnotification_type.slug == "new-channel-member-by-admin":
            user = content.content.member.user

        if content.inappnotification_type.slug == "comment-reply":
            if content.content.parent:
                user = content.content.parent.user
            else:
                user = content.content.get_parent().user

        if content.inappnotification_type.slug == "todo-assigned":
            user = content.content.assignee

        if content.inappnotification_type.slug == BONUS_REWARD_SLUG:
            user = content.content.user
        if content.inappnotification_type.slug == "todo-comment":
            if not hasattr(content.content, "content") and isinstance(
                content.content.content, ToDo
            ):
                return
            todo = content.content.content

            todo_user = todo.user
            assignee = todo.assignee
            if not assignee:
                return
            if assignee and assignee == todo_user:
                return
            if assignee:
                if content.user == todo_user:
                    user = assignee
                elif content.user == assignee:
                    user = todo_user

        if Post.objects.filter(
            author=user,
            network=network,
            type=Post.Types.EVENT.value,
            category__slug="focus-time",
            starts__lte=datetime.now(),
            ends__gte=datetime.now(),
        ).exists():
            return

        log_notification(user, content)

        if send_notification and phone_notifications:
            # for device in user.devices.filter(Q(network=network) | Q(network__isnull=True)):
            devices = user.devices.filter(network=network)
            android_device_tokens = list(devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
            ios_device_tokens = list(devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
            web_device_tokens = list(devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
            data = content.prepare_notification_payload()
            devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
            send_batch_data_messages(devices, data)

        if content.inappnotification_type.slug == "comment-mention":
            for user in content.content.mentioned_users.all():
                log_notification(user, content)
                if send_notification and phone_notifications:
                    devices = user.devices.filter(network=network)
                    android_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
                    ios_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
                    web_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
                    data = content.prepare_notification_payload()
                    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
                    send_batch_data_messages(devices, data)
        if (
            content.inappnotification_type.slug == "classified-sold"
            or content.inappnotification_type.slug == "classfied-removed"
        ):
            for f in FolderContents.objects.filter(
                content_type=ContentType.objects.get_for_model(Post),
                content_uid=content.content_uid,
            ):
                user = f.user
                log_notification(user, content)
                if send_notification and phone_notifications:
                    devices = user.devices.filter(network=network)
                    android_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
                    ios_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
                    web_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
                    data = content.prepare_notification_payload()
                    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
                    send_batch_data_messages(devices, data)
    else:
        if network:
            if hasattr(content, "visible_users"):
                members = Member.objects.filter(
                    network=network, user_id__in=content.visible_users
                )
            else:
                if content.channel_id:
                    member_uids = ChannelMember.objects.filter(
                        channel=content.channel
                    ).values_list("member_id", flat=True)
                    members = Member.objects.filter(
                        uid__in=member_uids, state=Member.States.Active.value
                    ).select_related("user")
                else:
                    members = Member.objects.filter(
                        network=network, state=Member.States.Active.value
                    ).select_related("user")
                if content.inappnotification_type.slug in ["start-day", "end-day"]:
                    if (
                        network.notification_settings
                        == Network.NotificationSettings.MANAGER.value
                    ):
                        members = Member.objects.filter(
                            uid=content.content.member.manager_id,
                            network=content.network,
                        )
                    elif (
                        network.notification_settings
                        == Network.NotificationSettings.RELAVANT.value
                    ):
                        members = Member.objects.filter(
                            manager=content.content.member.manager,
                            network=content.network,
                        )
                    else:
                        members = Member.objects.none()
            users = []
            for member in members.exclude(user=content.user):
                send_notification = True
                if (
                    content.inappnotification_type.slug == "new-network-member"
                    and member.member_role.role.slug == "external"
                ):
                    send_notification = False
                log_notification(member.user, content)
                if not member.role_details:
                    send_notification = False
                    continue
                if (
                    content.custom_privacy
                    and member.user.id not in content.custom_privacy
                ):
                    send_notification = False
                    continue

                if content.content_privacy:
                    content_privacy = content.content_privacy
                    role_details = member.role_details
                    for i in content_privacy:
                        if i in role_details and content_privacy[i] != role_details[i]:
                            send_notification = False
                            continue

                if (
                    content.channel_id
                    and not ChannelMember.objects.filter(
                        member=member,
                        state=ChannelMember.States.Active.value,
                        channel=content.channel,
                    ).exists()
                ):
                    send_notification = False
                    continue
                if isinstance(content.content, Comment):
                    comment = content.content

                    if (
                        comment.mentioned_users.exists()
                        and member.user in comment.mentioned_users.all()
                    ):
                        send_notification = False
                    if comment.parent and member.user == comment.parent.user:
                        send_notification = False
                if isinstance(
                    content.content,
                    (
                        Like,
                        Comment,
                        Rating,
                        Flag,
                        Follow,
                        Purchase,
                        RSVP,
                        Dislike,
                        Share,
                        Reminder,
                        Welcome,
                    ),
                ):
                    rel_content = content.content.content
                else:
                    rel_content = content.content
                try:
                    queryset = rel_content._meta.managers[0].filter(pk=rel_content.pk)
                    queryset = get_privacy_filtered_results(
                        member, queryset, member.user
                    )
                    if not queryset.exists():
                        send_notification = False
                except Exception as e:
                    print(e)
                    logger = logging.getLogger("send_notifications")
                    # print "Error while logging device information, UDID: %s" % udid
                    logger.error("Error while filtering query", exc_info=e)
                    pass

                if send_notification:
                    users.append(member.user)

            devices = Device.objects.filter(network=network, user__in=users)
            android_device_tokens = list(
                devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
            ios_device_tokens = list(
                devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
            web_device_tokens = list(
                devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
            data = content.prepare_notification_payload()
            devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
            send_batch_data_messages(devices, data)
        else:
            for contact in content.user.contactinformation_set.all():
                if not contact.user:
                    continue

                log_notification(content.user, content)

                if (
                    content.custom_privacy
                    and contact.user.id not in content.custom_privacy
                ):
                    continue
                if contact.user:
                    devices = contact.user.devices.filter(network=network)
                    android_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
                    ios_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
                    web_device_tokens = list(
                        devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
                    data = content.prepare_notification_payload()
                    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
                    send_batch_data_messages(devices, data)
    return


@task
def send_reminders(content):
    content = InAppNotifications.objects.get(uid=content)
    devices = user.devices.filter(network=content.network)
    android_device_tokens = list(
        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
    ios_device_tokens = list(devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
    web_device_tokens = list(devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))
    data = content.prepare_notification_payload()
    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
    send_batch_data_messages(devices, data)


@task
def send_layer_notification(username, conversation_id, message_type, message):
    sender = User.objects.get(username=username)
    client = pymongo.MongoClient(settings.MONGO_MESSAGE_URI)
    db = client.PeerbieChatDB

    conversation = db.conversations.find_one({"_id": ObjectId(conversation_id)})
    last_message = db.messages.find_one({"_id": ObjectId(conversation["lastMessage"])})

    if not conversation:
        return

    if last_message:
        sender = db.users.find_one({"_id": ObjectId(last_message["sender"])})
        sender = Profile.objects.get(uid=sender["username"]).user

    conversation_name = conversation["conversationName"]
    network_id = conversation["networkId"]

    if network_id and network_id != "contacts":
        network = Network.objects.get(uid=network_id)
    else:
        network = None

    title = self.network.formatted_name if self.network else "Contacts"
    if message:
        body = "%s: %s" % (sender.profile.get_full_name, message)
    else:
        body = "%s sent you a %s" % (sender.profile.get_full_name, message_type)

    if self.network:
        intent = "networks/%s" % str(network_id)
    else:
        intent = "contacts/"
    intent = intent + conversation_id
    intent = intent.replace("//", "/")
    data = {
        "url": URL_SCHEMA
               % {"intent": intent, "data": str(conversation_id)},
        "message_title": title,
        "message_body": body,
        "conversation_id": str(conversation_id),
        "network_id": self._network,
        "conversationName": conversation_name or sender.profile.get_full_name,
        "name": sender.profile.get_full_name,
        "username": str(sender.profile.uid),
        "image": sender.profile.image.url if sender.profile.image else None,
        "category": "message",
    }


    uids = db.users.find({"_id": {"$in": conversation["participants"]}}).distinct(
        "username"
    )

    if str(sender.profile.uid) in uids:
        uids.remove(str(sender.profile.uid))
    users = User.objects.filter(profile__uid__in=uids)
    devices = Device.objects.filter(user__in=users).filter(
            Q(network=network) | Q(network__isnull=True))
    android_device_tokens = list(
        devices.filter(os=Device.OperatingSystems.ANDROID.value).values_list("token", flat=True))
    ios_device_tokens = list(devices.filter(os=Device.OperatingSystems.IOS.value).values_list("token", flat=True))
    web_device_tokens = list(devices.filter(os=Device.OperatingSystems.DESKTOP.value).values_list("token", flat=True))

    devices = {"android": android_device_tokens, "ios": ios_device_tokens, "web": web_device_tokens}
    send_batch_data_messages(devices, data)



@task
def update_device_badge_count(data):

    string = data.get("near", "")
    try:
        lst = string.strip().split(",")
        lat, lon = (float(lst[0]), float(lst[1]))
        location = Point(lon, lat)
    except:
        location = None

    token = data.get("token")
    os = 1 if data.get("token") else 0
    udid = data.get("udid")
    Device.objects.filter(udid=udid).update(badge_count=0)
    device = Device.objects.filter(token=token, udid=udid).first()
    username = data.get("username")
    user = User.objects.get(username=username)
    update_last_login(None, user)
    if not device:
        device = Device.retrieve(os, udid, token, user, user.email, None, None)
    if device.user == user:
        device.badge_count = 0
        device.save()

        if location and user:
            profile = user.profile
            profile.point = location
            profile.save()

    return None


@task
def log_device(create_record, os, udid, token, user, email, city, network, location):
    if os is None:
        os = Device.OperatingSystems.DESKTOP.value
    if location:
        location = Point(location[0], location[1])
    try:
        # Once the device_log is modified to remove os/app version, stop sending os_version, app_version and
        # make needed changes
        if user:
            user = User.objects.get(id=user)
        device = Device.retrieve(os, udid, token, user, email, city, network)
        if create_record and location:
            records = Record.objects.filter(device=device).order_by("-created")
            if records and records[0].point:
                if records[0].point:
                    if (
                        find_distance_between_points(
                            records[0].point.y,
                            records[0].point.x,
                            location.y,
                            location.x,
                        )
                        > RECORD_LOCATION_DISTANCE
                    ):
                        if Device.objects.filter(udid=device.udid).exists():
                            Record.create(device, location=location)
            else:
                if Device.objects.filter(udid=device.udid, token=token).exists():
                    Record.create(device, location=location)
    except Exception as e:
        logger = logging.getLogger("important.devices.logging")
        # print "Error while logging device information, UDID: %s" % udid
        logger.error(
            "Error while logging device information,  UDID : '%s' token: '%s'"
            % (udid, token),
            exc_info=e,
        )