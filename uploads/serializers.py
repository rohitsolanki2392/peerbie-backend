
from uploads.models import Upload, GalleryItem, StockImage

from rest_framework import serializers


class UploadSerializer(serializers.ModelSerializer):

    # buildingNumber = serializers.CharField(source='building_number')
    # cityUid = serializers.CharField(source='city.uid')
    url = serializers.CharField()
    owner = serializers.CharField(source='owner.username')
    type = serializers.CharField(source='content_type')
    thumbnails = serializers.DictField(source='_gen_thumbnails')
    sizes = serializers.JSONField(source='get_sizes')

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(UploadSerializer, self).__init__(*args, **kwargs)

    class Meta:
        """Defining serializer meta data."""

        model = Upload
        fields = ('uid', 'url', 'thumbnails', 'sizes',
                  'name', 'owner', 'created', 'type'
                  )


class GalleryItemSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = GalleryItem
        fields = "__all__"


class StockImageSerializer(serializers.ModelSerializer):
    upload = UploadSerializer()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = StockImage
        fields = "__all__"
