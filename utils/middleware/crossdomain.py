from django import http
from django.conf import settings

XDOMAIN_ORIGINS = getattr(settings, "XDOMAIN_ORIGINS", "*")
XDOMAIN_METHODS = getattr(
    settings, "XDOMAIN_METHODS", ["POST", "GET", "OPTIONS", "PUT", "DELETE"]
)
XDOMAIN_ALLOW_CREDENTIALS = getattr(settings, "XDOMAIN_ALLOW_CREDENTIALS", True)
XDOMAIN_ALLOW_HEADERS = getattr(settings, "XDOMAIN_ALLOW_HEADERS", "*")


class CrossDomainXHR(object):
    """This middleware allows cross-domain XHR using the html5 postMessage API.

    Access-Control-Allow-Origin: http://foo.example
    Access-Control-Allow-Methods: POST, GET, OPTIONS, PUT, DELETE
    """

    def add_headers(self, response):
        """Adds the necessary headers to the response object"""
        response["Access-Control-Allow-Origin"] = XDOMAIN_ORIGINS
        response["Access-Control-Allow-Methods"] = ",".join(XDOMAIN_METHODS)
        response["Access-Control-Allow-Credentials"] = str(
            XDOMAIN_ALLOW_CREDENTIALS
        ).lower()
        response["Access-Control-Allow-Headers"] = ",".join(XDOMAIN_ALLOW_HEADERS)

        return response

    def process_request(self, request):
        if "HTTP_ACCESS_CONTROL_REQUEST_METHOD" in request.META:
            response = http.HttpResponse()
            return self.add_headers(response)

        return None

    def process_response(self, request, response):
        if response.has_header("Access-Control-Allow-Origin"):
            return response

        return self.add_headers(response)
