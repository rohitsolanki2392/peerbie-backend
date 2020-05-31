from rest_framework import serializers

from folders.models import Folder


class FolderSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Folder
        fields = "__all__"
