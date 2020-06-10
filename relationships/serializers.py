from rest_framework import serializers

from relationships.models import Relationship


class RelationshipSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Relationship
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RelationshipSerializer, self).__init__(*args, **kwargs)
