from oauth2_provider.views.base import AuthorizationView, TokenView
from networks.models import Member


class CustomAuthorizationView(AuthorizationView):

    def get(self, request, *args, **kwargs):
        if request.user and request.user.is_authenticated:
            kwargs["memberships"] = [
                (m.uid, m.network.name) for m in Member.objects.filter(
                    user=request.user)]
        return super().__init__(request, *args, **kwargs)


class CustomTokenView(TokenView):

    def post(self, request, *args, **kwargs):
        return super().__init__(request, *args, **kwargs)
