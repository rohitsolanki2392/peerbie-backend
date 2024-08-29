from django.shortcuts import get_object_or_404, Http404
from django.utils.translation import ugettext as _

# from djangorestframework.parsers import MultiPartParser

# from api.authentication import ApiKeyAuthentication, JWTAuthentication
# from api.shortcuts import ErrorPermissions, ErrorBadRequest, Created, NoContent,\
#     ErrorNotFound
# from api.decorators import limit, credentials_required
# from api.views import View
from rest_framework import status
from rest_framework.response import Response

from api.exceptions import ErrorNotFound
from api.views import BaseView
from uploads.serializers import UploadSerializer
from ..forms import UploadForm
from ..models import Upload

from users.tasks import create_user_identity_in_mongo
#
# Exceptions raised by this module
#


class AttachmentConfigurationError(Exception):
    pass


class CommonConfigurationMixin(object):
    """Abstracts the common configuration items shared by AttachmentListView and
    AttachmentsDetailView.
    """

    #
    # Properties
    #
    @property
    def content_class(self):
        klass = getattr(self.__class__, "__content_class__", None)
        if not klass:
            raise AttachmentConfigurationError(
                "Subclasses of \
                    AttachmentListView must specify what kind of \
                    content they support by specifying the __content_class__ \
                    attribute"
            )
        return klass

    @property
    def content_key(self):
        key = getattr(self.__class__, "__content_key__", "pk")
        return key

    @property
    def relationship(self):
        name = getattr(self.__class__, "__relationship__", "attachments")
        return name

    @property
    def maximum(self):
        """Returns the maximum number of attachments allowed in this resource"""
        return getattr(self.__class__, "__max_attachments__", 3)

    @property
    def owner_field(self):
        """Returns the field that represents the owner of the object"""
        owner = getattr(self.__class__, "__owner__", None)
        if not owner:
            raise AttachmentConfigurationError(
                "Subclasses of \
                    AttachmentListView must specify what field in the content\
                    object is the owner by overriding the __owner___ \
                    attribute"
            )
        return owner

    #
    # Utility methods
    #
    def is_owner(self, content, user):
        """Returns True if the user is the same as the owner of the object"""

        owner = getattr(content, self.owner_field, None)
        return owner == user

    def get_attachments(self, content):
        """Gets the uploads attached to an object"""

        objects = getattr(content, self.relationship)
        return objects

    def content_from_key(self, key):
        """Retrieves a content object"""
        return get_object_or_404(self.content_class, **{self.content_key: key})

    def add_attachment(self, content, upload):
        """Adds the attachment to the attachments manager. Override for views that
        use a 'through' table.
        """
        attachments = self.get_attachments(content)

        # Ignore the attachment if it's not already there
        if content.__class__.__name__ == "Profile":
            # content.images = []
            content.image = upload
            content.images.add(upload)
            content.save()
            create_user_identity_in_mongo.delay(str(content.user_id), insert=False)
        if upload not in attachments.all():
            attachments.add(upload)


class AttachmentListView(CommonConfigurationMixin, BaseView):
    # authentication = (ApiKeyAuthentication,)
    allowed_methods = ["get", "post"]

    serializer_class = UploadSerializer
    # parsers = (MultiPartParser,)

    # @limit(requests=10, minutes=1)
    def get(self, request, content_key):
        obj = self.content_from_key(content_key)
        # result = [u.simplified for u in self.get_attachments(obj).all()]
        return self.paginate(self.get_attachments(obj).all())
        # return result

    # @credentials_required
    # @limit(requests=10, minutes=2)
    def post(self, request, content_key):
        """Attach any images uploaded to the associated relationship"""

        # Make sure the user has permissions to do this

        # Check ownership
        content = self.content_from_key(content_key)
        if not self.is_owner(content, self.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        # Check number of attachments
        attachments = self.get_attachments(content)
        # if attachments.count() >= self.maximum:
        #     if self.maximum == attachments.count() == 1:
        #         attachments.remove(self.get_attachments(content).all()[0])
        #     else:
        #         return Response(
        #             data=_("Maximum number of attachments exceeded"),
        #             status=status.HTTP_400_BAD_REQUEST,
        #         )

        # Process form
        form = UploadForm(request.POST, request.FILES)
        if not form.is_valid():
            return Response(status=status.HTTP_400_BAD_REQUEST)

        # Attach the upload to relationship
        upload = form.save(self.user)
        self.add_attachment(content, upload)
        if self.user.profile:
            self.user.profile.delete_from_cache()

        return Response(
            data=UploadSerializer(instance=upload).data, status=status.HTTP_201_CREATED
        )


class AttachmentsDetailView(CommonConfigurationMixin, BaseView):
    # authentication = (ApiKeyAuthentication, JWTAuthentication)
    allowed_methods = ["get", "delete", "put"]

    def get_attachment_or_404(self, content, pk):
        """Finds the attachment or raises a 404 error"""

        attachments = self.get_attachments(content)
        try:
            index = int(pk) - 1
            return attachments.all()[index]
        except:
            raise Http404

    def get(self, request, content_key, pk):
        """Returns the nth attachment in the relationship"""

        content = self.content_from_key(content_key)
        upload = self.get_attachment_or_404(content, pk)

        return upload.simplified

    # @credentials_required
    def delete(self, request, content_key, pk):
        """Checks the permissions and ownership of the attachment,
        deletes it if necessary.
        """

        content = self.content_from_key(content_key)
        upload = self.get_attachment_or_404(content, pk)

        if self.is_owner(content, self.user):
            attachments = self.get_attachments(content)
            attachments.remove(upload)
            return Response(status=status.HTTP_204_NO_CONTENT)
        else:
            return Response(status=status.HTTP_403_FORBIDDEN)

    # @credentials_required
    def put(self, request, content_key, pk):
        """Replace the image at the current pk with a different image"""

        # Make sure the user has permissions to do this
        if not self.user.has_perm("uploads.add_upload"):
            return Response(status=status.HTTP_403_FORBIDDEN)

        # Check ownership
        content = self.content_from_key(content_key)
        if not self.is_owner(content, self.user):
            return Response(status=status.HTTP_403_FORBIDDEN)

        # Check index isn't too high
        try:
            index = int(pk)
        except ValueError:
            # raise ErrorBadRequest(_("Index must be integer value"))
            return Response(
                data=_("Index must be integer value"),
                status=status.HTTP_400_BAD_REQUEST,
            )

        if index > self.maximum:
            # raise ErrorBadRequest(_("Maximum number of attachments exceeded"))
            return Response(
                data=_("Maximum number of attachments exceeded"),
                status=status.HTTP_400_BAD_REQUEST,
            )

        # If there's no previous attachment, fail
        try:
            old_upload = self.get_attachment_or_404(content, pk)
        except ErrorNotFound:
            old_upload = None

        # Process a new upload
        if "uid" not in self.DATA:
            form = UploadForm(self.DATA, self.FILES)
            if not form.is_valid():
                # raise ErrorBadRequest(_("Can't create upload from submitted data"))
                return Response(
                    data=_("Can't create upload from submitted data"),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            upload = form.save(self.user)
        else:
            upload = get_object_or_404(Upload, uid=self.DATA.get("uid", ""))

        # Attach the upload to relationship
        self.add_attachment(content, upload)
        attachments = self.get_attachments(content)

        # Remove the old upload if there was one
        if old_upload is not None:
            attachments.remove(old_upload)

        # return Created(upload.simplified)
        return Response(
            data=UploadSerializer(instance=upload).data, status=status.HTTP_201_CREATED
        )