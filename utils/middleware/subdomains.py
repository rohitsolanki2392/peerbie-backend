import re

REGEX = re.compile(r"^(?P<subdomain>[\w-]+)\..*$")


class SubdomainMiddleware(object):
    def process_request(self, request):
        """
        Parses the subdomain from the HTTP_HOST header and places it
        in a variable in the request itself.
        """
        request.subdomain = None
        host = request.META.get("HTTP_HOST", "")
        match = REGEX.match(host)
        if match:
            request.subdomain = match.group("subdomain")
