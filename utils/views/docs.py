import os
import os.path
from django.http import HttpResponse
from django.views.generic import View


class TermsConditionView(View):
    def get(self, request, *args, **kwargs):

        site_root = os.path.dirname(os.path.realpath(__file__))
        site_root = site_root.replace("utils/views", "templates")
        text_file = os.path.join(site_root + "/docs/", "Terms_and_Conditions.txt")
        f = open(text_file, "r")
        content = f.read()
        return HttpResponse(content, content_type="text/plain")


class PrivacyPolicyView(View):
    def get(self, request, *args, **kwargs):
        site_root = os.path.dirname(os.path.realpath(__file__))
        site_root = site_root.replace("utils/views", "templates")
        text_file = os.path.join(site_root + "/docs/", "Privacy_Policy.txt")
        f = open(text_file, "r")
        content = f.read()
        return HttpResponse(content, content_type="text/plain")
