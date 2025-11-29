# import pytz
import os
import uuid

# import json
import os.path
from urllib.request import urlopen, Request, URLError
from urllib.parse import quote
import mimetypes
import requests
from io import BytesIO

# import json
from PIL import Image
from utils.cache.utils import cached

from django.db import models
from django.db.models import QuerySet
from django.contrib.auth.models import User
from django.conf import settings
from django.core.files.base import ContentFile
from utils.datastructures import SortedDict
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

# from uuidfield.fields import UUIDField
from utils.datastructures.hashpath import HashPathStorage
from utils.datastructures.gcp_storage import GCPStorage

from utils.thumbnailer import get_thumbnailer

# from  easy_thumbnails.exceptions import InvalidImageFormatError
# from api.interfaces import ISerializable
from geo.models import GeoDataSource
from utils.datastructures import CustomEnum

import logging

fileio_logger = logging.getLogger("fileio")


#
# Options and constants
#
MEDIA_URL = getattr(settings, "MEDIA_URL")
MEDIA_ROOT = getattr(settings, "MEDIA_ROOT")
UPLOADS_URL = getattr(settings, "UPLOADS_URL", MEDIA_URL)
THUMBNAIL_SIZES = getattr(settings, "THUMBNAIL_SIZES", [112])
STOCK_IMAGE_THUMBNAIL_SIZES = getattr(settings, "STOCK_IMAGE_THUMBNAIL_SIZES", [400])


#
# Model
#

