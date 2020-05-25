
from uploads.models import Upload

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
