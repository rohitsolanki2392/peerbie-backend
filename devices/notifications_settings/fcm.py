from __future__ import absolute_import

# import urllib
from bs4 import BeautifulSoup

from django.conf import settings
from django.contrib.gis.measure import D
from django.utils import translation

from utils.pyfcm import FCMNotification
from .base import NotificationServiceBase
from networks.models import Network, Member
from posts.models import Post
from folders.models import ToDoList
from django.contrib.contenttypes.models import ContentType
from issues.models import ToDo
from notifications.models import (
    InAppNotificationReport,
    InAppNotificationType,
    InAppNotifications,
)
from django.core.mail import EmailMessage

import logging
import os
from google.oauth2 import service_account
from google.auth.transport.requests import Request

debug = logging.getLogger("debug.notifications")

DEVICES_FCM_KEY = getattr(settings, "DEVICES_FCM_KEY", "")
URL_SCHEMA = "otspeerbie://%(intent)s/%(data)s"
MERCHANT_URL_SCHEMA = "otsdsmerch://%(intent)s/%(data)s"
BULLETIN_RADIUS = D(mi=settings.DEFAULT_MAX_RADIUS_MI).m
FCM_KEYS = getattr(settings, "FCM_KEYS", {})

credentials = service_account.Credentials.from_service_account_file(
    settings.FCM_SERVER_KEY_PATH,
    scopes=["https://www.googleapis.com/auth/firebase.messaging"]
)

def get_bearer_token():
    if not credentials.valid or credentials.expired:  # Check if token is invalid or expired
        credentials.refresh(Request())  # Automatically refresh the token
    return credentials.token


