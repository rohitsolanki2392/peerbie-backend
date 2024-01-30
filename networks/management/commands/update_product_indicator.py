"""Module includes management command to update the trend indicators of product issues."""

from django.core.management.base import BaseCommand
from issues.models import Issue


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        for i in (
            Issue.objects.filter(product__isnull=False)
            .select_related("product")
            .distinct("product")
        ):
            i.product.update_indicators()
