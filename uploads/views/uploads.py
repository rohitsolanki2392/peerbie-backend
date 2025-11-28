from django.shortcuts import get_object_or_404
import logging
import socket
import struct
import os
import tempfile
from django.conf import settings
from django.core.cache import cache
from utils.cache.utils import get_data_from_cache, set_data_to_cache
from utils.datastructures.hashpath import HashPathStorage
from rest_framework.permissions import AllowAny

from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework import status

from django.db.models import IntegerField, Q
from django.db.models.functions import Cast
from django.db.models.aggregates import Sum

from api.exceptions import ErrorBadRequest, ErrorNotFound
from api.views import BaseView

from ..models import Upload, Gallery, GalleryItem, StockImage, Video
from ..forms import UploadForm, GalleryItemForm
from ..serializers import UploadSerializer, GalleryItemSerializer, StockImageSerializer, VideoSerializer

from networks.models import Network
from posts.models import Post
from manageable_apps.models import CustomApp
from utils.vimeo_service import upload_video, get_video, update_video

# Allowed content types for upload proxy
ALLOWED_CONTENT_TYPES = [
    'image/png',
    'image/jpeg',
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',  # .docx
    'application/msword',  # .doc
]


def detect_content_type(file_obj):
    """
    Detect content type based on magic bytes for common formats.
    Fallback to file extension or default.
    """
    try:
        # Read first 16 bytes
        file_obj.seek(0)
        header = file_obj.read(16)
        file_obj.seek(0)  # Reset pointer
        
        if header.startswith(b'\x89PNG\r\n\x1a\n'):
            return 'image/png'
        elif header.startswith(b'\xff\xd8\xff'):
            return 'image/jpeg'
        elif header.startswith(b'%PDF-'):
            return 'application/pdf'
        elif header.startswith(b'PK\x03\x04'):
            # Could be .docx or .zip - need to check further
            file_obj.seek(0)
            # Read more to check for Word document signature
            try:
                content = file_obj.read(512)
                file_obj.seek(0)
                if b'word/' in content or b'[Content_Types].xml' in content:
                    return 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            except Exception:
                file_obj.seek(0)
        elif header.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
            # Old Word document (.doc)
            return 'application/msword'
        
    except Exception:
        pass
        
    # Fallback to existing logic
    return Upload.get_content_type(file_obj)


class UploadListView(BaseView):

    serializer_class = UploadSerializer

    parsers = (MultiPartParser,)
    form = UploadForm

    def post(self, request):
        # make sure the user has permissions to do this
        # if not self.user.has_perm('uploads.add_upload'):
        #     raise ErrorPermissions()

        # process form
        network_uid = self.data.get("network_uid")
        if not network_uid:
            raise ErrorBadRequest("Network uid should be sent")
        if not Network.objects.filter(uid=network_uid).exists():
            raise ErrorBadRequest("Invalid network_uid sent")
        
        upload_type = self.data.get("type", "video")
        network = Network.objects.get(uid=network_uid)
        if upload_type == "video":
            video_file = request.FILES.get("payload")
            if not video_file:
                raise ErrorBadRequest("Video file is required for upload")
            # Upload the video to Vimeo or any other service
            video_data = upload_video(
                video_file,
                title=self.data.get("title", "Uploaded Video"),
                description=self.data.get("description", ""),
            )
            if not video_data:
                raise ErrorBadRequest("Failed to upload video")
            # Create an Upload instance for the video
            video_obj = Video.objects.create(
                owner=self.user,
                title=video_data.get("name", "Uploaded Video"),
                description=video_data.get("description", ""),
                link=video_data.get("link"),
                uri=video_data.get("uri"),
                html=video_data['embed']['html'],
                player_embed_url=video_data.get("player_embed_url", ""),
                network=network,
            )
            serializer = VideoSerializer(instance=video_obj)
        else:

            form = UploadForm(request.POST, request.FILES)
            if not form.is_valid():
                raise ErrorBadRequest(form.errors)
            upload = form.save(self.user)
            upload.network = network
            upload.save()
            file_sizes = (
                Upload.objects.filter(
                    Q(file_size__isnull=False), ~Q(file_size=""), Q(network=network)
                )
                .annotate(as_float=Cast("file_size", IntegerField()))
                .aggregate(Sum("as_float"))["as_float__sum"]
            )
            if not network.plan_quotas:
                network.plan_quotas = {}
            network.plan_quotas["file_size"] = file_sizes
            network.save()

            serializer = UploadSerializer(instance=upload)
        return Response(serializer.data, status=status.HTTP_200_OK)