class FCM(NotificationServiceBase):
    """Google Cloud Messaging notification service for Android devices"""

    def __init__(self, *args, **kwargs):
        """Initialize the notification service"""
        self.fcm = FCMNotification(api_key=get_bearer_token())
        self._network = None
        self.user = None
        self.content = None

        network = kwargs.pop("network", None)
        device = kwargs.pop("device")
        if network:
            if isinstance(network, str):
                network = str(network)
            elif isinstance(network, object):
                network = str(network.uid)
            self._network = network
            # if network in FCM_KEYS:
            #     self.fcm = FCMNotification(api_key=FCM_KEYS[network])
            # else:
            #     if self.network and self.network.get_sub_type:
            #         if self.network.get_sub_type.lower() in FCM_KEYS:
            #             self.fcm = FCMNotification(api_key=FCM_KEYS[self.network.get_sub_type.lower()])
            #     elif self.network.get_network_type in FCM_KEYS:
            #         self.fcm = FCMNotification(api_key=FCM_KEYS[self.network.get_network_type])

        super(FCM, self).__init__(device, *args, **kwargs)

    @property
    def network(self):
        return Network.objects.get(uid=self._network) if self._network else None

    def prepare_notification_payload(self, content):
        """Prepare payload for an offer purchase"""

        self.user = content.user
        self.content = content

        try:
            locale = self.device.user.profile.get_default_locale
            translation.activate(locale)
        except Exception as e:
            print("Locale Exception-----------", e)

        # collapse_key = content.follow_url.replace('/', '_') if content.follow_url else ''
        collapse_key = None
        body = BeautifulSoup(content.generate_body()).text
        title = self.network.formatted_name if self.network else "Contacts"
        if self.network:
            intent = "networks/%s" % str(self.network.uid)
        else:
            intent = "contacts/"
        intent = intent + content.follow_url if content.follow_url else ""
        intent = intent.replace("//", "/")
        member_id = (
            content.get_content_property("member_id") or content.content_uid
            if isinstance(content.content, Member)
            else None
        )
        category = content.content.__class__.__name__.lower()
        if isinstance(content.content, Post):
            category = Post.Types.to_slug(content.content.type)
        elif "like" in content.inappnotification_type.slug:
            category = "like"
        elif "member-request" in content.inappnotification_type.slug:
            category = content.inappnotification_type.slug

        payload = {
            "url": URL_SCHEMA % {"intent": intent, "data": str(content.uid)},
            "message_title": title,
            "message_body": body,
            "uid": str(content.uid),
            "network_id": self._network,
            "type": self.network.get_network_type if self.network else None,
            "category": category,
            "channel_id": content.get_content_property("channel_id")
            or content.get_content_property("channel_id"),
            "location_id": content.get_content_property("location_id"),
            "post_id": content.get_content_property("post_uid"),
            "member_id": str(member_id) if member_id else None,
            "badge": self.device.badge_count + 1,
            "collection_id": content.collection_id,
            "username": content.user.username,
            "slug": content.inappnotification_type.slug,
        }
        if getattr(content, "content", None):
            payload["contentType"] = content.content.__class__.__name__
            payload["contentUid"] = str(content.content.pk)

            if content.content_type.model == "issue":
                payload["contentType"] = (
                    "ToDo"
                    if ToDo.objects.filter(uid=content.content_uid).exists()
                    else "Issue"
                )
                payload["contentUid"] = str(content.content_uid)
            if content.content_type.model == "folder":
                payload["contentType"] = (
                    "ToDoList"
                    if ToDoList.objects.filter(uid=content.content_uid).exists()
                    else "Folder"
                )
                payload["contentUid"] = str(content.content_uid)

            if content.content_type.model == "useractivitylog":
                payload["contentType"] = "Post"
                payload["contentUid"] = str(content.content.post_id)

            if content.content.__class__.__name__ == "Comment":
                if getattr(content.content, "content", None) and isinstance(
                    content.content.content, Post
                ):
                    payload["contentType"] = "Post"
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                elif (
                    getattr(content.content, "content", None)
                    and content.content.content_type.model == "issue"
                ):

                    payload["contentType"] = (
                        "ToDo"
                        if ToDo.objects.filter(uid=content.content.content_uid).exists()
                        else "Issue"
                    )
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                elif (
                    getattr(content.content, "content", None)
                    and content.content.content_type.model == "folder"
                ):

                    payload["contentType"] = (
                        "ToDoList"
                        if ToDoList.objects.filter(
                            uid=content.content.content_uid
                        ).exists()
                        else "Folder"
                    )
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                payload["parentCommentUid"] = (
                    str(content.content.get_parent().uid)
                    if getattr(content.content, "get_parent", None)
                    else None
                )
            if content.inappnotification_type.slug in [
                "forgot-end-day",
                "forgot-start-day",
            ]:
                payload["contentType"] = "StatusUpdate"
            if content.inappnotification_type.slug in [
                "pending-tasks-complete",
                "create-todo-tasks",
                "congrats-end-day",
            ]:
                payload["contentType"] = "TaskUpdate"
            payload["slug"] = content.inappnotification_type.slug

        return (collapse_key, {"data": payload})

    def prepare_send_layer_notification(self, data):

        self.user = data.get("sender")

        collapse_key = None
        title = self.network.formatted_name if self.network else "Contacts"
        if data["message"]:
            body = "%s: %s" % (data["name"], data["message"])
        else:
            body = "%s sent you a %s" % (data["name"], data["message_type"])
        # if data['message_type'] == 'text':
        #     body = data['message']
        if self.network:
            intent = "networks/%s" % str(self.network.uid)
        else:
            intent = "contacts/"
        intent = intent + data["conversation_id"]
        intent = intent.replace("//", "/")
        badge_count = self.device.badge_count + 1
        payload = {
            "url": URL_SCHEMA
            % {"intent": intent, "data": str(data["conversation_id"])},
            "message_title": title,
            "message_body": body,
            "conversation_id": str(data["conversation_id"]),
            "network_id": self._network,
            "conversationName": data["conversation_name"] or data["name"],
            "name": data["name"],
            "username": data["username"],
            "image": data["profile_pic"],
            "category": "message",
            "badge": str(badge_count),
        }

        # custom = {'dsp': {'nav': URL_SCHEMA % {'intent': intent}}}

        return (collapse_key, {"data": payload})

    # def prepare_offer_payload(self, offer):
    #     "Prepares payload for an offer notification"

    #     collapse_key = 'offer_%s' % offer.uid
    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'offers', 'data': str(offer.uid)},
    #         'title': _('dealsnapt Deals'),
    #         'message': offer.notification_title,
    #         'uid': str(offer.uid),
    #         'content_type': 'offers',
    #     }
    #     if offer.type == offer.Types.FLASH_DEAL:
    #         data['t'] = 2

    #     return (collapse_key, data)

    # def prepare_event_payload(self, event):
    #     """Prepares payload for an event notification"""

    #     collapse_key = 'event_%s' % str(event.uid)
    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'events', 'data': str(event.uid)},
    #         'title': event.name,
    #         'description': event.description,
    #         'uid': str(event.uid),
    #         'content_type': 'events',
    #         't': 3
    #     }

    #     return (collapse_key, data)

    # def prepare_url_payload(self, title='', description='', url=''):
    #     """Prepares payload for a URL notification"""

    #     # Create a hash for the notification information
    #     collapse_key_hash = sha1()
    #     collapse_key_hash.update(title)
    #     collapse_key_hash.update(description)
    #     collapse_key_hash.update(url)
    #     collapse_key = "notification_%s" % collapse_key_hash.hexdigest()

    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'notification', 'data': 'load_url'},
    #         'load_url': url,
    #         'title': _(title),
    #         'message': _(description)
    #     }

    #     return (collapse_key, data)

    def do_send_notification(self, payload, receipt=None):
        "Sends to FCM"
        from devices.models import NotificationReceipt, OnDemandNotification

        collapse_key, data_raw = payload
        data = data_raw["data"]
        if not isinstance(self.content, OnDemandNotification):
            if self.content and self.content.inappnotification_type.slug not in [
                "new-reminder",
                "forgot-start-day",
                "create-todo-tasks",
                "forgot-end-day",
                "pending-tasks-complete",
                "congrats-end-day",
            ]:
                if self.user and self.user == self.device.user:
                    return False

        try:
            response = self.fcm.notify_single_device(
                registration_id=self.device.token,
                data_message=data_raw,
                collapse_key=collapse_key,
                message_body=data["message_body"],
                message_title=data["message_title"],
                content_available=True,
                os_type=self.device.os,
                sound="default",
                badge=self.device.badge_count,
            )
            self.device.badge_count += 1
            try:
                self.device.save()
            except:
                pass

            self.update_device_tokens(response)
            if "errors" in response:
                if receipt:
                    if NotificationReceipt.objects.filter(id=receipt.id).exists():
                        NotificationReceipt.objects.filter(id=receipt.id).delete()
            return True
        except Exception as e:
            print("Notification Exception")
            print(e)
            # msg = EmailMessage(
            #     "Notification Exception",
            #     str(e),
            #     to=["kishorekdty@gmail.com"],
            #     from_email=None,
            # )
            # msg.content_subtype = "html"
            # msg.send()
            pass
        return False

    def update_device_tokens(self, response):
        """
        Checks if there are new canonical tokens for a device and updates them on
        the DB.
        """
        from devices.models import OnDemandNotification

        try:
            if isinstance(self.content, OnDemandNotification):
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="external-demand-notification"
                )
                content = InAppNotifications.objects.get_or_create(
                    user=self.network.admin if self.network else None,
                    content_type=ContentType.objects.get_for_model(self.content),
                    content_uid=self.content.uid,
                    network=self.network,
                    inappnotification_type=inappnotification_type,
                )[0]
            else:
                content = self.content
            if content:
                report = InAppNotificationReport(
                    notification=content, device=self.device
                )
                report.multicast_id = ",".join(
                    [str(c) for c in response["multicast_ids"]]
                )
                message_id = response["results"][0].get("message_id", None)
                report.message_id = (
                    message_id[:49]
                    if message_id and isinstance(message_id, str)
                    else None
                )
                report.status_message = response["results"][0].get("error", None)
                try:
                    report.save()
                except:
                    pass
                if report.status_message == "NotRegistered":
                    # if report.status_message in [
                    #         'MissingRegistration',
                    #         'MismatchSenderId',
                    #         'NotRegistered', 'InvalidRegistration']:
                    self.device.delete()
                    report.delete()
        except Exception as e:
            print("some errors caused with report: ", e)
            pass

        # # Handling errors
        # if 'errors' in response:
        #     for error, tokens in response['errors'].items():
        #         # Check for errors and act accordingly
        #         if error == 'NotRegistered':
        #             # Remove token from database
        #             for token in tokens:
        #                 devices = Device.objects.from_token(token).\
        #                     filter(os=Device.OperatingSystems.ANDROID.value)

        #                 # Output the devices before removing
        #                 for dev in devices:
        #                     debug.info("Unlinking Android device [%s]", str(dev.udid))
        #                     dev.token = ''
        #                     dev.save()

        # if not ('canonical' in response):
        #     return

        # # If there are GCID updates, process them
        # for old_token, new_token in response['canonical'].items():
        #     if Device.objects.filter(token=new_token, os=Device.OperatingSystems.ANDROID.value).exists():
        #         existing_device = Device.objects.filter(token=new_token, os=Device.OperatingSystems.ANDROID.value)[0]
        #         existing_device.merge(self.device)

        #     devices = Device.objects.filter(token=old_token, os=Device.OperatingSystems.ANDROID.value)
        #     for device in devices:
        #         device.token = new_token
        #         device.save()

    def prepare_send_ondemand_notification(self, ondemand_notification, user=None):
        "Prepares payload for an on demand notification"

        self.user = user
        self.content = ondemand_notification

        url = "bulaapp://%s" % ondemand_notification.url
        data = {
            "url": ondemand_notification.url,
            "message_title": ondemand_notification.title,
            "message_body": ondemand_notification.body,
            "t": 6,
            "badge": self.device.badge_count + 1,
        }
        return (url, {"data": data})

    def update_payload(self, payload, content, receipt):
        "updating payload"
        payload[1]["receipt"] = str(receipt.pk)
        return payload


