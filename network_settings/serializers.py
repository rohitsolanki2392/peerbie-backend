
from rest_framework import serializers

from network_settings.models import Role, Department, SubscriptionTemplate, Location, \
    Checkin, SavedLocation, LocationCategory


class RoleSerializer(serializers.ModelSerializer):

    info = serializers.SerializerMethodField(method_name='get_info')

    def get_info(self, obj):
        return obj.summarized_for_user(self.user)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(RoleSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Role
        fields = ['info']


class DepartmentSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(DepartmentSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Department
        fields = "__all__"


class SubscriptionTemplateSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(SubscriptionTemplateSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = SubscriptionTemplate
        fields = "__all__"


class LocationSerializer(serializers.ModelSerializer):

    point = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(LocationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Location
        fields = "__all__"

    def get_point(self, obj):
        return {'latitude': obj.point.y if obj.point else None,
                'longitude': obj.point.x if obj.point else None}


class CheckinSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(CheckinSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Checkin
        fields = "__all__"


class SavedLocationSerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(SavedLocationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = SavedLocation
        fields = "__all__"


class LocationCategorySerializer(serializers.ModelSerializer):

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        super(LocationCategorySerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = LocationCategory
        fields = "__all__"
