
from rest_framework import serializers


class BaseSerializer(serializers.Serializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(BaseSerializer, self).__init__(*args, **kwargs)
