
from rest_framework import serializers

from network_settings.models import Role, Department, SubscriptionTemplate, Location, \
    Checkin, SavedLocation, LocationCategory


class RoleSerializer(serializers.ModelSerializer):

    class Meta:
        model = Role
        fields = "__all__"


class DepartmentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Department
        fields = "__all__"


class SubscriptionTemplateSerializer(serializers.ModelSerializer):

    class Meta:
        model = SubscriptionTemplate
        fields = "__all__"


class LocationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Location
        fields = "__all__"


class CheckinSerializer(serializers.ModelSerializer):

    class Meta:
        model = Checkin
        fields = "__all__"


class SavedLocationSerializer(serializers.ModelSerializer):

    class Meta:
        model = SavedLocation
        fields = "__all__"


class LocationCategorySerializer(serializers.ModelSerializer):

    class Meta:
        model = LocationCategory
        fields = "__all__"
