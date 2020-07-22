
from rest_framework import serializers

from posts.serializers import CategorySerializer
from geo.models import Address, Country, City, Locale


class AddressSerializer(serializers.ModelSerializer):

    buildingNumber = serializers.CharField(source='building_number')
    cityUid = serializers.CharField(source='city.uid')
    state = serializers.CharField(source='city.state.name')
    city = serializers.CharField(source='city.name')

    class Meta:
        """Defining serializer meta data."""

        model = Address
        fields = '__all__'


class CountrySerializer(serializers.ModelSerializer):

    countryCode = serializers.CharField(source='country_code')
    contactsServices = serializers.SerializerMethodField(method_name='get_contact_services')
    # posts_category = CategorySerializer(many=True)
    networkService = serializers.SerializerMethodField(method_name='get_network_services')
    contactsCategories = serializers.SerializerMethodField(method_name='get_contact_categories')

    class Meta:
        """Defining serializer meta data."""

        model = Country
        fields = ('uid', 'name', 'code', 'contactsServices', 'contactsCategories',
                  'networkService', 'countryCode')

    def get_contact_services(self, obj):
        return [{"name": item.name, "slug": item.slug} for item in obj.contacts_service.all()]

    def get_network_services(self, obj):
        if obj.network_service:
            return {k.lower(): v for k, v in obj.network_service.items()}
        return {}

    def get_contact_categories(self, obj):
        return [CategorySerializer(instance=category).data for category in obj.posts_category.all()]


class CitySerializer(serializers.ModelSerializer):

    formatted_name = serializers.CharField()

    class Meta:
        """Defining serializer meta data."""

        model = City
        fields = '__all__'


class LocaleSerializer(serializers.ModelSerializer):

    class Meta:
        """Defining serializer meta data."""

        model = Locale
        fields = '__all__'
