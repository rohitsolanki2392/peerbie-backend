import coreapi
import coreschema
from rest_framework.schemas import ManualSchema

from django.utils.translation import ugettext as _
from rest_framework import status
from rest_framework.response import Response

from api.views import BaseView
from api.exceptions import ErrorBadRequest, ErrorPermissions
from devices.tasks import send_layer_notification


class SendMessageNotification(BaseView):
    fields = [
        {
            "name": "conversation",
            "required": False,
            "description": "Conversation id",
            "schema": coreschema.String(),
        },
        {
            "name": "type",
            "required": True,
            "description": "type",
            "schema": coreschema.String(),
        },
        {
            "name": "message",
            "required": True,
            "description": "message",
            "schema": coreschema.String(),
        },
    ]

    schema = ManualSchema(
        fields=[
            coreapi.Field(
                field["name"],
                required=field["required"],
                description=field["description"],
                location="path",
                schema=field["schema"],
            )
            for field in fields
        ]
    )

    def post(self, request, username):
        if self.user.profile.uid != username:
            raise ErrorPermissions()

        conversation_id = self.data.get("conversation", None)
        message_type = self.data.get("type", "text")
        message = self.data.get("message", "")

        if conversation_id is None:
            raise ErrorBadRequest(_("`conversation` needs to be send"))
        try:
            send_layer_notification(
                self.user.username, conversation_id, message_type, message
            )
        except Exception as e:
            raise ErrorBadRequest("Error while sending message notifications %s" % e)
        return Response({"success": True}, status=status.HTTP_201_CREATED)