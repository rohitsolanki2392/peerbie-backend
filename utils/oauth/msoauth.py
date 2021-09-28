#!/usr/bin/python

import base64
import json
import urllib.parse
import urllib.request

from django.conf import settings
from msal import ClientApplication


REDIRECT_URI = settings.AZURE_OAUTH_REDIRECT_URI
CLIENT_ID = settings.AZURE_CLIENT_ID
SCOPE = settings.AZURE_SCOPE
REDIRECT_URI = settings.AZURE_OAUTH_REDIRECT_URI
SECRET_ID = settings.AZURE_CLIENT_SECRET


app = ClientApplication(client_id=CLIENT_ID, client_credential=SECRET_ID)


def get_authorization_request_url():
    url = app.get_authorization_request_url(scopes=SCOPE, redirect_uri=REDIRECT_URI)
    print(url)
    return url


def authorize_tokens(code):
    token = app.acquire_token_by_authorization_code(code, SCOPE, REDIRECT_URI)
    print(token)
    return token


def refresh_token(token):
    token = app.acquire_token_by_refresh_token(token, SCOPE)
    print(token)
    return token

