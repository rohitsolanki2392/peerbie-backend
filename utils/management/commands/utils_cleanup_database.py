import logging
import datetime
from django.conf import settings

from django.core.management.base import BaseCommand
from notifications.models import (
    InAppNotifications,
    UsersInAppNotification,
    InAppNotificationReport,
)
from devices.models import NotificationReceipt

logger = logging.getLogger("commands")

RECORDS_DELETE_DAYS = getattr(settings, "RECORDS_DELETE_DAYS", 180)


# device_delete_date = datetime.date.today() - datetime.timedelta(DEVICE_RECORDS_DELETE_DAYS)


class Command(BaseCommand):
    help = "cleaning up notifications more than 45 days old"

    def handle(self, **options):
        date = datetime.date.today() - datetime.timedelta(days=45)

        report = InAppNotificationReport.objects.count()
        user_not = UsersInAppNotification.objects.count()
        noti_rece = NotificationReceipt.objects.count()
        inapp_not = InAppNotifications.objects.count()

        logger.info(
            "report: " + report + " , user_not: ",
            user_not,
            " , noti_rece: " + noti_rece + " , inapp_not: " + inapp_not,
        )

        UsersInAppNotification.objects.filter(created__date__lte=date).delete()
        NotificationReceipt.objects.filter(created__date__lte=date).delete()
        InAppNotifications.objects.filter(created__date__lte=date).delete()

        report = InAppNotificationReport.objects.count()
        user_not = UsersInAppNotification.objects.count()
        noti_rece = NotificationReceipt.objects.count()
        inapp_not = InAppNotifications.objects.count()

        logger.info(
            "report: " + report + " , user_not: ",
            user_not,
            " , noti_rece: " + noti_rece + " , inapp_not: " + inapp_not,
        )

        logger.info(
            "cleaned up daily notifications before " + date.strftime("%d-%m-%Y")
        )
        from utils.oauth.msoauth import get_authorization_request_url

        get_authorization_request_url()
