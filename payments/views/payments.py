from rest_framework.permissions import AllowAny
from api.views import BaseView
from payments.models import CouponCode
from rest_framework.response import Response


class CouponVerifyView(BaseView):
    permission_classes = (AllowAny,)

    def get(self, request, coupon_code):
        success = True if CouponCode.objects.filter(
            code=coupon_code, active=True).exists() else False
        return Response({'status': success})
