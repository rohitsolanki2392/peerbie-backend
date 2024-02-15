from django.conf import settings
from django.http import QueryDict

from django.utils.cache import patch_vary_headers
from django.utils import translation
import json

from django.utils.deprecation import MiddlewareMixin


class RequestBasedLocaleMiddleware(MiddlewareMixin):
    """
    This Middleware set the language specified in the request.
    """

    def get_translation(self, request):
        if request.path not in ["/alpha/zoom-event", "/alpha/zoom-event/"]:
            try:
                data = QueryDict(request.body)
                language = data.get("l", "en")
            except:
                language = "en"
            if "l" in request.GET:
                language = request.GET["l"]
            if request.method == "GET" and "l" in request.GET:
                language = request.GET["l"]
            elif request.method == "POST" and "l" in request.POST:
                language = request.POST["l"]
            translation.activate(language)
        else:
            json_data = json.loads(request.body.decode("utf-8"))

    def __call__(self, request):
        self.get_translation(request)
        response = self.get_response(request)
        return response
