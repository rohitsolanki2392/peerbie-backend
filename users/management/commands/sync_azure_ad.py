import logging
import datetime
from django.conf import settings

from django.core.management.base import BaseCommand
from users.models import ServiceProvideroAuth
from networks.tasks import provision_user

logger = logging.getLogger('commands')



class Command(BaseCommand):
    help = "Sync Azure AD"

    def handle(self, **options):
        for ad in ServiceProvideroAuth.objects.filter(provider = ServiceProvideroAuth.Providers.AZURE_AD.value):
                logger.info("Syncing AD of network", ad.network_id)
                provision_user(ad.network_id, invite=False, provider='azure_ad', sync=True)
