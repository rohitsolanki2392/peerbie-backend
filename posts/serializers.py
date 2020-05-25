
from rest_framework import serializers

from posts.models import Category


class CategorySerializer(serializers.ModelSerializer):

    serviceCategory = serializers.CharField(source='service_category')

    class Meta:
        """Defining serializer meta data."""

        model = Category
        fields = ('serviceCategory', 'name', 'slug')
