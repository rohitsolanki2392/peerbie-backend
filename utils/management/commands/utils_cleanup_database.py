import logging
import datetime
from django.conf import settings

from django.core.management.base import NoArgsCommand
from devices.models import Record

logger = logging.getLogger('commands')

DEVICE_RECORDS_DELETE_DAYS = getattr(settings, 'DEVICE_RECORDS_DELETE_DAYS', 90)
device_delete_date = datetime.date.today() - datetime.timedelta(DEVICE_RECORDS_DELETE_DAYS)


class Command(NoArgsCommand):
    help = "cleaning up bulletins and email receipts more than one month old"

    def handle_noargs(self, **options):
        date = datetime.date.today() - datetime.timedelta(days=30)
        logger.info("cleaned up daily bulletins before "+date.strftime("%d-%m-%Y"))
        logger.info("cleaned up weekly bulletins before "+date.strftime("%d-%m-%Y"))
        logger.info("cleaned up email receipts before "+date.strftime("%d-%m-%Y"))
        Record.objects.filter(created__lt=device_delete_date).delete()
        logger.info("cleaned up email device records before "+device_delete_date.strftime("%d-%m-%Y"))
