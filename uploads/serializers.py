from uploads.models import Upload, GalleryItem, StockImage, Video

from rest_framework import serializers
from utils.cache.utils import cached
from api.serializers import BaseModelSerializer


class UploadSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached(timeout=18000)
    def _simplified(self, obj):
        return {
            "url": obj.url,
            "thumbnails": obj.get_thumbnails,
            "uid": obj.uid,
            "sizes": obj.get_sizes,
            "name": obj.name,
            "owner": obj.owner.username,
            "type": obj.content_type,
            "created": obj.created,
        }


# class UploadSerializer(serializers.ModelSerializer):
#
#     # buildingNumber = serializers.CharField(source='building_number')
#     # cityUid = serializers.CharField(source='city.uid')
#     url = serializers.CharField()
#     owner = serializers.CharField(source='owner.username')
#     type = serializers.CharField(source='content_type')
#     thumbnails = serializers.DictField(source='_gen_thumbnails')
#     sizes = serializers.JSONField(source='get_sizes')
#
#     class Meta:
#         """Defining serializer meta data."""
#
#         model = Upload
#         fields = ('uid', 'url', 'thumbnails', 'sizes',
#                   'name', 'owner', 'created', 'type'
#                   )


class GalleryItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = GalleryItem
        fields = "__all__"


class StockImageSerializer(serializers.ModelSerializer):
    # upload = UploadSerializer()
    upload = serializers.SerializerMethodField()

    class Meta:
        model = StockImage
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop("network", None)
        self.user = kwargs.pop("user", None)
        self.many = kwargs.pop("many", False)
        self.point = kwargs.pop("point", None)
        self.member = kwargs.pop("member", None)
        super(StockImageSerializer, self).__init__()

    def get_upload(self, obj):
        return UploadSerializer(obj.upload).data if obj.upload_id else None


class VideoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Video
        fields = (
            "uid", "uri", 'link', 'html', 'player_embed_url', "state", 
            "owner", "created"
            )
        read_only_fields = (
            "uid", "uri", 'link', 'html', 'player_embed_url', "state", 
            "owner", "created"
            )