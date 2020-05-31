from rest_framework import serializers

from relationships.models import Relationship


class RelationshipSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Relationship
        fields = "__all__"
