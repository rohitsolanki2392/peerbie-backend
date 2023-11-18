import json
from django.views.decorators.debug import sensitive_post_parameters
from django.utils.decorators import method_decorator
from django.http import HttpResponse
from django.conf import settings
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache

from social_core.actions import do_complete
from social_django.utils import psa
from social_core.utils import setting_name
from social_django.views import _do_login

from oauth2_provider.views.base import AuthorizationView, TokenView
from oauth2_provider.signals import app_authorized
from oauth2_provider.models import get_access_token_model

from networks.models import Member

NAMESPACE = getattr(settings, setting_name('URL_NAMESPACE'), None) or 'social'

class CustomAuthorizationView(AuthorizationView):
    template_name = "oauth2_provider/authorize.html"

    def get(self, request, *args, **kwargs):
        if request.user and request.user.is_authenticated:
            member_id = request.GET.get("member_id")
            if member_id:
                kwargs['member'] = Member.objects.filter(uid=member_id).values('uid', 'network__name').first()
        return super().get(request, *args, **kwargs)


class CustomTokenView(TokenView):

    @method_decorator(sensitive_post_parameters("password"))
    def post(self, request, *args, **kwargs):
        url, headers, body, status = self.create_token_response(request)
        if status == 200:
            access_token = json.loads(body).get("access_token")
            if access_token is not None:
                token = get_access_token_model().objects.get(token=access_token)
                app_authorized.send(sender=self, request=request, token=token)
                body = json.loads(body)
                body["username"] = token.user.username
                body = json.dumps(body)
            member_id = request.POST.get("member_id")

            if member_id:
                member = Member.objects.filter(uid=member_id).first()
                body = json.loads(body)
                body["member_id"] = member_id
                if member:
                    body["network_id"] = str(member.network_id)
                body = json.dumps(body)
        response = HttpResponse(content=body, status=status)

        for k, v in headers.items():
            response[k] = v
        return response



@never_cache
@csrf_exempt
@psa(f'{NAMESPACE}:complete')
def complete(request, backend, *args, **kwargs):
    """Authentication complete view"""
    return do_complete(request.backend, _do_login, user=None,
                       redirect_name=REDIRECT_FIELD_NAME, request=request,
                       *args, **kwargs)