# Example content type mappings
CONTENT_TYPE_MAPPINGS = {
    '.txt': 'text/plain',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    '.csv': 'text/csv',
    '.zip': 'application/zip',
    '.rar': 'application/vnd.rar',
    '.gz': 'application/gzip',
    '.bz2': 'application/x-bzip2',
    '.mp4': 'video/mp4',
    '.webm': 'video/webm',
    '.ogg': 'video/ogg',
    '.ogv': 'video/ogg',
    '.avi': 'video/x-msvideo',
    '.mov': 'video/quicktime',
    '.wmv': 'video/x-ms-wmv',
    '.mkv': 'video/x-matroska',
    '.flac': 'audio/flac',
    '.ogg': 'audio/ogg',
    '.mp3': 'audio/mpeg',
    '.wav': 'audio/x-wav',
    '.pdf': 'application/pdf',
    '.html': 'text/html',
    '.css': 'text/css',
    '.js': 'text/javascript',
    '.json': 'application/json',
    '.xml': 'application/xml',
}


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class Upload(models.Model):
    """Wraps an uploaded file with some meta information"""

    id = models.AutoField(primary_key=True)
    uid = models.CharField(max_length=50)
    created = models.DateTimeField(auto_now_add=True)
    storage = models.SmallIntegerField(choices=((0, "Local"), (1, "S3")), default=0)
    owner = models.ForeignKey(User, related_name="uploads", on_delete=models.CASCADE)
    path = models.CharField(max_length=100, default="")
    # sizes = models.CharField(max_length=100, null=True, blank=True)
    sizes = models.JSONField(null=True, blank=True)
    name = models.CharField(max_length=500, null=True, blank=True)
    content_type = models.CharField(max_length=250, null=True, blank=True)
    file_size = models.CharField(max_length=250, null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    class Meta:
        ordering = ("-created",)
        unique_together = ("owner", "uid")

    def __str__(self):
        return self.uid

    @property
    @cached
    def serialized_data(self):
        return {
            "uid": str(self.uid),
            "url": self.url,
            "owner": self.owner.username,
            "type": self.content_type,
            "thumbnails": self.get_thumbnails,
            "sizes": self.sizes,
            "name": self.name,
            "created": str(self.created),
        }

    @property
    def full_path(self):
        storage = HashPathStorage()
        return storage.path(self.path)

    @property
    def url(self):
        # Make sure we don't send back spaces or weird characters
        quoted_path = quote(self.path)

        if not str(quoted_path).startswith("uploads"):
            return os.path.join(f"{UPLOADS_URL}uploads/", quoted_path)
        return os.path.join(UPLOADS_URL, quoted_path)

    #
    # Exceptions
    #
    class URLDownloadFailure(Exception):
        pass

    #
    # Image methods
    #

    def straighten(self):
        """If the attachment is an image, rotate according to EXIF"""
        from thumbnails import straighten_image

        try:
            image = Image.open(self.full_path)
            right_way_up = straighten_image(image)
            if not (right_way_up == image):
                right_way_up.save(self.full_path, "jpeg")
        except:
            # If we can't load the image, just assume it's not an image and go on
            return

    @property
    def get_sizes_from_url(self):
        try:
            response = requests.get(self.url)
            img = Image.open(BytesIO(response.content))
            return {"width": img.width, "height": img.height}
        except:
            pass
        return None

    @property
    def get_sizes(self):
        if not self.sizes:
            self.sizes = self.get_sizes_from_url
        return self.sizes

    @property
    def get_thumbnails(self):
        thumbnails = {}
        for size in THUMBNAIL_SIZES:
            thumbnails[size] = self.get_thumbnail_name(size)
        return thumbnails

    def get_thumbnail_name(self, size):
        extention = 'jpg'
        if self.content_type and 'image/png' in self.content_type.lower():
            extention = 'png'
        elif self.content_type and 'image/jpeg' in self.content_type.lower():
            extention = 'jpg'
        elif self.content_type and 'image/gif' in self.content_type.lower():
            extention = 'gif'
        elif self.content_type and 'image/svg' in self.content_type.lower():
            extention = 'svg'
        if extention:
            return f"{settings.MEDIA_URL}/uploads/thumbnails/{self.path.split('/')[-1].split('.')[0]}_{size}x{size}.{extention}"
        return None

    def _gen_thumbnails(self, edge_color=None):
        """Returns a dictionary of thumbnails"""
        thumbnails = {}
        _path = self.full_path
        if settings.IS_DOCKER_ENV:
            file_path = f"uploads/{self.path}" if not str(self.path).startswith("uploads") else self.path
            thumbnailer = get_thumbnailer(GCPStorage(), file_path)
        else:
            thumbnailer = get_thumbnailer(_path)
        thumbnail_options = {"crop": True}
        for size in THUMBNAIL_SIZES:
            thumbnail_options.update({"size": (size, size)})
            try:
                thumbnailer.get_thumbnail(thumbnail_options)
            except:
                pass
            thumbnails[size] = None

        return thumbnails

    @property
    def thumbnails(self):
        return self.get_thumbnails

    def thumbnail_with_edge_color(self, edge_color):
        return self._gen_thumbnails(edge_color)

    @staticmethod
    def get_content_type(file_obj) -> str:
        """
        Gets the content type of an UploadedFile object, using a combination of
        the `content_type` attribute and the `mimetypes` library for accuracy.

        Args:
            file_obj: The UploadedFile object.

        Returns:
            The content type of the file, or 'application/octet-stream' if the
            content type cannot be determined.
        """

        # 1. Prioritize content_type attribute (if available)
        try:
            content_type = file_obj.content_type
            if content_type:
                return content_type
        except AttributeError:
            pass
        
        if file_obj and file_obj.name:
            # Try to determine content type from file extension
            _, ext = os.path.splitext(file_obj.name)
            if ext.lower() in CONTENT_TYPE_MAPPINGS:
                return CONTENT_TYPE_MAPPINGS[ext.lower()]

            # 2. Use mimetypes library for more comprehensive detection
            content_type, _ = mimetypes.guess_type(file_obj.name)
            if content_type:
                return content_type

        # 3. Fallback to 'application/octet-stream' for unknown types
        return 'application/octet-stream'


    #
    # Creation methods
    # #
    @classmethod
    def create_from_file(cls, file_obj, owner, edge_color=None, thumbnail_sizes=None):
        """Creates an upload from a File object"""
        storage = HashPathStorage()

        # NOTICE: Set the umask before saving so that newly created directories
        # have write access for the group enabled
        # os.umask(002)

        # Params
        name = file_obj.name if file_obj.name else "createdfromfile"
        content_type = cls.get_content_type(file_obj)
        path = storage.save(name, file_obj, content_type)
        file_size = file_obj.size
        uid = os.path.basename(path)
        try:
            upload = Upload.objects.get(uid=uid, owner=owner)
        except Upload.DoesNotExist:
            upload = Upload(uid=uid, owner=owner, path=path)
            upload.thumbnail = path
            upload.save()
            if edge_color:
                # changes for eventbrite
                from PIL import Image

                # create thumbnails
                upload.thumbnail_with_edge_color(edge_color)
                image = Image.open(upload.full_path)
                (width, height) = image.size
                upload.sizes = {"width": image.size[0], "height": image.size[1]}
                upload.save()
                # Update the event image into square(1*1) format
                thumbnailer = get_thumbnailer(upload.full_path)
                thumbnail_options = {"crop": True}

                if thumbnail_sizes:
                    for size in STOCK_IMAGE_THUMBNAIL_SIZES:
                        thumbnail_options.update({"size": (size, size)})
                        thumbnailer.get_thumbnail(thumbnail_options)
                    # manager = ThumbnailManager(upload.full_path, STOCK_IMAGE_THUMBNAIL_SIZES, MEDIA_ROOT, edge_color)
                else:
                    for size in THUMBNAIL_SIZES:
                        thumbnail_options.update({"size": (size, size)})
                        thumbnailer.get_thumbnail(thumbnail_options)
                    # manager = ThumbnailManager(upload.full_path, THUMBNAIL_SIZES, MEDIA_ROOT, edge_color)
                # if width > height:
                #     manager.create_thumbnail(upload.full_path, width)
                # else:
                #     manager.create_thumbnail(upload.full_path, height)
            # upload.straighten()
        upload.name = name
        upload.content_type = content_type
        upload.file_size = file_size
        upload.save()
        if content_type and "image" in content_type:
            upload._gen_thumbnails()

        return upload

    @classmethod
    def create_from_request(cls, request, owner):
        """Creates one or more uploads from a request, by cycling over the
        attached files and storing them independently.

        Returns: a (upload, multiple) tuple. If 'multiple' is True, then
        uploads is a list of uploads.
        """

        uploads = []

        # save all the attachments
        for attachment in request.FILES:
            upload = cls.create_from_file(attachment, owner, edge_color=None)
            uploads.append(upload)

        multiple = len(uploads) > 1
        return (uploads[0] if multiple else uploads, multiple)

    @classmethod
    def create_from_url(cls, url, owner, edge_color=None):
        """Creates an upload by downloading the file pointed at by the URL."""

        # Download the URL's content
        request = Request(url)

        # Report errors while downloading
        try:
            handle = urlopen(request)
            handle = ContentFile(handle.read())
        except URLError as e:
            raise cls.URLDownloadFailure(e.message)

        # Everything looks OK, generate the object and return it
        upload = cls.create_from_file(handle, owner, edge_color)
        return upload

    def save(self, *args, **kwargs):
        if not self.sizes and self.full_path:
            try:
                image = Image.open(self.full_path)
                self.sizes = {"width": image.size[0], "height": image.size[1]}
            except:
                self.sizes = self.get_sizes_from_url
        super(Upload, self).save(*args, **kwargs)


#
# Signals
#


def remove_file(sender, instance, **kwargs):
    """Make sure to delete the file after the DB record is deleted"""
    try:
        os.remove(instance.full_path)
        fileio_logger.debug("Deleted upload: %s" % instance.full_path)
    except Exception as e:
        fileio_logger.debug(
            "Error while deleting upload: %s", instance.full_path, exc_info=e
        )


models.signals.post_delete.connect(
    remove_file, sender=Upload, dispatch_uid="uploads.models.remove_file"
)


class GalleryQuerySet(QuerySet):
    def get_or_create_for_content(self, parent):
        "Returns the gallery for parent type"
        content_type = ContentType.objects.get_for_model(parent)

        qs = self.filter(content_type=content_type, content_uid=parent.pk)
        if qs.exists():
            # There shouldn't be multiple galleries, but whatever
            gallery = qs[0]
            created = False
        else:
            # Create one if there isn't
            gallery = Gallery(content_type=content_type, content_uid=parent.pk)
            gallery.save()
            created = True

        return gallery, created


class Gallery(models.Model):
    # Managers
    objects = BaseManager.from_queryset(GalleryQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=100, null=True, blank=True)
    # content relationship
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    content_uid = models.UUIDField(db_index=True, editable=False, null=True, blank=True)

    content = GenericForeignKey("content_type", "content_uid")

    class Meta:
        verbose_name_plural = "Galleries"

    # def __str__(self):
    #     return self.title

    # get related content user for sending
    # messages and notifications
    # @property
    # def is_related_content_user(self):
    #     from events.models import Event
    #     if isinstance(self.content, Event) and self.content.author_id:
    #         return True
    #     return False

    # @classmethod
    # def for_content(cls, content):
    #     content_type = ContentType.objects.get_for_model(content)
    #     return cls.objects.get(content_type=content_type,
    #                            content_uid=content.pk)

    # @property
    # def simplified(self):
    #     return {
    #         'uid': self.uid,
    #         'title': self.title,
    #         'content_type': self.content_type,
    #         'content': self.content.simplified
    #     }

    # def save(self, *args, **kwargs):
    #     self.uid = uuid.uuid4() if not self.uid else self.uid
    #     super(Gallery, self).save(*args, **kwargs)


class GalleryItemQuerySet(models.QuerySet):
    "Simple mixin to define extra functionality in galleryitem querysets"

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        galleryitem_ct = ContentType.objects.get_for_model(GalleryItem)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_like",
                        "select uid from generic_like where \
                        generic_like.content_uid=uploads_galleryitem.uid \
                        and generic_like.content_type_id=%s \
                        and generic_like.user_id=%s limit 1",
                    ),
                    (
                        "rel_flag",
                        "select uid from generic_flag where \
                        generic_flag.content_uid=uploads_galleryitem.uid \
                        and generic_flag.content_type_id=%s \
                        and generic_flag.user_id=%s limit 1",
                    ),
                ]
            ),
            select_params=(
                galleryitem_ct.pk,
                user.pk,
                galleryitem_ct.pk,
                user.pk,
                galleryitem_ct.pk,
            ),
        )


