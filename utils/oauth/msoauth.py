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
SCOPE_2 = settings.AZURE_SCOPE_2
REDIRECT_URI = settings.AZURE_OAUTH_REDIRECT_URI
SECRET_ID = settings.AZURE_CLIENT_SECRET

if CLIENT_ID:
    app = ClientApplication(client_id=CLIENT_ID, client_credential=SECRET_ID)


def get_authorization_request_url():
    url = app.get_authorization_request_url(scopes=SCOPE, redirect_uri=REDIRECT_URI)
    return url


def authorize_tokens(code, scope_type=''):
    if scope_type == 'calender_connect':
        scope = settings.AZURE_SCOPE_2
    else:
        scope = settings.AZURE_SCOPE
    token = app.acquire_token_by_authorization_code(code, scope, REDIRECT_URI)
    return token


def refresh_token(token, scope=SCOPE):
    token = app.acquire_token_by_refresh_token(token, scope)
    return token
