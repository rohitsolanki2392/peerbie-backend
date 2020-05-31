from rest_framework import serializers

from issues.models import Issue, Product


class IssueSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Issue
        fields = "__all__"


class ProductSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Product
        fields = "__all__"
