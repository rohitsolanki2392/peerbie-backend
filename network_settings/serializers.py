
from rest_framework import serializers
from geo.geo_utils import find_distance_between_points

from network_settings.models import Role, Department, SubscriptionTemplate, Location, \
    Checkin, SavedLocation, LocationCategory

from networks.models import Member
from uploads.serializers import UploadSerializer
from geo.serializers import AddressSerializer
from users.serializers import UserSerializer
from api.serializers import BaseSerializer, BaseModelSerializer
from utils.cache.utils import cached


class RoleSerializer(serializers.ModelSerializer):

    info = serializers.SerializerMethodField(method_name='get_info')

    def get_info(self, obj):
        return obj.summarized_for_user(self.user, member=self.member)

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.user = kwargs.pop('user', None)
        self.member = kwargs.pop('member', None)
        super(RoleSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Role
        fields = ['info']


class DepartmentSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = Department
        exclude = ('network_type', 'name_en', 'name_tr', 'name_hi')


class SubscriptionTemplateSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = SubscriptionTemplate
        fields = "__all__"


class CheckinSerializer(BaseModelSerializer):

    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            'uid': obj.uid,
            'location': self.get_location(obj),
            'user': self.get_user(obj),
            'rating': obj.rating,
            'body': obj.body,
            'checkInDate': obj.checkin_date,
            'checkOutDate': obj.checkout_date,
            'network': obj.network_id
        }

    def get_user(self, obj):
        return UserSerializer(obj.user, network=obj.network).data

    def get_location(self, obj):
        return obj.location.serialized_data if obj.location_id else None


# class CheckinSerializer(serializers.ModelSerializer, BaseSerializer):
#     user = serializers.SerializerMethodField()
#     location = serializers.SerializerMethodField()
#
#     class Meta:
#         model = Checkin
#         fields = "__all__"
#
#     def get_user(self, obj):
#         return UserSerializer(obj.user, network=obj.network).data
#
#     def get_location(self, obj):
#         return obj.location.serialized_data if obj.location_id else None


class LocationSerializer(serializers.ModelSerializer, BaseSerializer):

    point = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()
    distance = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()
    # image = UploadSerializer()
    image = serializers.SerializerMethodField()
    # address = AddressSerializer()
    address = serializers.SerializerMethodField()
    checkin_count = serializers.SerializerMethodField()
    # last_review = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        self.network = kwargs.pop('network', None)
        self.point = kwargs.pop('point', None)
        self.user = kwargs.pop('user', None)
        super(LocationSerializer, self).__init__(*args, **kwargs)

    class Meta:
        model = Location
        fields = ['uid', 'created', 'venue_id', 'source', 'category', 'name', 'address',
                  'image', 'rating', 'website', 'phone', 'point', 'reviews', 'distance',
                  'average_rating', 'user_ratings_count', 'checkin_count']

    def get_image(self, obj):
        return UploadSerializer(obj.image).data if obj.image_id else None

    def get_address(self, obj):
        return AddressSerializer(obj.address).data

    def get_point(self, obj):
        return {'latitude': obj.point.y if obj.point else None,
                'longitude': obj.point.x if obj.point else None}

    # def get_last_review(self, obj):
    #     return obj.last_review(self.user)

    def get_category(self, obj):
        return obj.category.name if obj.category_id else None

    def get_checkin_count(self, obj):
        network_id = self.network.uid if self.network else None
        return Checkin.summary_count_for_user(location=obj, network=network_id, user=self.user)

    def get_reviews(self, obj):
        if self.user:
            network_uids = Member.objects.filter(user=self.user).values_list('network_id', flat=True)
            return CheckinSerializer(
                Checkin.objects.filter(
                    location=obj,
                    network_id__in=network_uids).order_by('-created'),
                many=True, user=self.user, network=self.network).data
        return []

    def get_distance(self, obj):
        if self.point and obj.point:
            return find_distance_between_points(obj.point.y, obj.point.x, self.point.y, self.point.x)
        elif self.network:
            return self.network.get_distance_of_network(obj.point)
        return None


class SavedLocationSerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = SavedLocation
        fields = "__all__"


class LocationCategorySerializer(serializers.ModelSerializer, BaseSerializer):

    class Meta:
        model = LocationCategory
        fields = "__all__"