class UploadDetailView(BaseView):

    serializer_class = UploadSerializer

    def get(self, request, uid):
        "Return the serialized upload"
        matching = Upload.objects.filter(uid=uid)
        if len(matching):
            upload = matching[0]
        else:
            raise ErrorNotFound()

        serializer = UploadSerializer(instance=upload)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, uid):
        "Delete uploads matching this UID if they belong to the current user"

        matching = Upload.objects.filter(uid=uid)
        if not len(matching):
            raise ErrorNotFound()

        # check the user is the creator
        for upload in matching:
            if self.user == upload.owner:
                upload.delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


class UploadMineListView(BaseView):
    # "Allows the user to view (eventually manage) his previous uploads"

    serializer_class = UploadSerializer

    def get(self, request):
        "Gets all images associated with the user"
        uploads = Upload.objects.filter(owner=self.user)  # .distinct('path')

        return self.paginate(list(set(uploads)))


class GalleryListView(BaseView):

    serializer_class = GalleryItemSerializer

    PARENT_CLASS = None
    form = GalleryItemForm

    @property
    def parent_class(self):
        return self.__class__.PARENT_CLASS

    def get_or_create_content_object(self, uid):
        parent = get_object_or_404(self.parent_class, pk=uid)
        return Gallery.objects.get_or_create_for_content(parent)

    def get(self, request, uid):
        gallery, created = self.get_or_create_content_object(uid)
        if self.user.is_authenticated:
            queryset = (
                gallery.galleryitem_set.all()
                .annotate_for_user(self.user)
                .order_by("-image__created")
            )
        else:
            queryset = gallery.galleryitem_set.all().order_by("-image__created")

        return self.paginate(queryset)

    def post(self, request, uid):

        gallery, created = self.get_or_create_content_object(uid)
        # process form

        form = GalleryItemForm(request.POST)
        if not form.is_valid():
            raise ErrorBadRequest(form.errors)

        gallery_item = form.save(gallery)

        # clear related content cache
        # from cache.utils import delete
        # delete(gallery_item.gallery.content)

        serializer = GalleryItemSerializer(instance=gallery_item)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class GalleryForContentListView(BaseView):

    serializer_class = GalleryItemSerializer

    PARENT_CLASS = None

    @property
    def parent_class(self):
        return self.__class__.PARENT_CLASS

    def get(self, request, uid):
        parent = get_object_or_404(self.parent_class, pk=uid)
        uploads = parent.photos.all()
        if self.user.is_authenticated:
            queryset = (
                GalleryItem.objects.filter(image__in=uploads)
                .annotate_for_user(self.user)
                .order_by("image__created")
            )
        else:
            queryset = GalleryItem.objects.filter(image__in=uploads).order_by(
                "image__created"
            )
        if isinstance(parent, Post):
            if (parent.type.slug == "photo") and parent.content:
                queryset = queryset.filter(gallery__content_uid=parent.content_uid)
            else:
                queryset = []

        return self.paginate(queryset)


class StockImageListView(BaseView):
    """
    Default - Return all active stock images
    To filter images for events, groups and custom flow icons we can pass type = event.
    parameters:
    type = event - Return all active images with event as type
    type = group - Return all active images with event as group
    type = custom_flow - Return all active custom flow icons
    """

    serializer_class = StockImageSerializer

    def get(self, request):
        """Return the serialized upload"""
        stocks = StockImage.objects.filter(state=StockImage.States.ACTIVE.value)
        img_type = request.GET.get("type", None)
        network = request.GET.get("app_id") or request.GET.get("network")
        if network and network == "9405571b-8df0-4ea6-80cf-5a4ff294874b":
            stocks = stocks.filter(network_id=network)
        else:
            stocks = stocks.filter(network__isnull=True)
        if img_type:
            if img_type == "event":
                stocks = stocks.filter(type=StockImage.Types.EVENT.value)
            elif img_type == "group":
                stocks = stocks.filter(type=StockImage.Types.GROUP.value)
            elif img_type == "custom_flow":
                stocks = stocks.filter(type=StockImage.Types.CF_ICON.value)
        return self.paginate(stocks)


class StockImageDetailView(BaseView):
    serializer_class = StockImageSerializer

    def get(self, request, stock_uid):
        if self.user.is_authenticated:
            stocks = StockImage.objects.filter(
                uid=stock_uid, state=StockImage.States.ACTIVE.value
            )
            if stocks.exists():
                data = StockImageSerializer(stocks, many=True).data[0]
            else:
                raise ErrorNotFound()

        return Response(data, status=status.HTTP_200_OK)


