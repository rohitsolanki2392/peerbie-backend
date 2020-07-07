from rest_framework import serializers

from hashtags.models import HashTag


class HashTagSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = HashTag
        fields = "__all__"