class GalleryItemManagerQuerySet(GalleryItemQuerySet):
    """Always create the queryset as an GalleryItemQuerySet"""

    def get_query_set(self):
        return GalleryItemQuerySet(self.model, using=self._db)


class GalleryItem(models.Model):
    # Manager
    objects = BaseManager.from_queryset(GalleryItemManagerQuerySet)()

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    image = models.OneToOneField(Upload, on_delete=models.CASCADE)
    gallery = models.ForeignKey(Gallery, on_delete=models.CASCADE)
    caption = models.CharField(max_length=120, null=True, blank=True)
    source = models.ForeignKey(
        GeoDataSource, null=True, blank=True, on_delete=models.CASCADE
    )
    source_uid = models.CharField(max_length=32, null=True, blank=True)

    #
    # URLs
    #
    # @models.permalink
    # def get_api_uri(self):
    #     return ('gallery-detail', (), {'uid': self.uid})

    # @property
    # def likes(self):
    #     from generic.models import Like
    #     return Like.for_content(self)

    # @property
    # def flags(self):
    #     from generic.models import Flag
    #     return Flag.for_content(self)

    # @property
    # def summarized(self):
    #     simple = self.simplified
    #     simple.update({
    #         'contentUid': self.gallery.content.uid,
    #         'content': self.gallery.content.summarized,
    #     })

    #     return simple

    # @property
    # def simplified_object(self):
    #     return {
    #         'uid': self.uid,
    #         'image': self.image.simplified
    #     }

    # @property
    # def safe_post(self):
    #     if self.image.postattachment_set.all()[:1].exists():
    #         return self.image.postattachment_set.all()[0].post.simplified
    #     return None

    # @property
    # def safe_content_type(self):

    #     if self.gallery.content_type_id and self.gallery.content_type.name == 'location':
    #         return 'shop'
    #     return self.gallery.content_type.name


