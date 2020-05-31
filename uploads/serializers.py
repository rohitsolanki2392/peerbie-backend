
from uploads.models import Upload, GalleryItem, StockImage

from rest_framework import serializers


class UploadSerializer(serializers.ModelSerializer):

    # buildingNumber = serializers.CharField(source='building_number')
    # cityUid = serializers.CharField(source='city.uid')
    url = serializers.CharField()
    thumbnails = serializers.CharField(source='_gen_thumbnails')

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
