import logging
import datetime
from django.conf import settings

from django.core.management.base import BaseCommand
from notifications.models import InAppNotifications, UsersInAppNotification
# from devices.models import Record

logger = logging.getLogger('commands')

RECORDS_DELETE_DAYS = getattr(settings, 'RECORDS_DELETE_DAYS', 180)
# device_delete_date = datetime.date.today() - datetime.timedelta(DEVICE_RECORDS_DELETE_DAYS)


class Command(BaseCommand):
    help = "cleaning up notifications more than three month old"

    def handle(self, **options):
        date = datetime.date.today() - datetime.timedelta(days=90)
        logger.info("cleaned up daily bulletins before "+date.strftime("%d-%m-%Y"))

        UsersInAppNotification.objects.filter(created__lte=date).delete()
        InAppNotifications.objects.filter(created__lte=date).delete()