class StockImage(models.Model):
    """Stock images for events/groups etc."""

    class Types(CustomEnum):
        EVENT = 0
        GROUP = 1
        CF_ICON = 2

    class States(CustomEnum):
        INACTIVE = 0
        ACTIVE = 1

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    type = models.PositiveSmallIntegerField(
        choices=Types.as_user_friendly(), default=Types.EVENT
    )
    state = models.PositiveSmallIntegerField(
        choices=States.as_user_friendly(), default=States.INACTIVE
    )
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    description = models.CharField(null=True, blank=True, max_length=100)
    created = models.DateTimeField(auto_now_add=True)
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    # @property
    # def simplified(self):
    #     simplified = {
    #         'uid': self.uid,
    #         'type': self.Types.to_slug(int(self.type)) if self.type else None,
    #         'upload': self.upload.simplified,
    #         'description': self.description,
    #         'created': self.created
    #     }
    #     simplified['upload']['thumbnails'] = self._gen_thumbnails()
    #     return simplified

    # @property
    # def summarized(self):
    #     return self.simplified

    # def _gen_thumbnails(self, edge_color=None):
    #     """Returns a dictionary of thumbnails"""
    #     manager = ThumbnailManager(self.upload.full_path, STOCK_IMAGE_THUMBNAIL_SIZES, MEDIA_ROOT, edge_color)
    #     result = {}
    #     for size, rel_name in manager.thumbnails.items():
    #         result[str(size)] = os.path.join(UPLOADS_URL, rel_name)

    #     return result


