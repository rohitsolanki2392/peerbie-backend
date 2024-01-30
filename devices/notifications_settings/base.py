# Notification service infrastructure
from bs4 import BeautifulSoup
import logging
from django.conf import settings

debug = logging.getLogger("debug.notifications")

DEAL_LIMIT = getattr(settings, "DEVICE_DEAL_LIMIT", 3)


class NotificationServiceError(Exception):
    "Any exception thrown by the notification services"
    pass


class NotificationServiceBase(object):
    """Dummy notification service that doesn't do anything at all"""

    def __init__(self, device):
        self._device = device

    @property
    def device(self):
        "Make sure we always use the same device, eliminating duplicates"
        return self._device.canonical

    def setting_enabled(self, slug):
        "Check the notification is enabled for this device"

        # Check on the user preferences
        if self.device.user:
            try:
                profile = self.device.user.profile
                return profile.notification_settings.filter(slug=slug).exists()
            except:
                return False

        # If the user isn't linked, then assume it's enabled
        return True

    @property
    def network(self):
        return None

    def can_send(self, slug):
        """Returns False if the device won't accept this notification"""
        return bool(self.device.token) and self.setting_enabled(slug)

    def prepare_notification(self, content):
        "Sends an event to the device"

        return self.send_notification(
            self.prepare_notification_payload(content), content=content
        )

    def send_notification(self, payload, content=None):
        "Sends the notification to the device, creating a receipt on success"
        from devices.models import NotificationReceipt, Device

        if not Device.objects.filter(udid=self.device.udid).exists():
            debug.debug("Device with udid %s no longer exists", str(self.device))
            return False

        # If there's a defined content, check there's not a receipt
        if content is not None:

            if NotificationReceipt.exists(self.device, content):
                result = True
                debug.debug(
                    "Notification for [%s] was already sent to device [%s] of user [%s]",
                    str(content),
                    str(self.device),
                    self.device.user.profile.get_full_name
                    if self.device.user
                    else None,
                )
            else:
                receipt = NotificationReceipt.create(self.device, content)
                payload = self.update_payload(payload, content, receipt)
                result = self.do_send_notification(payload, receipt)
                debug.debug(
                    "Notification for [%s] sent to device [%s] of user [%s]",
                    str(content),
                    str(self.device),
                    self.device.user.profile.get_full_name
                    if self.device.user
                    else None,
                )

        # Else just send the message
        else:
            debug.debug(
                "Non-content notification sent to device %s of user [%s]",
                str(self.device),
                self.device.user.profile.get_full_name if self.device.user else None,
            )
            result = self.do_send_notification(payload)

        return result

    def send_ondemand_notification(self, ondemand_notification, user):
        return self.send_notification(
            self.prepare_send_ondemand_notification(ondemand_notification, user),
            content=ondemand_notification,
        )

    def send_layer_notification(self, data):
        return self.send_notification(self.prepare_send_layer_notification(data))

    def prepare_send_ondemand_notification(self, ondemand_notification, user=None):
        return None

    def update_payload(self, payload, content, receipt):
        "updating payload"
        return None

    def prepare_send_layer_notification(self, data):
        return None

    def prepare_notification_payload(self, content):
        """Prepare payload for."""

        self.user = content.user

        collapse_key = (
            content.follow_url.replace("/", "_") if content.follow_url else ""
        )
        body = BeautifulSoup(content.generate_body()).text
        intent = ""
        title = self.network.formatted_name if self.network else "Contacts"
        if content.inappnotification_type.slug == "new-device-login":
            title = "Login Alert"
            intent = "login-alert/"
        intent = intent + content.follow_url if content.follow_url else ""
        intent = intent.replace("//", "/")
        payload = {
            "url": "",
            "message_title": title,
            "message_body": body,
            "uid": str(content.uid),
            "category": "other",
            "location_id": content.get_content_property("location_id"),
        }

        return (collapse_key, {"data": payload})

    def do_send_notification(self, payload, receipt=None):
        "Sends to FCM"
        from devices.models import NotificationReceipt

        if not payload:
            return
        collapse_key, data_raw = payload
        data = data_raw["data"]
        print("payload------------", payload)
        if self.user and self.user == self.device.user:
            return False

        response = self.fcm.notify_single_device(
            registration_id=self.device.token,
            data_message=data_raw,
            collapse_key=collapse_key,
            message_body=data["message_body"],
            message_title=data["message_title"],
            content_available=True,
        )
        print("////////////", response)
        self.device.badge_count += 1
        self.device.save()

        self.update_device_tokens(response)
        self.device.badge_count += 1
        self.device.save()
        if "errors" in response:
            if receipt:
                if NotificationReceipt.objects.filter(id=receipt.id).exists():
                    NotificationReceipt.objects.filter(id=receipt.id).delete()
        return True
