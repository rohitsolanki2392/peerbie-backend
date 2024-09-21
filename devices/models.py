import uuid
import pytz
import logging
from datetime import datetime, time
from django.db.models import Q
from django.contrib.gis.db import models
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

# from django.db.models import Manager
from django.db.utils import IntegrityError

from devices.notifications_settings import FCM
from geo.models import City
from networks.models import Network

from utils.datastructures import CustomEnum

from hashlib import sha1

logger = logging.getLogger("devices")


class DeviceManager(models.Manager):
    "Extra filters for devices"

    def from_token(self, token):
        "Filters devices with the defined token"
        token_hash = sha1(token.encode("utf-8")).hexdigest()
        return self.filter(token_hash=token_hash)

    def get_queryset(self, fetch_all=True):
        return (
            super(DeviceManager, self).get_queryset()
            if fetch_all
            else super(DeviceManager, self).get_queryset().filter(token__isnull=False)
        )


# Create your models here.
class Device(models.Model):
    """A mobile device"""

    objects = DeviceManager()

    class OperatingSystems(CustomEnum):
        ANDROID = 0
        IOS = 1
        DESKTOP = 2

    token = models.TextField(primary_key=True, db_index=True)
    udid = models.CharField(default=uuid.uuid4, editable=False, max_length=50)
    os = models.PositiveSmallIntegerField(choices=OperatingSystems.as_user_friendly())
    user = models.ForeignKey(
        User,
        related_name="devices",
        null=True,
        blank=True,
        db_index=True,
        on_delete=models.CASCADE,
    )
    token_hash = models.CharField(max_length=40, blank=True, null=True, db_index=True)
    email = models.CharField(max_length=100, blank=True, null=True)
    city = models.ForeignKey(
        City, related_name="devices", null=True, db_index=True, on_delete=models.CASCADE
    )

    # Timestamps
    created = models.DateTimeField(default=datetime.utcnow)
    modified = models.DateTimeField(auto_now=True)
    network = models.ForeignKey(
        "networks.Network", null=True, blank=True, on_delete=models.CASCADE
    )
    badge_count = models.PositiveSmallIntegerField(default=0)
    device_token = models.CharField(max_length=64, blank=True, null=True)
    # additional data to be stored as json dump
    device_data = models.CharField(max_length=1024, null=True, blank=True)

    def __str__(self):
        return "%s: %s" % (self.get_os_display(), self.udid)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["udid", "token"], name="udid_token_pairs")
        ]

    @classmethod
    def retrieve(cls, os, udid, token, user, email, city, network=None):
        """
        Retrieves a Device from the database. If one exists and the user hasn't
        been associated to it, it'll be associated.
        """
        # delete_log = True
        device = None

        try:
            network = Network.objects.filter(uid=network).only("uid").first()
        except:
            network = None

        if network:
            if cls.objects.filter(
                os=os, udid=udid, token=token, network=network
            ).exists():
                device = cls.objects.filter(
                    os=os, udid=udid, network=network, token=token
                ).first()
        else:
            if cls.objects.filter(
                os=os, udid=udid, token=token, network__isnull=True
            ).exists():
                device = cls.objects.filter(
                    os=os, udid=udid, token=token, network__isnull=True
                ).first()

        if not device:
            # If unable to fetch the device from db, create one new, with available data.
            if network:
                if udid:
                    device = cls(
                        os=os,
                        udid=udid,
                        token=token,
                        network=network,
                        user=user,
                        city_id=city,
                    )
                else:
                    device = cls(
                        os=os, token=token, network=network, user=user, city_id=city
                    )
            else:
                if udid:
                    device = cls(os=os, udid=udid, token=token, user=user, city_id=city)
                else:
                    device = cls(os=os, token=token, user=user, city_id=city)
            device.save()
            # delete_log = False

        # Update notification and profile information
        if (
            user
            and user.is_authenticated
            and ((device.user is None) or (device.user != user))
        ):
            device.user = user

        if network is not None:
            device.network = network
        if token is not None:
            device.token = token

        device.save()
        return device

    def save(self, *args, **kwargs):
        "Override to save the sha1 of the token"
        if self.token:
            hash = sha1(self.token.encode("utf-8"))
            self.token_hash = hash.hexdigest()

        return super(Device, self).save(*args, **kwargs)

    def merge(self, old_device):
        """Merge old device to new device, update records and delete the old_device."""
        from generic.models import Click

        if not self.user:
            self.user = old_device.user
        if not self.city:
            self.city = old_device.city
        if not self.email:
            self.email = old_device.email
        self.save()
        Record.objects.filter(device=old_device).update(device=self)
        NotificationReceipt.objects.filter(device=old_device).update(device=self)
        Click.objects.filter(device=old_device).update(device=self)
        old_device.delete()
        return

    # @property
    def notification_service(self, network):
        """The notification interface to use for this device, initialized"""
        return FCM(device=self, network=network)

    def send_notification(self, content):
        "Sends an event to this device"
        # Good ole' double-dispatch to the proper place
        network = getattr(content, "network", None)
        self.notification_service(network).prepare_notification(content)

    def send_ondemand_notification(self, ondemand_notification, network, user):
        return self.notification_service(network).send_ondemand_notification(
            ondemand_notification, user
        )

    def send_layer_notification(self, data):
        return self.notification_service(data["network"]).send_layer_notification(data)

    @property
    def canonical(self):
        """
        Eliminates duplicates for this device if they exist, and returns a
        'canonical' device.
        """
        # Find all devices with the same token and OS, but different UDID

        other_devices = Device.objects.filter(token_hash=self.token_hash).exclude(
            Q(token_hash=None) | Q(token_hash="")
        )
        other_devices = other_devices.filter(os=self.os)
        other_devices = other_devices.exclude(udid=self.udid)
        if (
            other_devices.count() == 1
            and not Device.objects.filter(udid=self.udid).exists()
        ):
            return other_devices[0]
        # Merge records into this one and delete the other devices
        if other_devices.exists():
            for device in other_devices:
                try:
                    if self.user.merchants.exists() == device.user.merchants.exists():
                        if Record.objects.filter(device=self):
                            Record.objects.filter(device__in=other_devices).update(
                                device=self
                            )
                        other_devices.delete()
                except:
                    pass

        return self