class Video(models.Model):
    """
    A video object as attachment.
    """
    class States(CustomEnum):
        Active = 1
        Inactive = 2
        InProgress = 3
        Deleted = 4
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255, default="Vemio Video", blank=True)
    description = models.TextField(blank=True, null=True)
    thumbnail = models.URLField(blank=True, null=True)
    source_uid = models.CharField(max_length=100, blank=True, null=True)
    uri = models.CharField(
        help_text="The uri of the video on the source platform, e.g., Vimeo or YouTube.",
        max_length=200
    )
    link = models.URLField(
        help_text="The link to the video on the source platform, e.g., Vimeo or YouTube.",
        blank=True,
        null=True,
    )
    player_embed_url = models.URLField(
        help_text="The embed URL for the video player, e.g., Vimeo or YouTube.",
        blank=True,
        null=True,
    )
    html = models.TextField(
        help_text="The HTML code to embed the video player, e.g., Vimeo or YouTube.",
        blank=True,
        null=True,      
    )
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    owner = models.ForeignKey(
        User, related_name="videos", on_delete=models.CASCADE, null=True, blank=True
    )
    state = models.IntegerField(
        default=States.Active.value,
        choices=States.as_user_friendly(),
        help_text="The state of the video.",
    )
    network = models.ForeignKey(
        "networks.Network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    # tags = models.ManyToManyField(
    #     "tags.Tag", related_name="videos", blank=True, help_text="Tags for the video."
    # )

    def __str__(self):
        return self.title

    class Meta:
        verbose_name_plural = "Videos"
        ordering = ("title",)


    @property
    @cached
    def serialized_data(self):
        return {
            "uid": str(self.uid),
            "url": self.uri,
            "player_embed_url": self.player_embed_url,
            "html": self.html,
            "link": self.link,
            "owner": self.owner.username,
            "type": None,
            "thumbnails": [
                {
                    "size": None,
                    "url": self.thumbnail
                } 
            ],
            "sizes": None,
            "name": self.title,
            "created": str(self.created),
        }