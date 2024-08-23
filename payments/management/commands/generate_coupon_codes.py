"""Module includes management command that calculates expiring subscriptions."""
import csv
from io import StringIO
from django.core.mail import EmailMessage

from django.core.management.base import BaseCommand

from payments.models import CouponCode
from django.conf import settings


class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        csvfile = StringIO()
        writer = csv.writer(csvfile)
        counter = 1000
        while counter > 0:

            code = CouponCode.generate_coupon_code()
            if not CouponCode.objects.filter(code=code).exists():
                coupon_code = CouponCode(code=code, active=True, network_type=5)
                coupon_code.coupon_type = "appsumo"
                coupon_code.save()
                writer.writerow([code])
                counter -= 1

        email = EmailMessage(
            "AppSumo coupon codes",
            "AppSumo csv codes has been attached in email.",
            settings.DEFAULT_FROM_EMAIL,
            ["kishorekdty@gmail.com"],
        )
        email.attach("file.csv", csvfile.getvalue(), "text/csv")
        email.send()