from django.contrib.contenttypes.models import ContentType
from django.conf import settings
from requests import Response
from rest_framework import status

from api.exceptions import ErrorBadRequest, ErrorNotFound
from api.views import BaseView

# from api.views import View
# from api.shortcuts import ErrorNotFound, Gone, ErrorBadRequest, Success
# from utils import delete, exists
from utils.cache import delete, exists

INTERNAL_IPS = getattr(settings, "INTERNAL_IPS", [])


class CacheInvalidationView(BaseView):
    allowed_methods = ["delete", "head"]

    #
    # Exceptions thrown by this view
    #
    class InvalidRemoteAddress(Exception):
        pass

    class InvalidContentType(Exception):
        message = "Unknown model"

    class ContentNotFound(Exception):
        pass

    #
    # Utility methods
    #

    def check_remote_address(self):
        """
        Make sure the request is coming from an internal IP
        """
        remote = self.request.META["REMOTE_ADDR"]
        if not remote in INTERNAL_IPS:
            raise ErrorBadRequest(
                "Only internal IPs can perform this operation [using %s instead]"
                % remote
            )

    def get_content(self, app, model, pk):
        """
        Fetch the content class
        """
        try:
            content_type = ContentType.objects.get_by_natural_key(app, model)
        except ContentType.DoesNotExist:
            raise self.InvalidContentType()

        # Fetch the content
        try:
            content = content_type.get_object_for_this_type(pk=pk)
            return content
        except:
            raise self.ContentNotFound()

    def delete(self, request, app, model, pk):
        """
        Removes an object from the cache if it the object exists.
        """
        try:
            # Check the origin
            self.check_remote_address()

            # Fetch the content and remove from the cache
            content = self.get_content(app, model, pk)

            # Remove from cache
            delete(content)
            return Response(status=status.HTTP_204_NO_CONTENT)
        except Exception as e:
            raise ErrorBadRequest(e.message)

    def head(self, request, app, model, pk):
        """
        Return 404 if the cache key isn't found, 200 otherwise.
        """
        try:
            # Check the origin
            self.check_remote_address()

            # Fetch the content and remove from the cache
            content = self.get_content(app, model, pk)

            if exists(content):
                return Response(status=status.HTTP_200_OK)
            else:
                raise ErrorNotFound()
        except Exception as e:
            raise ErrorBadRequest(e.message)
