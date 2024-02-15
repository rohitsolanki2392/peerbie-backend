from rest_framework import status

from api.views import BaseView
from uploads.views.attachments import AttachmentListView, AttachmentsDetailView

# from api.shortcuts import ErrorNotFound, ErrorPermissions
from ..models import Profile

# from django.shortcuts import get_object_or_404
from uploads.models import GalleryItem

# from django.contrib.auth.models import User
from rest_framework.response import Response

# from api.authentication import ApiKeyAuthentication
# from api.decorators import credentials_required, limit, limit_post
# from api.views import View
# from api.pagination import PaginationMixin


class CommonConfiguration(object):
    __content_class__ = Profile
    __content_key__ = "uid"
    __relationship__ = "images"
    __max_attachments__ = 1
    __owner__ = "user"
    __ = "user__username"


class ProfileImagesListView(CommonConfiguration, AttachmentListView):
    pass


class ProfileImagesDetailView(CommonConfiguration, AttachmentsDetailView):
    def get_attachment_or_404(self, content, pk):
        """Override to manage images in reverse chronological order. We always want
        the last image to be upladed to be replaced.
        """

        attachments = self.get_attachments(content)
        try:
            index = int(pk) - 1
            return attachments.order_by("-created")[index]
        except:
            return Response(status=status.HTTP_404_NOT_FOUND)


class UserUploadsListView(BaseView):
    allowed_methods = ["get"]

    # @credentials_required
    # @limit(requests=20, minutes=1)
    def get(self):
        # Gets all images uploaded by the user
        if self.user.is_authenticated():
            queryset = (
                GalleryItem.objects.filter(image__owner=self.user)
                .annotate_for_user(self.user)
                .order_by("-image__created")
            )
        else:
            queryset = GalleryItem.objects.filter(image__owner=self.user).order_by(
                "-image__created"
            )

        return self.paginate(queryset)

    def process_object(self, obj):
        "Simplifies the uploads"
        return obj.simplified
