import logging

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.translation import ugettext as _

from api.exceptions import ErrorPermissions, ErrorBadRequest
from api.views import BaseView
from generic.serializers import CommentSerializer
from issues.serializers import ToDoSerializer, IssueSerializer, CustomerSerializer
# from utils.helpers import get_privacy_filtered_results

from manageable_apps.models import Management
from manageable_apps.serializers import ManagementSerializer
from networks.models import Network, Member
loger = logging.getLogger('commands')


class HashTagListView(BaseView):
    """
    Lists all the folders.

    url: alpha/managements/

    """

    serializer_class = ManagementSerializer

    def get(self, request, network_uid):

        network = get_object_or_404(Network, pk=network_uid)
        queryset = Management.objects.filter(network=network, visible_users__id=self.user.id)
        return self.paginate(queryset)
