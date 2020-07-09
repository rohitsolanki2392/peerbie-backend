from rest_framework import serializers

from relationships.models import Relationship
from users.serializers import UserSerializer


class RelationshipSerializer(serializers.ModelSerializer):

    # from_user = serializers.SerializerMethodField()
    # to_user = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()

    class Meta:
        """Defining serializer meta data."""

        model = Relationship
        fields = ['user']

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RelationshipSerializer, self).__init__(*args, **kwargs)

    # def get_from_user(self, obj):
    #     return UserSerializer(obj.from_user, network=self.network).data
    #
    # def get_to_user(self, obj):
    #     return UserSerializer(obj.to_user, network=self.network).data

    def get_user(self, obj):
        return obj.simplified_user_details()
