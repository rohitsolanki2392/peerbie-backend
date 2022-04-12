"""Module includes management command that calculates expiring subscriptions."""
import csv
from io import StringIO
from django.core.mail import EmailMessage

from django.core.management.base import BaseCommand

from payments.models import CouponCode


class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        codes = []
        for i in range(1000):

            code = CouponCode.generate_coupon_code()
            coupon_code = CouponCode(code=code, active=True, network_type=5)
            coupon_code.coupon_type = 'appsumo'
            coupon_code.save()
            codes.append(code)
        csvfile = StringIO()
        writer = csv.writer(csvfile)
        writer.writerows(codes)

        email = EmailMessage(
            'AppSumo coupon codes',
            'AppSumo csv codes has been attached in email.',
            'no-reply@peerbie.com',
            ['kishorekdty@gmail.com'],
        )
        email.attach('file.csv', csvfile.getvalue(), 'text/csv')
        email.send()
