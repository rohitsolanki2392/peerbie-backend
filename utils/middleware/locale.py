from django.conf import settings

from django.utils.cache import patch_vary_headers
from django.utils import translation
import json

class RequestBasedLocaleMiddleware(object):
    """
    This Middleware set the language specified in the request.
    """

    def process_request(self, request):
        
        if request.path not in ['/alpha/zoom-event', '/alpha/zoom-event/']:
            if request.method == 'GET' and 'l' in request.GET:
                language = request.GET['l']
                translation.activate(language)
            elif request.method == 'POST' and 'l' in request.POST:
                language = request.POST['l']
                translation.activate(language)
        else:
            json_data = json.loads(request.body.decode('utf-8'))