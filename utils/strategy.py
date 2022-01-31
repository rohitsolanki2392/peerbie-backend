from django.conf import settings
from django.shortcuts import resolve_url
from django.utils.encoding import force_str
from django.utils.functional import Promise
from rest_framework_simplejwt.tokens import RefreshToken
from social_django.strategy import DjangoStrategy
from networks.models import NetworkSSOConfig


class JWTDjangoStrategy(DjangoStrategy):

    def get_setting(self, name):
        if not name == 'SOCIAL_AUTH_SAML_ENABLED_IDPS':
            value = getattr(settings, name)
            # Force text on URL named settings that are instance of Promise
            if name.endswith('_URL'):
                if isinstance(value, Promise):
                    value = force_str(value)
                value = resolve_url(value)
        else:
            network = self.request.GET.get('idp') or self.request.POST.get('RelayState')
            value = NetworkSSOConfig.get_value_for_network(network)
        return value

    def redirect(self, url):
        print(self.request.user, "------------->")
        if self.request.user.is_authenticated:
            refresh = RefreshToken.for_user(self.request.user)
            acccess_token = str(refresh.access_token)
            if url == getattr(settings, "SOCIAL_AUTH_LOGIN_REDIRECT_URL"):
                url = f'{url}?ssocode={acccess_token}'
        return super().redirect(url)
