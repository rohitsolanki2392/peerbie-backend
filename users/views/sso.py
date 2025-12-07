import json

from datetime import datetime, timedelta
from django.conf import settings
from django.shortcuts import get_object_or_404

from api.views import BaseView
from api.exceptions import ErrorPermissions, ErrorBadRequest
from rest_framework import status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from users.models import IdentityProvider
from networks.models import Member, Network, Domain
from networks.tasks import provision_user
from utils.oauth.googleoauth import authorize_tokens, get_user_info_from_access_token
from utils.oauth.msoauth import authorize_tokens as ms_authorize_tokens



class SPoAuthView(BaseView):
    """
    Get access token from Service Provider using the code given by SP as part of
    the authorization process and save to token info in DB for further usage.
    This operation is restricted to network admin
    """

    def post(self, request):
        # print ("----------------------------------->", request.data)
        network = request.data["network"]
        network = Network.objects.get(uid=network)
        provider = request.data.get("provider", "google")
        scope = request.data.get("scope", "")
        member = Member.objects.get(network=network, user=request.user)

        if not member.member_type == "admin":
            raise ErrorPermissions("Only network admin can do this operation")

        authorization_code = request.data["code"]
        try:
            if provider == "google":
                provider = IdentityProvider.Providers.GOOGLE.value
                authorize_data = authorize_tokens(
                    settings.GOOGLE_OAUTH_CLIENT_ID,
                    settings.GOOGLE_OAUTH_CLIENT_SECRET,
                    authorization_code,
                )
            elif provider == "azure":
                provider = IdentityProvider.Providers.AZURE_AD.value
                authorize_data = ms_authorize_tokens(authorization_code, scope)
            else:
                raise ErrorBadRequest("Undefined provider")
            # print(authorize_data)

            # user_email = get_token_info(authorize_data['id_token'])['email']

            ip, _ = IdentityProvider.objects.get_or_create(
                user=self.user, network=network
            )
            ip.provider = provider

            if not isinstance(authorize_data, dict):
                token_info = json.loads(authorize_data.decode())
            else:
                token_info = authorize_data
            token_info["expiry"] = (
                datetime.now() + timedelta(seconds=token_info["expires_in"])
            ).strftime("%Y-%m-%dT%H:%M:%S")
            token_info["token"] = token_info["access_token"]
            ip.config = {"connect": True}

            if provider == "google" and "id_token" in token_info:
                email = get_user_info_from_access_token(token_info["id_token"])
                token_info["email"] = email
            ip.token_info = token_info

            ip.save()

            res = {"success": True, "Message": "Successfully connected", "sp": ip.id}
        except Exception as e:
            print("Failed : ", e)
            res = {"success": False, "Error": "Error in connecting account, try again"}
            return Response(res, status=status.HTTP_400_BAD_REQUEST)

        return Response(res, status=status.HTTP_200_OK)


class ImportUserView(BaseView):
    """Fetching users from Provider and save it into our DB"""

    def post(self, request, network_uid):
        network = get_object_or_404(Network.objects.only("admin"), pk=network_uid)

        ip = network.identityprovider_set.first()

        member = Member.objects.get(network=network, user=request.user)

        is_admin = member.member_type == "admin"

        if not is_admin:
            raise ErrorPermissions()

        if not ip:
            raise ErrorBadRequest(
                "No Identity Provider configured. Please connect to your identity provider first"
            )

        provision_user.delay(
            network_uid, provider=ip.provider, invite=ip.config["invite"], sync=True
        )
        return Response(
            {"success": True, "message": "Import process initiated"},
            status=status.HTTP_200_OK,
        )


class GetSSOUrlView(BaseView):
    permission_classes = (AllowAny,)

    def post(self, request):
        email = request.POST.get("email")

        domain = email.split("@")[1]
        domain = Domain.objects.filter(name=domain).values("id", "network_id").first()
        if domain:
            return Response(
                {"network": domain["network_id"], "message": "Success"},
                status=status.HTTP_200_OK,
            )
        else:
            return Response(
                {"network": None, "message": "Domain not found"},
                status=status.HTTP_404_NOT_FOUND,
            )
