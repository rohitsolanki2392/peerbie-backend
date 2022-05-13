import ast

from oauth2_provider.views.base import AuthorizationView, TokenView
from networks.models import Member

from oauth2_provider.models import RefreshToken


class CustomAuthorizationView(AuthorizationView):
    template_name = "oauth2_provider/authorize.html"

    def get(self, request, *args, **kwargs):
        if request.user and request.user.is_authenticated:
            kwargs["memberships"] = [
                (m.uid, m.network.name) for m in Member.objects.filter(
                    user=request.user)]
        return super().get(request, *args, **kwargs)


class CustomTokenView(TokenView):

    def post(self, request, *args, **kwargs):
        member_id = request.POST.get("member_id")
        response = super().post(request, *args, **kwargs)
        if member_id and response.status_code == 200:
            dict_str = response.content
            data_str = dict_str.decode("UTF-8")
            data = ast.literal_eval(data_str)
            if 'refresh_token' in data:
                refresh_token = RefreshToken.objects.get(token=data['refresh_token'])
                Member.objects.filter(uid=member_id).update(zapier=refresh_token)
                print("Member updated with zapier info : MemberId", member_id)
        return response
