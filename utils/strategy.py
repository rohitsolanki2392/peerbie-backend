from datetime import datetime
from social_django.strategy import DjangoStrategy
from rest_framework_simplejwt.tokens import RefreshToken


class JWTDjangoStrategy(DjangoStrategy):

    def redirect(self, url):
        if self.request.user.is_authenticated:
            refresh = RefreshToken.for_user(self.request.user)
            acccess_token = str(refresh.access_token)
            url = f'{url}?ssocode={acccess_token}'
        return super().redirect(url)
