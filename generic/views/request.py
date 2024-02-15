import coreapi
import coreschema
from rest_framework.schemas import ManualSchema
from django.contrib.contenttypes.models import ContentType
from django.shortcuts import get_object_or_404
from api.exceptions import ErrorParameterNeeded, ErrorBadRequest
from api.views import BaseView

from rest_framework.response import Response
from rest_framework import status


from ..models import Request, RequestType
from ..serializers import RequestSerializer

import logging

contentrequest_logger = logging.getLogger("commands")


class ContentError(Exception):
    pass


class RequestListView(BaseView):
    fields = [
        {
            "name": "content_type",
            "required": True,
            "description": "Content Type",
            "schema": coreschema.String(),
        },
        {
            "name": "content_uid",
            "required": True,
            "description": "Content Uid",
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

    serializer_class = RequestSerializer

    def guess_content(self):
        """Tries to guess the content type and UID the client is sending by
        following a series of steps. If at the end of the process no object
        is found, an exception is thrown.

        Returns:
            - on success returns a (content_type, content_uid) tuple.
        """
        content_type = self.data.get("content_type", "")

        if not content_type:
            raise ContentError("contentType")

        try:
            content_class = ContentType.objects.get(model=content_type.lower())
            content_class = content_class.model_class()
        except:
            raise ContentError("contentType")

        # Finally, get the UID for the object
        content_pk = self.data.get("content_uid", "")

        if not content_pk:
            raise ContentError("contentUid")

        return (content_class, content_pk)

    def post(self, request):

        # Try to guess the content type and UID
        try:
            content_class, content_pk = self.guess_content()
        except ContentError as e:
            raise ErrorParameterNeeded(e.message)

        content = get_object_or_404(content_class, pk=content_pk)

        request_type = RequestType.objects.get_or_create(slug="network-request")[0]

        # set user, anonynous user will set as None
        if self.user:
            if self.user.is_authenticated:
                user = self.user
            else:
                user = None
        else:
            user = None
        # send to the create method & validate
        try:
            gen = Request.create(content, request_type, user)
        except Exception as e:
            raise ErrorBadRequest(e.message)
        if user:
            gen.create_inappnotifications(user=user)

        return Response(gen.serialized_data, status=status.HTTP_201_CREATED)
