from rest_framework import serializers

from posts.serializers import CategorySerializer
from geo.models import Locale
from api.serializers import BaseModelSerializer
from utils.cache.utils import cached


class AddressSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "buildingNumber": obj.building_number,
            "cityUid": obj.city.uid if obj.city_id else None,
            "state": obj.city.state.name if obj.city_id and obj.city.state_id else None,
            "city": obj.city.name if obj.city_id else None,
        }


# class AddressSerializer(serializers.ModelSerializer):

#     buildingNumber = serializers.CharField(source='building_number')
#     cityUid = serializers.CharField(source='city.uid')
#     state = serializers.CharField(source='city.state.name')
#     city = serializers.CharField(source='city.name')

#     class Meta:
#         """Defining serializer meta data."""

#         model = Address
#         fields = '__all__'


class CountrySerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "name": obj.name,
            "code": obj.code,
            "contactsServices": self.get_contact_services(obj),
            "networkService": self.get_network_services(obj),
            "contactsCategories": self.get_contact_categories(obj),
            "countryCode": obj.country_code,
        }

    def get_contact_services(self, obj):
        return [
            {"name": item.name, "slug": item.slug}
            for item in obj.contacts_service.all()
        ]

    def get_network_services(self, obj):
        if obj.network_service:
            return {k.lower(): v for k, v in obj.network_service.items()}
        return {}

    def get_contact_categories(self, obj):
        return [
            CategorySerializer(instance=category).data
            for category in obj.posts_category.all()
        ]


# class CountrySerializer(serializers.ModelSerializer):

#     countryCode = serializers.CharField(source='country_code')
#     contactsServices = serializers.SerializerMethodField(method_name='get_contact_services')
#     # posts_category = CategorySerializer(many=True)
#     networkService = serializers.SerializerMethodField(method_name='get_network_services')
#     contactsCategories = serializers.SerializerMethodField(method_name='get_contact_categories')

#     class Meta:
#         """Defining serializer meta data."""

#         model = Country
#         fields = ('uid', 'name', 'code', 'contactsServices', 'contactsCategories',
#                   'networkService', 'countryCode')

#     def get_contact_services(self, obj):
#         return [{"name": item.name, "slug": item.slug} for item in obj.contacts_service.all()]

#     def get_network_services(self, obj):
#         if obj.network_service:
#             return {k.lower(): v for k, v in obj.network_service.items()}
#         return {}

#     def get_contact_categories(self, obj):
#         return [CategorySerializer(instance=category).data for category in obj.posts_category.all()]


class CitySerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "formatted_name": obj.formatted_name,
            "point": obj.point,
            "source_uid": obj.source_uid,
            "poly": obj.poly,
            "name": obj.name,
            "name_en": obj.name_en,
            "verified": obj.verified,
            "is_fetching": obj.is_fetching,
            "is_parent": obj.is_parent,
            "fetched": obj.fetched,
            "source": obj.source_id,
            "parent_city": obj.parent_city.uid if obj.parent_city else None,
            "country": obj.country_id,
            "timezone": obj.timezone_id,
            # "state": obj.state_id
            "state_uid": obj.state_id,
        }


# class CitySerializer(serializers.ModelSerializer):

#     formatted_name = serializers.CharField()

#     class Meta:
#         """Defining serializer meta data."""

#         model = City
#         fields = '__all__'


class LocaleSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "id": obj.id,
            "name": obj.name,
            "code": obj.code,
            "lcid": obj.lcid,
            "codepage": obj.codepage,
            "support": obj.support,
            "closest": obj.closest_id,
        }


class TimezoneSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "id": obj.id,
            "name": obj.name,
            "offset": obj.offset,
        }
