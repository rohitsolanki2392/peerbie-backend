
from users.models import Profile

from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework.exceptions import PermissionDenied


class ProfileSerializer(serializers.ModelSerializer):
    """Serializer of Device data, entered when a device first registered."""

    class Meta:
        """Defining serializer meta data."""

        model = Profile
        fields = '__all__'
