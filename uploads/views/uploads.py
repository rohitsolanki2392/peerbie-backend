from django.shortcuts import get_object_or_404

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
from utils.vimeo_service import upload_video, get_video, update_video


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