class FCMB(NotificationServiceBase):
    """Google Cloud Messaging notification service for Android devices"""

    def __init__(self, *args, **kwargs):
        """Initialize the notification service"""
        self.fcm = FCMNotification(api_key=get_bearer_token())
        self._network = None
        self.user = None
        self.content = None

        network = kwargs.pop("network", None)
        device = kwargs.pop("device")
        if network:
            if isinstance(network, str):
                network = str(network)
            elif isinstance(network, object):
                network = str(network.uid)
            self._network = network
            # if network in FCM_KEYS:
            #     self.fcm = FCMNotification(api_key=FCM_KEYS[network])
            # else:
            #     if self.network and self.network.get_sub_type:
            #         if self.network.get_sub_type.lower() in FCM_KEYS:
            #             self.fcm = FCMNotification(api_key=FCM_KEYS[self.network.get_sub_type.lower()])
            #     elif self.network.get_network_type in FCM_KEYS:
            #         self.fcm = FCMNotification(api_key=FCM_KEYS[self.network.get_network_type])

        super(FCM, self).__init__(device, *args, **kwargs)

    @property
    def network(self):
        return Network.objects.get(uid=self._network) if self._network else None

    def prepare_notification_payload(self, content):
        """Prepare payload for an offer purchase"""

        self.user = content.user
        self.content = content

        try:
            locale = self.device.user.profile.get_default_locale
            translation.activate(locale)
        except Exception as e:
            print("Locale Exception-----------", e)

        # collapse_key = content.follow_url.replace('/', '_') if content.follow_url else ''
        collapse_key = None
        body = BeautifulSoup(content.generate_body()).text
        title = self.network.formatted_name if self.network else "Contacts"
        if self.network:
            intent = "networks/%s" % str(self.network.uid)
        else:
            intent = "contacts/"
        intent = intent + content.follow_url if content.follow_url else ""
        intent = intent.replace("//", "/")
        member_id = (
            content.get_content_property("member_id") or content.content_uid
            if isinstance(content.content, Member)
            else None
        )
        category = content.content.__class__.__name__.lower()
        if isinstance(content.content, Post):
            category = Post.Types.to_slug(content.content.type)
        elif "like" in content.inappnotification_type.slug:
            category = "like"
        elif "member-request" in content.inappnotification_type.slug:
            category = content.inappnotification_type.slug

        payload = {
            "url": URL_SCHEMA % {"intent": intent, "data": str(content.uid)},
            "message_title": title,
            "message_body": body,
            "uid": str(content.uid),
            "network_id": self._network,
            "type": self.network.get_network_type if self.network else None,
            "category": category,
            "channel_id": content.get_content_property("channel_id")
            or content.get_content_property("channel_id"),
            "location_id": content.get_content_property("location_id"),
            "post_id": content.get_content_property("post_uid"),
            "member_id": str(member_id) if member_id else None,
            "badge": self.device.badge_count + 1,
            "collection_id": content.collection_id,
            "username": content.user.username,
            "slug": content.inappnotification_type.slug,
        }
        if getattr(content, "content", None):
            payload["contentType"] = content.content.__class__.__name__
            payload["contentUid"] = str(content.content.pk)

            if content.content_type.model == "issue":
                payload["contentType"] = (
                    "ToDo"
                    if ToDo.objects.filter(uid=content.content_uid).exists()
                    else "Issue"
                )
                payload["contentUid"] = str(content.content_uid)
            if content.content_type.model == "folder":
                payload["contentType"] = (
                    "ToDoList"
                    if ToDoList.objects.filter(uid=content.content_uid).exists()
                    else "Folder"
                )
                payload["contentUid"] = str(content.content_uid)

            if content.content_type.model == "useractivitylog":
                payload["contentType"] = "Post"
                payload["contentUid"] = str(content.content.post_id)

            if content.content.__class__.__name__ == "Comment":
                if getattr(content.content, "content", None) and isinstance(
                    content.content.content, Post
                ):
                    payload["contentType"] = "Post"
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                elif (
                    getattr(content.content, "content", None)
                    and content.content.content_type.model == "issue"
                ):

                    payload["contentType"] = (
                        "ToDo"
                        if ToDo.objects.filter(uid=content.content.content_uid).exists()
                        else "Issue"
                    )
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                elif (
                    getattr(content.content, "content", None)
                    and content.content.content_type.model == "folder"
                ):

                    payload["contentType"] = (
                        "ToDoList"
                        if ToDoList.objects.filter(
                            uid=content.content.content_uid
                        ).exists()
                        else "Folder"
                    )
                    payload["contentUid"] = str(content.content.content_uid)
                    payload["comment_id"] = str(content.content_uid)
                payload["parentCommentUid"] = (
                    str(content.content.get_parent().uid)
                    if getattr(content.content, "get_parent", None)
                    else None
                )
            if content.inappnotification_type.slug in [
                "forgot-end-day",
                "forgot-start-day",
            ]:
                payload["contentType"] = "StatusUpdate"
            if content.inappnotification_type.slug in [
                "pending-tasks-complete",
                "create-todo-tasks",
                "congrats-end-day",
            ]:
                payload["contentType"] = "TaskUpdate"
            payload["slug"] = content.inappnotification_type.slug

        return (collapse_key, {"data": payload})

    def prepare_send_layer_notification(self, data):

        self.user = data.get("sender")

        collapse_key = None
        title = self.network.formatted_name if self.network else "Contacts"
        if data["message"]:
            body = "%s: %s" % (data["name"], data["message"])
        else:
            body = "%s sent you a %s" % (data["name"], data["message_type"])
        # if data['message_type'] == 'text':
        #     body = data['message']
        if self.network:
            intent = "networks/%s" % str(self.network.uid)
        else:
            intent = "contacts/"
        intent = intent + data["conversation_id"]
        intent = intent.replace("//", "/")
        badge_count = self.device.badge_count + 1
        payload = {
            "url": URL_SCHEMA
            % {"intent": intent, "data": str(data["conversation_id"])},
            "message_title": title,
            "message_body": body,
            "conversation_id": str(data["conversation_id"]),
            "network_id": self._network,
            "conversationName": data["conversation_name"] or data["name"],
            "name": data["name"],
            "username": data["username"],
            "image": data["profile_pic"],
            "category": "message",
            "badge": str(badge_count),
        }

        # custom = {'dsp': {'nav': URL_SCHEMA % {'intent': intent}}}

        return (collapse_key, {"data": payload})

    # def prepare_offer_payload(self, offer):
    #     "Prepares payload for an offer notification"

    #     collapse_key = 'offer_%s' % offer.uid
    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'offers', 'data': str(offer.uid)},
    #         'title': _('dealsnapt Deals'),
    #         'message': offer.notification_title,
    #         'uid': str(offer.uid),
    #         'content_type': 'offers',
    #     }
    #     if offer.type == offer.Types.FLASH_DEAL:
    #         data['t'] = 2

    #     return (collapse_key, data)

    # def prepare_event_payload(self, event):
    #     """Prepares payload for an event notification"""

    #     collapse_key = 'event_%s' % str(event.uid)
    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'events', 'data': str(event.uid)},
    #         'title': event.name,
    #         'description': event.description,
    #         'uid': str(event.uid),
    #         'content_type': 'events',
    #         't': 3
    #     }

    #     return (collapse_key, data)

    # def prepare_url_payload(self, title='', description='', url=''):
    #     """Prepares payload for a URL notification"""

    #     # Create a hash for the notification information
    #     collapse_key_hash = sha1()
    #     collapse_key_hash.update(title)
    #     collapse_key_hash.update(description)
    #     collapse_key_hash.update(url)
    #     collapse_key = "notification_%s" % collapse_key_hash.hexdigest()

    #     data = {
    #         'url': URL_SCHEMA % {'intent': 'notification', 'data': 'load_url'},
    #         'load_url': url,
    #         'title': _(title),
    #         'message': _(description)
    #     }

    #     return (collapse_key, data)

    def do_send_notification(self, payload, receipt=None):
        "Sends to FCM"
        from devices.models import NotificationReceipt, OnDemandNotification

        collapse_key, data_raw = payload
        data = data_raw["data"]
        if not isinstance(self.content, OnDemandNotification):
            if self.content and self.content.inappnotification_type.slug not in [
                "new-reminder",
                "forgot-start-day",
                "create-todo-tasks",
                "forgot-end-day",
                "pending-tasks-complete",
                "congrats-end-day",
            ]:
                if self.user and self.user == self.device.user:
                    return False

        try:
            response = self.fcm.notify_single_device(
                registration_id=self.device.token,
                data_message=data_raw,
                collapse_key=collapse_key,
                message_body=data["message_body"],
                message_title=data["message_title"],
                content_available=True,
                os_type=self.device.os,
                sound="default",
                badge=self.device.badge_count,
            )
            self.device.badge_count += 1
            try:
                self.device.save()
            except:
                pass

            self.update_device_tokens(response)
            if "errors" in response:
                if receipt:
                    if NotificationReceipt.objects.filter(id=receipt.id).exists():
                        NotificationReceipt.objects.filter(id=receipt.id).delete()
            return True
        except Exception as e:
            print("Notification Exception")
            print(e)
            # msg = EmailMessage(
            #     "Notification Exception",
            #     str(e),
            #     to=["kishorekdty@gmail.com"],
            #     from_email=None,
            # )
            # msg.content_subtype = "html"
            # msg.send()
            pass
        return False

    def update_device_tokens(self, response):
        """
        Checks if there are new canonical tokens for a device and updates them on
        the DB.
        """
        from devices.models import OnDemandNotification

        try:
            if isinstance(self.content, OnDemandNotification):
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="external-demand-notification"
                )
                content = InAppNotifications.objects.get_or_create(
                    user=self.network.admin if self.network else None,
                    content_type=ContentType.objects.get_for_model(self.content),
                    content_uid=self.content.uid,
                    network=self.network,
                    inappnotification_type=inappnotification_type,
                )[0]
            else:
                content = self.content
            if content:
                report = InAppNotificationReport(
                    notification=content, device=self.device
                )
                report.multicast_id = ",".join(
                    [str(c) for c in response["multicast_ids"]]
                )
                message_id = response["results"][0].get("message_id", None)
                report.message_id = (
                    message_id[:49]
                    if message_id and isinstance(message_id, str)
                    else None
                )
                report.status_message = response["results"][0].get("error", None)
                try:
                    report.save()
                except:
                    pass
                if report.status_message == "NotRegistered":
                    # if report.status_message in [
                    #         'MissingRegistration',
                    #         'MismatchSenderId',
                    #         'NotRegistered', 'InvalidRegistration']:
                    self.device.delete()
                    report.delete()
        except Exception as e:
            print("some errors caused with report: ", e)
            pass

        # # Handling errors
        # if 'errors' in response:
        #     for error, tokens in response['errors'].items():
        #         # Check for errors and act accordingly
        #         if error == 'NotRegistered':
        #             # Remove token from database
        #             for token in tokens:
        #                 devices = Device.objects.from_token(token).\
        #                     filter(os=Device.OperatingSystems.ANDROID.value)

        #                 # Output the devices before removing
        #                 for dev in devices:
        #                     debug.info("Unlinking Android device [%s]", str(dev.udid))
        #                     dev.token = ''
        #                     dev.save()

        # if not ('canonical' in response):
        #     return

        # # If there are GCID updates, process them
        # for old_token, new_token in response['canonical'].items():
        #     if Device.objects.filter(token=new_token, os=Device.OperatingSystems.ANDROID.value).exists():
        #         existing_device = Device.objects.filter(token=new_token, os=Device.OperatingSystems.ANDROID.value)[0]
        #         existing_device.merge(self.device)

        #     devices = Device.objects.filter(token=old_token, os=Device.OperatingSystems.ANDROID.value)
        #     for device in devices:
        #         device.token = new_token
        #         device.save()

    def prepare_send_ondemand_notification(self, ondemand_notification, user=None):
        "Prepares payload for an on demand notification"

        self.user = user
        self.content = ondemand_notification

        url = "bulaapp://%s" % ondemand_notification.url
        data = {
            "url": ondemand_notification.url,
            "message_title": ondemand_notification.title,
            "message_body": ondemand_notification.body,
            "t": 6,
            "badge": self.device.badge_count + 1,
        }
        return (url, {"data": data})

    def update_payload(self, payload, content, receipt):
        "updating payload"
        payload[1]["receipt"] = str(receipt.pk)
        return payload