import logging
import datetime
from django.conf import settings

from django.core.management.base import BaseCommand
from users.models import IdentityProvider
from networks.tasks import provision_user

logger = logging.getLogger("commands")


class Command(BaseCommand):
    help = "Sync Azure AD"

    def handle(self, **options):
        for ad in IdentityProvider.objects.filter(
            provider=IdentityProvider.Providers.AZURE_AD.value
        ):
            if ad.config and "create" in ad.config:
                logger.info("Syncing AD of network", str(ad.network_id))
                provision_user(
                    ad.network_id,
                    invite=ad.config["invite"],
                    provider="azure",
                    sync=True,
                )
