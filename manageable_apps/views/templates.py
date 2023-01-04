from api.views import BaseView
from manageable_apps.models import AppTemplate
from manageable_apps.serializers import TemplateSerializer


class CustomFlowTemplates(BaseView):
    serializer_class = TemplateSerializer

    def get(self, request):
        queryset = AppTemplate.objects.all()
        print(queryset)
        return self.paginate(queryset)