class UploadProxyView(BaseView):
    """
    Proxy upload to GCP with token validation and virus scanning.
    """
    http_method_names = ["post"]
    permission_classes = (AllowAny,)
    parser_classes = (MultiPartParser,)

    def post(self, request):
        # 1. Validate Token
        auth_header = request.META.get("HTTP_AUTHORIZATION", "")
        if not auth_header.startswith("Bearer "):
            raise ErrorBadRequest("Missing or invalid Authorization header")
        
        token = auth_header.split(" ")[1]
        token_key = f"upload_token:{token}"
        token_data = get_data_from_cache(token_key)
        
        if not token_data:
            raise ErrorBadRequest("Invalid or expired upload token")
            
        if token_data.get("used"):
            raise ErrorBadRequest("Upload token already used")

        # Mark token as used immediately to prevent race conditions
        token_data["used"] = True
        # Update cache with short expiry
        set_data_to_cache(token_key, token_data, expiry=10800)

        # 2. Validate File
        file_obj = request.FILES.get("file")
        if not file_obj:
            # Try 'payload' as well since UploadListView uses it
            file_obj = request.FILES.get("payload")
        
        if not file_obj:
            raise ErrorBadRequest("No file provided")

        if file_obj.size > token_data.get("max_size", 15 * 1024 * 1024):
             raise ErrorBadRequest("File too large")


        # Determine content type
        content_type = detect_content_type(file_obj)
        
        # Validate content type
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise ErrorBadRequest(f"File type not allowed. Only PDF, Word, PNG, and JPEG files are accepted.")


        # 3. Virus Scan (ClamAV)
        if getattr(settings, "CLAMAV_ENABLED", False):
            clamav_host = getattr(settings, "CLAMAV_HOST", "clamav")
            clamav_port = getattr(settings, "CLAMAV_PORT", 3310)
            
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(10)
                s.connect((clamav_host, clamav_port))
                
                # Send INSTREAM command
                s.send(b"zINSTREAM\0")
                
                # Send file chunks
                for chunk in file_obj.chunks():
                    # Chunk size must be big-endian unsigned int
                    size = struct.pack("!I", len(chunk))
                    s.send(size + chunk)
                
                # Send zero-length chunk to end stream
                s.send(struct.pack("!I", 0))
                
                # Read response
                response = s.recv(1024).decode("utf-8").strip()
                s.close()
                
                if "FOUND" in response:
                    logging.warning(f"ClamAV detected virus: {response}")
                    raise ErrorBadRequest("Virus detected in file")
                elif "OK" not in response:
                    logging.error(f"ClamAV unexpected response: {response}")
                    raise ErrorBadRequest("File scan failed")
                    
            except (socket.error, socket.timeout) as e:
                logging.error(f"ClamAV connection error: {e}")
                # Fail open or closed? Failing closed for security as per previous logic
                raise ErrorBadRequest("Virus scan service unavailable")

        # 4. Upload to GCP
        storage = HashPathStorage()
        # Use a specific path for these uploads
        app_uid = token_data.get('app_uid', 'unknown')
        file_path = f"ext-forms/{file_obj.name}"
        saved_path = storage.save(file_path, file_obj, content_type)
        
        # 5. Create Upload Object
        try:
            app = CustomApp.objects.get(uid=app_uid)
            owner = app.user
        except CustomApp.DoesNotExist:
            # Fallback if app not found (shouldn't happen with valid token)
            # We might want to log this
            logging.error(f"CustomApp {app_uid} not found for upload proxy")
            # Create a dummy user or fail? 
            # For now, let's fail since we need an owner
            raise ErrorBadRequest("Invalid App UID")
        print(
            "upload proxy",
            saved_path,
            owner,
            app,
            file_obj,
            content_type,
            file_obj.size,
            app.network
        )
        uid = os.path.basename(saved_path)
        try:
            upload = Upload.objects.get(uid=uid, owner=owner)
        except Upload.DoesNotExist:
            upload = Upload.objects.create(
                uid=uid, # Using filename as UID might be risky if not unique, but standard flow uses uuid
                owner=owner,
                path=saved_path,
                name=file_obj.name,
                content_type=content_type,
                file_size=file_obj.size,
                network=app.network
            )
        
        # Generate thumbnails if image
        if content_type and "image" in content_type:
             upload._gen_thumbnails()

        serializer = UploadSerializer(upload)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
