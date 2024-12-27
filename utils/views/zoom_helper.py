import base64
import requests
import json
import hashlib
import hmac

# import ast
from datetime import datetime, timedelta
from django.conf import settings
from rest_framework.response import Response
from rest_framework import status

from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions
from users.models import Profile
from rest_framework.permissions import AllowAny
from posts.models import Post
from utils.helpers import validate_assign_reward


class ZoomOauthView(BaseView):
    allowed_methods = ["post"]

    def post(self, request):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        msg = "Failed"
        data = self.data.copy()
        if data["action"] == "unlink":
            profile = Profile.objects.get(user=self.user)
            profile.zoom_token = None
            profile.save()
            return Response({"message": "Success"}, status=status.HTTP_200_OK)
        else:
            auth_code = data["code"]
            cred = "{}:{}".format(
                settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET_KEY
            ).encode("utf-8")
            code = base64.b64encode(cred).decode()
            zoom_url = (
                "https://zoom.us/oauth/token?grant_type=authorization_code&code="
                + auth_code
                + "&redirect_uri="
                + settings.ZOOM_CALLBACK_URL
            )

            headers = {"Authorization": "Basic {}".format(code)}
            res = requests.post(zoom_url, {}, headers=headers)
            expires = datetime.now() + timedelta(seconds=3599)

            if res.status_code == 200:
                zoom_user_url = "https://api.zoom.us/v2/users/me"

                profile = Profile.objects.get(user=self.user)
                data = res.json()
                data["expires"] = str(expires)
                data["auth_code"] = auth_code
                profile.zoom_token = data
                profile.save()

                headers = {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer {}".format(data["access_token"]),
                }

                user_res = requests.get(
                    zoom_user_url, headers=headers, params={"login_type": 99}
                )
                user_info = user_res.json()

                profile.zoom_acc_id = user_info["account_id"]
                profile.zoom_user_id = user_info["id"]
                profile.save()
                return Response({"message": "Success"}, status=status.HTTP_200_OK)
            else:
                msg = res.text
        raise ErrorBadRequest(msg)


class ZoomTokenRefreshView(BaseView):
    allowed_methods = ["post"]

    def post(self, request):
        if not self.user.is_authenticated:
            raise ErrorPermissions()

        refresh_token(self.user)
        return Response({"message": "Success"}, status=status.HTTP_200_OK)


class ZoomEventView(BaseView):
    allowed_methods = ["post"]
    permission_classes = (AllowAny,)

    def post(self, request):
        data = json.loads(request.body.decode("utf-8"))
        # data = request.POST.copy()
        print("ZOOM BODY: %s" % data)
        print(request.META)

        if data.get("event") == "endpoint.url_validation":
            plain_token = data["payload"]["plainToken"]
            encrypted_token = hmac.new(
                settings.ZOOM_VARIFICATION.encode(),
                plain_token.encode(),
                hashlib.sha256,
            ).hexdigest()
            return Response(
                {"plainToken": plain_token, "encryptedToken": encrypted_token},
                status=status.HTTP_200_OK,
            )

        x_zm_request_timestamp = request.META.get("x-zm-request-timestamp")
        x_zm_signature = request.META.get("x-zm-signature")
        msg = f"v0:{x_zm_request_timestamp}:{data}"

        hash_msg = hmac.new(
            settings.ZOOM_VARIFICATION.encode(), msg.encode(), hashlib.sha256
        ).hexdigest()

        signature = f"v0={hash_msg}"

        print(signature, x_zm_signature)

        if not x_zm_signature == signature:
            raise ErrorBadRequest("Access denied")

        if data.get("event") == "app_deauthorized":
            profiles = Profile.objects.filter(zoom_user_id=data["payload"]["user_id"])
            for profile in profiles:
                profile.zoom_token = None
                profile.zoom_acc_id = None
                profile.zoom_user_id = None
                profile.save()
            zoom_url = "https://api.zoom.us/oauth/datetimeta/compliance"
            cred = "{}:{}".format(
                settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET_KEY
            ).encode("utf-8")
            code = base64.b64encode(cred).decode()

            d = {
                "client_id": data["payload"]["client_id"],
                "user_id": data["payload"]["user_id"],
                "account_id": data["payload"]["account_id"],
                "deauthorization_event_received": data["payload"],
                "compliance_completed": True,
            }

            headers = {
                "Authorization": "Basic {}".format(code),
                "Content-Type": "application/json",
                "cache-control": "no-cache",
            }
            requests.post(zoom_url, d, headers=headers)
        elif data.get("event") == "meeting.started":
            if Post.objects.filter(meeting_id=data["payload"]["object"]["id"]).exists():
                post = Post.objects.filter(
                    meeting_id=data["payload"]["object"]["id"]
                ).first()
                network = post.network
                if "user_id" not in data.get("payload", {}):
                    raise ErrorBadRequest("User id not in payload")
                profile = Profile.objects.filter(
                    zoom_user_id=data["payload"]["user_id"]
                ).first()
                user = profile.user if profile else None
                if network and user:
                    validate_assign_reward.delay(
                        instance_id=None,
                        instance_type=None,
                        slug="zoom-event",
                        user_id=user.id,
                        network_id=str(network.uid),
                    )
                post.meeting_status = 2
                post.save()
        elif data.get("event") == "meeting.ended":
            if Post.objects.filter(meeting_id=data["payload"]["object"]["id"]).exists():
                post = Post.objects.filter(
                    meeting_id=data["payload"]["object"]["id"]
                ).first()
                post.meeting_status = 3
                post.save()
        return Response({"message": "Success"}, status=status.HTTP_200_OK)


