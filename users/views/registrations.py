from random import randint

from django.utils.translation import ugettext as _
from django.contrib.auth.models import User
from rest_framework.response import Response

from api.views import BaseView
from api.exceptions import ErrorBadRequest

from networks.tasks import membership_verification_sms


platform_list = ['WEB', 'IPHONE', 'ANDROID', 'EXTERNAL', 'WEB-AND', 'WEB-IPHONE', 'BULK', 'MOBILE-WEB']


class PreSignUpView(BaseView):
    permission_classes = []

    def post(self, request):
        platform = self.data.get('platform', None)
        if platform and platform not in platform_list:
            raise ErrorBadRequest(_("Specified platform is not found"))
        platform = "web" if platform and "WEB" in platform else "phone"
        country_code = self.data.get('country_code', None)
        phone_number = self.data.get('phone', None)
        email = self.data.get('email', None)
        if platform == 'phone':
            if not (phone_number and country_code):
                raise ErrorBadRequest(_("Invalid Phone number"))
            else:
                phone_number = country_code + phone_number
                if User.objects.filter(username=phone_number.replace('+', '')).exists():
                    raise ErrorBadRequest(_("User with phone number already exists"))
                if not phone_number.startswith('+'):
                    phone_number = '+' + phone_number
            verification_code = str(randint(100000, 999999))
            print (verification_code)
            message = _('Verification code is  %s for your signup request on PeerBie' % verification_code)

            result = membership_verification_sms(message, phone_number)
            return Response({'status': result['status'], 'verificationCode': '%s' % str(verification_code),
                             'validatePeriod': 15, 'message': result['message']})
        else:
            if not email:
                raise ErrorBadRequest(_("Invalid email"))
            return Response({'status': 'success'})
