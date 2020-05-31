from django.shortcuts import get_object_or_404

from .generic import GenericForUserListView, GenericDetailView

from ..models import Share
from ..serializers import ShareSerializer

from posts.models import Post
from api.exceptions import ErrorNotFound
from api.shortcuts import MovedPermanently


class ShareForUserListView(GenericForUserListView):
    __generic_class__ = Share
    serializer_class = ShareSerializer

    # FIXME: remove this crap
    def filter_hook(self, queryset):
        """Override to just return offers"""
        from django.contrib.contenttypes.models import ContentType
        content_type = ContentType.objects.get_for_model(Post)
        return queryset.filter(share__content_type=content_type)


class ShareDetailView(GenericDetailView):
    __generic_class__ = Share
    serializer_class = ShareSerializer

    def get(self, request, username, pk):
        # find the share
        share = get_object_or_404(Share, pk=pk)

        # Store the 'sighting' for later analysis
        share.add_sighting(self.user)

        try:
            # FIXME: remove once Android clients are upgraded to 2.0.1
            import re
            agent = self.request.META.get('HTTP_USER_AGENT', '')
            if re.search('Android', agent):
                url = share.content.get_absolute_url(share)
            else:
                url = share.content.get_absolute_url(share)

            # Redirect to the URL
            return MovedPermanently(where=url)
        except:
            raise ErrorNotFound
