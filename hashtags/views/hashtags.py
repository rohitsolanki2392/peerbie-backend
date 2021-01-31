import logging

from django.shortcuts import get_object_or_404

from api.exceptions import ErrorPermissions
from api.views import BaseView

from ..models import HashTag
from posts.serializers import PostSerializer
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
        network = request.GET.get('network', None)
        query = request.GET.get('query', None)
        if network:
            network = get_object_or_404(Network, pk=network)
            queryset = queryset.filter(network=network)
        if query:
            queryset = queryset.filter(name__icontains=query)
        return self.paginate(queryset)


class HashTagDetailView(HashTagListView):
    """
    Provides the detail of hashtag.

    url: alpha/hashtags/<hashtag_id>/

    """

    serializer_class = PostSerializer

    def get(self, request, hashtag_id):
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        network = request.GET.get('network', None)
        queryset = hashtag.get_posts
        if network:
            queryset = queryset.filter(network=network)
        queryset = queryset.annotate_for_user(self.user)

        return self.paginate(queryset)


class HashTagContentsView(HashTagListView):
    """
    Lists all the contents associated with the folder.
    url: alpha/hashtags/<hashtag_id>/<contents>/
    """

    def get(self, request, hashtag_id, contents):
        if not self.user.is_authenticated:
            raise ErrorPermissions()
        hashtag = get_object_or_404(HashTag, pk=hashtag_id)
        return self.paginate(hashtag.get_contents(contents))