def check_expiry(fn):
    """Checks that the user has provided credentials for one of the supported
    authentication backends before this view is called, otherwise abort.
    """

    def wrapper(user, data, *args):
        token = user.profile.zoom_token
        if token:
            d = datetime.strptime(token["expires"].split(".")[0], "%Y-%m-%d %H:%M:%S")
            if datetime.now() > d:
                refresh_token(user)
        return fn(user, data, *args)

    return wrapper


@check_expiry
def create_meeting(user, data, *args):
    token = user.profile.zoom_token
    zoom_url = "https://api.zoom.us/v2/users/me/meetings"
    req = {
        "topic": data["title"],
        "start_time": data["starts"].strftime("%Y-%m-%dT%H:%M:00Z"),
        "duration": data["duration"],
        "password": data["password"],
        "agenda": data["description"],
        "settings": {
            "join_before_host": True,
            "mute_upon_entry": True,
            "enforce_login": True,
        },
    }

    print("ZOOM DATE: ", data["starts"].strftime("%Y-%m-%dT%H:%M:00Z"))

    if "recurrence" in data:
        req["recurrence"] = data["recurrence"]

    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(token["access_token"]),
    }

    res = requests.post(zoom_url, data=json.dumps(req), headers=headers)

    try:
        if res.status_code == 201:
            return res.json()
        else:
            raise ErrorBadRequest(res.text)
    except Exception as e:
        print(e)
        raise ErrorBadRequest("Failed")


@check_expiry
def get_meeting(user, data, *args):
    meeting_id = args[0]
    token = user.profile.zoom_token
    zoom_url = "https://api.zoom.us/v2/meetings/{}".format(meeting_id)

    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(token["access_token"]),
    }

    res = requests.get(zoom_url, headers=headers)

    try:
        if res.status_code == 200:
            return res.json()
        else:
            raise ErrorBadRequest(res.text)
    except Exception as e:
        print(e)
        raise ErrorBadRequest("Zoom request Failed")


@check_expiry
def update_meeting(user, data, *args):
    meeting_id = args[0]
    token = user.profile.zoom_token
    zoom_url = "https://api.zoom.us/v2/meetings/{}".format(meeting_id)
    req = {
        "topic": data["title"],
        "start_time": data["starts"].strftime("%Y-%m-%dT%H:%M:00Z"),
        "password": data["password"],
        "agenda": data["description"],
        "settings": {
            "join_before_host": True,
            "mute_upon_entry": True,
            "enforce_login": True,
        },
    }

    if "duration" in data:
        req["duration"] = data["duration"]

    if "recurrence" in data:
        req["recurrence"] = data["recurrence"]

    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(token["access_token"]),
    }

    res = requests.patch(zoom_url, data=json.dumps(req), headers=headers)

    try:
        if res.status_code == 204:
            return True
        else:
            print(res.text)
            raise ErrorBadRequest(res.text)
    except Exception as e:
        print(e)
        raise ErrorBadRequest("Zoom request Failed")


@check_expiry
def delete_meeting(user, meeting_id, *args):
    token = user.profile.zoom_token

    zoom_url = "https://api.zoom.us/v2/meetings/{}".format(meeting_id)
    req = {"meeting_id": meeting_id}

    headers = {
        "Content-Type": "application/json",
        "Authorization": "Bearer {}".format(token["access_token"]),
    }

    res = requests.delete(zoom_url, params=json.dumps(req), headers=headers)

    try:
        if res.status_code == 204:
            return True
        else:
            print(res.text)
            raise ErrorBadRequest(res.text)
    except Exception as e:
        print(e)
        raise ErrorBadRequest("Zoom request Failed")


def refresh_token(user):
    token = user.profile.zoom_token
    zoom_url = (
        "https://zoom.us/oauth/token?grant_type=refresh_token&refresh_token={}".format(
            token["refresh_token"]
        )
    )

    cred = "{}:{}".format(
        settings.ZOOM_CLIENT_ID, settings.ZOOM_CLIENT_SECRET_KEY
    ).encode("utf-8")
    code = base64.b64encode(cred).decode()

    headers = {"Authorization": "Basic {}".format(code)}
    res = requests.post(zoom_url, {}, headers=headers)
    expires = datetime.now() + timedelta(seconds=3599)

    try:
        if res.status_code == 200:
            profile = Profile.objects.get(user=user)
            data = res.json()
            data["expires"] = str(expires)
            data["auth_code"] = token["auth_code"]
            profile.zoom_token = data
            profile.save()
            return data["access_token"]
        else:
            raise ErrorBadRequest(res.text)
    except Exception as e:
        print(e)
        raise ErrorBadRequest("Zoom request Failed")