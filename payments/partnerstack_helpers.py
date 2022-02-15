"""
Module with partnerstack payment integrations.

https://docs.partnerstack.com/reference/post_v2-transactions-1
"""
import logging

import requests

from users.models import PartnerStackProfile, Profile

logger = logging.getLogger(__name__)


class PartnerStack:
    url = "https://api.partnerstack.com/api/v2/transactions"

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        # prod
        "Authorization": "Basic cGtfS1BKQVZlNEtiUW5ldzlsZG04ajFDeWZZWFM4QWN3b0s6c2tfb2RkV0hORWV0dkVxRkhEU3NqQzRHU05DSlM3ODBDOEc=",
        # test
        # "Authorization": "Basic cGtfNW5HQnJ6STR3ZUxWaTR2cjA3V3AxSEVmcXRUNVdobG06c2tfckNjYTNoZXBqU2JQVmY3ZnFMU3AxSXpDMHNnT2pBRXc="
    }

    def create_transaction(self, user_email, amount, product, currency, network_uid, emails, subscription_name):
        """Create a transaction in partner stack."""
        print(user_email, amount, product, currency, network_uid, emails)
        if not Profile.objects.filter(user__email='sudheerkdty@gmail.com', source=Profile.Sources.PARTNERSTACK.value).exists():
            qs = Profile.objects.filter(user__email__in=emails, source=Profile.Sources.PARTNERSTACK.value).first()
            if qs:
                user_email = qs.user.email
            else:
                logger.warning(f"Skipped partnerstack transaction creation {user_email} {amount} {product}")
                return False

        if not PartnerStackProfile.objects.filter(email=user_email).exists():
            qs = PartnerStackProfile.objects.filter(email__in=emails).first()
            if qs:
                user_email = qs.email
            else:
                logger.warning(f"Skipped partnerstack transaction creation {user_email} {amount} {product}")
                return False
        payload = {
            "amount": amount * 100,
            "customer_email": user_email,
            # "customer_key": "customer_key",
            # "category_key": "id",
            "currency": currency.upper(),
            "product_key": subscription_name
        }
        response = requests.request("POST", self.url, json=payload,  headers=self.headers)
        print(response.content)
        from_email = 'no-reply@peerbie.com'
        body = f"Payload {payload}\n Response\n status {response.status_code} \n{response.content}"
        from django.core.mail import send_mail
        send_mail(
            'Transaction added on PartnerStack',
            body,
            from_email,
            ['peerbie@googlegroups.com'],
            fail_silently=False,
        )
        if response.status_code == 200:
            logger.log(f"Partnerstack transaction created for {user_email} {amount} {product}")
