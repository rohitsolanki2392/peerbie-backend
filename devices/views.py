from api.views import BaseView
import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.utils.translation import ugettext as _

from rest_framework.response import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorPermissions
from devices.tasks import send_ondemand_notification
from devices.models import OnDemandNotification, Device
from networks.models import Network, Member
from django.contrib.auth.models import User
from django.contrib.gis.geos import Point


class DeviceBadgeCountView(BaseView):
    """
    Updates the bage_count of device.
    Note, requesting user should be the device user

    url: alpha/devices/badge_count/

    {'token': "Token of device", 'udid': "Udid of device"}

    """

    fields = [
        {
            "name": "token",
            "required": True,
            "description": "Token",
            "schema": coreschema.String(),
        },
        {
            "name": "udid",
            "required": False,
            "description": "Udid",
            "schema": coreschema.String(),
        },
        {
            "name": "near",
            "required": False,
            "description": "Near",
            "schema": coreschema.String(),
        },
        {
            "name": "gcmid",
            "required": False,
            "description": "GCMID",
            "schema": coreschema.String(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    def post(self, request):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        data = request.POST.copy()
        location = self._extract_near(data)
        token = data.get("token") or data.get("gcmid")
        udid = data.get("udid")
        device = Device.objects.filter(token=token, udid=udid).first()
        if not device:
            raise ErrorBadRequest
        if device.user != self.user:
            raise ErrorPermissions()
        device.badge_count = 0
        device.save()

        message = "Badge Count updated"
        if location and self.user:
            # Save the location of user
            self.user.profile.point = location
            self.user.profile.save()
            message = "Badge Count and location updated"

        return Response({"success": message}, status=status.HTTP_201_CREATED)

    def _extract_near(self, data):
        """Parse a latitude,longitude string"""

        string = data.get("near", "")
        try:
            lst = string.strip().split(",")
            lat, lon = (float(lst[0]), float(lst[1]))
            return Point(lon, lat)
        except:
            pass
        return None


class ExternalOnDemandNotification(BaseView):
    fields = [
        {
            "name": "url",
            "required": True,
            "description": "Notification Url",
            "schema": coreschema.String(),
        },
        {
            "name": "content",
            "required": False,
            "description": "Notification Content",
            "schema": coreschema.String(),
        },
        {
            "name": "user",
            "required": False,
            "description": "Username",
            "schema": coreschema.String(),
        },
        {
            "name": "network",
            "required": False,
            "description": "Network Uid",
            "schema": coreschema.String(),
        },
    ]

    field_definitions = []
    for field in fields:
        field_definitions.append(
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
        )

    schema = ManualSchema(fields=field_definitions)

    def post(self, request):
        error = {}
        success = False
        if not self.user.is_authenticated:
            error["InvalidCredentials"] = _("Username or password is Invalid")
        data = request.POST.copy()
        url = data.get("url")
        content = data.get("content")
        network_uid = data.get("network")
        username = data.get("user")
        network = None
        if not network_uid:
            error["network"] = _("Circle uid passed is not present in request")
        else:
            network = Network.objects.filter(uid=network_uid).first()
        if not network:
            error["network"] = _("Circle uid passed is Invalid")
        else:
            if network.admin != self.user:
                error["InvalidCredentials"] = _(
                    "You are not permitted to do this action"
                )
                return {"success": success, "error": error}
            if (
                username
                and not Member.objects.filter(
                    user__username=username, network=network
                ).exists()
            ):
                error["InvalidUser"] = _(
                    "There is no user with  given username on the network"
                )
                return {"success": success, "error": error}
            ondemand_notification = OnDemandNotification(
                body=content, url=url, title=network.formatted_name
            )
            ondemand_notification.save()
            if (
                username
                and Member.objects.filter(
                    user__username=username, network=network
                ).exists()
            ):
                user = User.objects.get(username=username)
                send_ondemand_notification(
                    str(user.id),
                    str(ondemand_notification.uid),
                    str(network.uid),
                    self.user,
                )
            else:
                for member in Member.objects.filter(network=network):
                    send_ondemand_notification(
                        str(member.user_id),
                        str(ondemand_notification.uid),
                        str(network.uid),
                        self.user,
                    )

            success = True
        return {"success": success, "error": error}
