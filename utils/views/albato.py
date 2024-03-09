import requests

from django.conf import settings
from django.db.models import Q
from django.contrib.auth.models import User
from django.shortcuts import get_object_or_404
from django.views.generic import View as GenericView
from django.shortcuts import render

from rest_framework.response import Response
from rest_framework import status


from api.views import BaseView
from rest_framework.permissions import AllowAny

from networks.models import Network

API_BASE_URL = "https://api.albato.com/wl/peerbie/"
MASTER_TOKEN = settings.ALBATO_TOKEN


def add_user_to_albato(network_id):
    """
    The user creation method serves to register a user in Albato,
    on behalf of whom the integrations will be enabled and set up.
    """
    API_URL = f"{API_BASE_URL}add-user"

    payload = {"id": str(network_id)}

    headers = {"Authorization": f"Basic {MASTER_TOKEN}"}
    print(payload, headers)

    try:
        response = requests.post(API_URL, json=payload, headers=headers).json()
    except:
        response = None
    print(response, ">>>>>>>>>>>>>>>>>>>>>>>>>>>")
    return response


def refresh_albato_user_token(network_id):
    """
    The user creation method serves to register a user in Albato,
    on behalf of whom the integrations will be enabled and set up.
    """
    API_URL = f"{API_BASE_URL}get-user-session-token"

    payload = {"id": str(network_id)}

    headers = {"Authorization": f"Basic {MASTER_TOKEN}"}
    try:
        response = requests.post(API_URL, json=payload, headers=headers).json()
    except:
        response = None
    print(response, ">>>>>>>>>>>>>>>>>>>>>>>>>>>")
    return response


class AddAlbatoUserView(BaseView):
    """
    Add user to albato
    url: networks/<network_uid>/add-albato-user/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["post"]

    def post(self, request, network_uid):
        response = add_user_to_albato(network_uid)
        network = get_object_or_404(Network, pk=network_uid)
        session_token = None
        if response:
            network.integration_data = response.get("data", None)
            network.save()
            if network.integration_data:
                session_token = response["data"]["sessionToken"]
        return Response({"sessionToken": session_token}, status=status.HTTP_200_OK)


class RefreshAlbatoUserTokenView(BaseView):
    """
    Add user to albato
    url: networks/<network_uid>/refresh-albato-user-tken/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["post"]

    def post(self, request, network_uid):
        response = refresh_albato_user_token(network_uid)
        network = get_object_or_404(Network, pk=network_uid)
        session_token = None
        if response:
            data = response.get("data", None)
            if data:
                existing_data = network.integration_data
                existing_data.update(data)
                network.integration_data = existing_data
                network.save()
                session_token = data["sessionToken"]
        return Response({"sessionToken": session_token}, status=status.HTTP_200_OK)


class GetAlbatoTokenView(BaseView):
    """
    Add user to albato
    url: networks/<network_uid>/get-albato-token/

    """

    permission_classes = (AllowAny,)

    allowed_methods = ["post"]

    def post(self, request, network_uid):
        network = get_object_or_404(Network, pk=network_uid)
        token = None
        if network.integration_enabled:
            if network.is_integration_expired:
                response = refresh_albato_user_token(network_uid)
                if response:
                    data = response.get("data", None)
                    if data:
                        existing_data = network.integration_data
                        existing_data.update(data)
                        network.integration_data = existing_data
                        network.save()
                        token = network.integration_token
            else:
                token = network.integration_token
        else:
            response = add_user_to_albato(network_uid)
            if response:
                network.integration_data = response.get("data", None)
                network.save()
                token = network.integration_token

        return Response({"sessionToken": token}, status=status.HTTP_200_OK)
