
from uploads.models import Upload, GalleryItem, StockImage

from rest_framework import serializers


class UploadSerializer(serializers.ModelSerializer):

    # buildingNumber = serializers.CharField(source='building_number')
    # cityUid = serializers.CharField(source='city.uid')
    url = serializers.CharField()
    thumbnails = serializers.DictField(source='_gen_thumbnails')
    # sizes = serializers.DictField(source='get_image_size')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UploadSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = Upload
        fields = ('uid', 'url', 'thumbnails', 'sizes')


class GalleryItemSerializer(serializers.ModelSerializer):

    class Meta:
        model = GalleryItem
        fields = "__all__"


class StockImageSerializer(serializers.ModelSerializer):

    class Meta:
        model = StockImage
        fields = "__all__"
