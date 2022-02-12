"""
Module with partnerstack payment integrations.

https://docs.partnerstack.com/reference/post_v2-transactions-1
"""
import logging

import requests

from users.models import PartnerStackProfile

logger = logging.getLogger(__name__)


class PartnerStack:
    url = "https://api.partnerstack.com/api/v2/transactions"

    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": "Basic c2VtaWhAcGVlcmJpZS5jb206UGVlckJpZTIzIQ=="
    }

    def create_transaction(self, user_email, amount, product, currency):
        """Create a transaction in partnerstack."""
        if not PartnerStackProfile.objects.filter(email=user_email).exists():
            logger.warning(f"Skipped partnerstack transaction creation {user_email} {amount} {product}")
            return False
        payload = {
            "amount": amount,
            "customer_email": user_email,
            # "customer_key": "customer_key",
            # "category_key": "id",
            "currency": currency,
            "product_key": product
        }
        response = requests.request("POST", self.url, json=payload,  headers=self.headers)
        if response.status_code == 200:
            logger.log(f"Partnerstack transaction created for {user_email} {amount} {product}")
