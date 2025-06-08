from django.conf import settings
from django.shortcuts import resolve_url
from django.utils.encoding import force_str
from django.utils.functional import Promise
from rest_framework_simplejwt.tokens import RefreshToken
from social_django.strategy import DjangoStrategy
from networks.models import NetworkSSOConfig


class JWTDjangoStrategy(DjangoStrategy):
    def get_setting(self, name):
        app_name = self.request.headers.get("Appname", self.request.headers.get("appname", "")).lower()

        if name in [
            "SOCIAL_AUTH_APPLE_ID_CLIENT",
            "SOCIAL_AUTH_APPLE_ID_KEY",
            "SOCIAL_AUTH_APPLE_ID_SECRET",
        ]:

            if (app_name and "bcapp" in app_name) or (
                self.request.headers.get("User-Agent")
                and "Buyukcekmece" in self.request.headers.get("User-Agent")
            ):

                return {
                    "SOCIAL_AUTH_APPLE_ID_CLIENT": settings.BC_SOCIAL_AUTH_APPLE_ID_CLIENT,
                    "SOCIAL_AUTH_APPLE_ID_KEY": settings.BC_SOCIAL_AUTH_APPLE_ID_KEY,
                    "SOCIAL_AUTH_APPLE_ID_SECRET": settings.BC_SOCIAL_AUTH_APPLE_ID_SECRET,
                }.get(name)
            elif (app_name and "comnity" in app_name) or (
                self.request.headers.get("User-Agent")
                and "Comnity" in self.request.headers.get("User-Agent")
            ):
                return {
                    "SOCIAL_AUTH_APPLE_ID_CLIENT": settings.CM_SOCIAL_AUTH_APPLE_ID_CLIENT,
                    "SOCIAL_AUTH_APPLE_ID_KEY": settings.CM_SOCIAL_AUTH_APPLE_ID_KEY,
                    "SOCIAL_AUTH_APPLE_ID_SECRET": settings.CM_SOCIAL_AUTH_APPLE_ID_SECRET,
                }.get(name)
            value = getattr(settings, name)
            # Force text on URL named settings that are instance of Promise
            if name.endswith("_URL"):
                if isinstance(value, Promise):
                    value = force_str(value)
                value = resolve_url(value)
        elif name == "SOCIAL_AUTH_SAML_ENABLED_IDPS":
            network = self.request.GET.get("idp") or self.request.POST.get("RelayState")
            value = NetworkSSOConfig.get_value_for_network(network)
        else:
            value = getattr(settings, name)
            # Force text on URL named settings that are instance of Promise
            if name.endswith("_URL"):
                if isinstance(value, Promise):
                    value = force_str(value)
                value = resolve_url(value)

        return value


    def redirect(self, url):
        if self.request.user.is_authenticated:
            refresh = RefreshToken.for_user(self.request.user)
            acccess_token = str(refresh.access_token)
            if url == getattr(settings, "SOCIAL_AUTH_LOGIN_REDIRECT_URL"):
                url = f'{url}?ssocode={acccess_token}'
        return super().redirect(url)