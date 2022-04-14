from rest_framework.permissions import AllowAny
from rest_framework.throttling import AnonRateThrottle

from api.views import BaseView
from payments.models import CouponCode
from rest_framework.response import Response


class CouponVerifyView(BaseView):
    permission_classes = (AllowAny,)
    throttle_classes = [AnonRateThrottle]

    def get_rate(self):
        return '50/day'

    def get(self, request, coupon_code):
        coupon = CouponCode.objects.filter(
            code=coupon_code, active=True, coupon_type=CouponCode.APPSUMO).first()
        return Response({'valid': True if coupon else False})
