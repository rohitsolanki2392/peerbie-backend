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
        self.request = kwargs.pop('request', None)
        self.reverse_user = True if "/relationships/followers/" in self.request.get_full_path() else False
        super(RelationshipSerializer, self).__init__(*args, **kwargs)

    # def get_from_user(self, obj):
    #     return UserSerializer(obj.from_user, network=self.network).data
    #
    # def get_to_user(self, obj):
    #     return UserSerializer(obj.to_user, network=self.network).data

    def get_user(self, obj):
        network = self.network
        contact = True if network and network == 'contact' else False
        reverse_user = self.reverse_user
        return obj.simplified_user_details(contact=contact, reverse_user=reverse_user, network=network)
