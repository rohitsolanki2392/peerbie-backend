
from django.core.management.base import BaseCommand

from utils.loggers import VisitLogger



class Command(BaseCommand):
    help = "Fetch messages from rabbitmq and create DB entries for post/comment visits"

    def handle(self, *args, **options):

        VisitLogger.process_messages()
