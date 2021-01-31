from rest_framework import serializers

from hashtags.models import HashTag
from api.serializers import BaseSerializer


class HashTagSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = HashTag
        fields = "__all__"
