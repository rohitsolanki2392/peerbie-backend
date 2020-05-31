import logging

from django.shortcuts import get_object_or_404

from api.exceptions import ErrorPermissions
from api.views import BaseView

from ..models import HashTag
from ..serializers import HashTagSerializer
from networks.models import Network

loger = logging.getLogger('commands')


class HashTagListView(BaseView):
    """
    Lists all the folders.

    url: alpha/hashtags/

    """

    serializer_class = HashTagSerializer

    def get(self, request):

        queryset = HashTag.objects.all()
        circle = request.GET.get('circle', None)
        query = request.GET.get('query', None)
        if circle:
            circle = get_object_or_404(Network, pk=circle)
            queryset = queryset.filter(circle=circle)
        if query:
            queryset = queryset.filter(name__icontains=query)
        return self.paginate(queryset)


class HashTagDetailView(HashTagListView):
    """
    Provides the detail of hashtag.

    url: alpha/hashtags/<hashtag_id>/

    """

    serializer_class = HashTagSerializer

    def get(self, request, hashtag_id):
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        circle = request.GET.get('circle', None)
        queryset = hashtag.get_posts
        if circle:
            queryset = queryset.filter(circle=circle)

        return self.paginate(queryset)


class HashTagContentsView(HashTagListView):
    """
    Lists all the contents associated with the folder.
    url: alpha/hashtags/<hashtag_id>/<contents>/
    """

    def get(self, request, hashtag_id, contents):
        if not self.user.is_authenticated():
            raise ErrorPermissions()
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        return self.paginate(hashtag.get_contents(contents))