def create_device(cls, os, udid, token=None, network=None):
    """creating new device"""
    device = cls(os=os, udid=udid, token=token, network=network)
    # old_udid = []
    logger = logging.getLogger("commands")
    logger.info("Creating new device.")

    try:
        device.save()
    except IntegrityError:
        from django import db

        db.close_old_connections()
        logger = logging.getLogger("commands")
        logger.info(
            "Skipping saving of already saved device with UDID : '%s' token: '%s'"
            % (udid, token)
        )
        device = cls.objects.get_queryset(fetch_all=True).get(
            os=os, udid=udid, token=token, network=network
        )
    return device


class Record(models.Model):
    """Stores information about the location a device was spotted at"""

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device = models.ForeignKey(
        Device, related_name="history", db_index=True, on_delete=models.CASCADE
    )
    point = models.PointField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created",)

    def __str__(self):
        return "[%s] %s" % (
            self.created.strftime("%Y-%m-%d %H:%M:%S"),
            str(self.device),
        )

    @classmethod
    def create(cls, device, location=None):
        """
        Creates a record for a device, if the device doesn't exist, then it creates
        it.
        """
        record = cls(device=device, point=location)
        record.save()
        return record

    def save(self, *args, **kwargs):
        super(Record, self).save(*args, **kwargs)


class NotificationReceipt(models.Model):
    """
    Store one for each notification sent to make sure we are not sending the same
    notification to the user.
    """

    objects = models.Manager()
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    device = models.ForeignKey(
        Device, related_name="notifications", on_delete=models.CASCADE
    )
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    # The object that was sent
    content_type = models.ForeignKey(
        ContentType, db_index=True, on_delete=models.CASCADE
    )
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)
    content = GenericForeignKey("content_type", "content_uid")
    received = models.BooleanField(default=False)

    @classmethod
    def create(cls, device, content):
        """Creates a receipt, no questions asked"""
        receipt = cls(content=content, device=device)
        receipt.save()
        return receipt

    def save(self, *args, **kwargs):
        for field in [
            i.name
            for i in self._meta.get_fields()
            if (isinstance(i, models.DateTimeField) and getattr(self, i.name))
        ]:
            try:
                value = getattr(self, field).astimezone(pytz.utc)
            except:
                value = getattr(self, field)
            setattr(self, field, value)
        super(NotificationReceipt, self).save(*args, **kwargs)

    @classmethod
    def exists(cls, device, content):
        """Shortcut to check if a receipt exists for a given (device, content) pair on current day"""

        start = datetime.utcnow()
        start_time = time(hour=0, minute=0, second=0, microsecond=0)
        start = datetime.combine(start, start_time)
        qs = cls.objects.filter(
            device=device,
            content_type=ContentType.objects.get_for_model(content),
            content_uid=content.pk,
            created__gt=start,
        )
        return qs.exists()

    @classmethod
    def cull_for_content(cls, content):
        """Remove notifications sent for a content that has now become archived"""
        cls.objects.filter(content=content).delete()


class OnDemandNotification(models.Model):
    """
    Store notifications send by admin
    """

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=250)
    body = models.CharField(max_length=250)
    url = models.CharField(max_length=250, null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    targetedDevices = models.IntegerField(null=True, blank=True)

    # class Meta:
    #     db_table = 'devices_notification_ondemand'

    def __str__(self):
        return self.title

    @property
    def notification_payload(self):
        return {
            "title": self.title,
            "body": self.body,
            "url": self.url
        }

    def save(self, *args, **kwargs):
        for field in [
            i.name
            for i in self._meta.get_fields()
            if (isinstance(i, models.DateTimeField) and getattr(self, i.name))
        ]:
            try:
                value = getattr(self, field).astimezone(pytz.utc)
            except:
                value = getattr(self, field)
            setattr(self, field, value)
        super(OnDemandNotification, self).save(*args, **kwargs)


class AppVersion(models.Model):
    """
    Holds information about Mobile App releases.
    """

    class App(CustomEnum):
        IOS = 0
        ANDROID = 1

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    app = models.PositiveSmallIntegerField(
        choices=App.as_user_friendly(), default=App.IOS
    )
    name = models.CharField(max_length=250)
    version = models.CharField(max_length=10)
    minimum_version = models.CharField(max_length=10)

    # @property
    # def simplified(self):
    #     return {
    #         'name': self.name,
    #         'version': self.version,
    #         'minimum_version': self.minimum_version
    #     }