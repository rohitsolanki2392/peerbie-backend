from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle

from api.views import BaseView
from payments.models import CouponCode
from rest_framework.response import Response


class CouponVerifyView(BaseView):
    permission_classes = (AllowAny,)
    throttle_classes = [AnonRateThrottle]

    def get_rate(self):
        return "50/day"

    def get(self, request, coupon_code):
        coupon = CouponCode.objects.filter(code=coupon_code, active=True).first()
        if coupon and coupon.coupon_type == CouponCode.APPSUMO:
            return Response(
                {"valid": True if coupon else False, "type": coupon.coupon_type}
            )
        elif coupon and coupon.coupon_type in [CouponCode.F6S, CouponCode.CES]:
            return Response(
                {
                    "valid": True,
                    "type": coupon.coupon_type,
                    "payment_required": coupon.payment_required,
                    "stripe_key": settings.STRIPE_PUBLISHABLE_KEY,
                    "seats": coupon.seats,
                    "renewal_freequency": coupon.renewal_freequency,
                    "subscription_template": coupon.subscription_template.name
                    if coupon.subscription_template
                    else None,
                    "amount": coupon.calculate_price(),
                }
            )
        return Response({"valid": True if coupon else False})
