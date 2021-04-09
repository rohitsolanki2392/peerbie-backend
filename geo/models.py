import uuid
# import json

# import pattern.en
from django.contrib.gis.db import models
# from cache.utils import cached
from django.contrib.auth.models import User
from django.contrib.postgres.fields import JSONField
# from uuidfield.fields import UUIDField
import pytz

# from api.interfaces import ISerializable
from utils.datastructures import CustomEnum

# from search.utils.postgresql import generate_tsquery
from django.db.models.query import QuerySet
# from django.db.models import Manager as GeoManager

from django.contrib.postgres.search import SearchVector, SearchQuery
from django.db.models import Q


def gen_uid():
    return uuid.uuid1().hex


class GeoDataSource(models.Model):
    """It's a good idea to store information of where
    we get the data from, in case we need to delete it if legal
    issues arise.
    """
    name = models.CharField(max_length=20)
    # we'll use this as an internal way to identify the source in scripts
    code = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return self.name

    @classmethod
    def from_code(cls, code):
        return cls.objects.get(code=code)

    class Meta:
        verbose_name = 'Data source'


class GeoObject(models.Model):
    """An object that can be positioned on a map, searched by locality, etc."""
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    point = models.PointField(null=True, blank=True)

    objects = models.Manager()

    class Meta:
        abstract = True


class SourcedGeoObject(GeoObject):
    "A GeoObject coming from a third party like Google Maps, Yelp, etc."
    source = models.ForeignKey(GeoDataSource, on_delete=models.CASCADE)
    source_uid = models.CharField(max_length=50, blank=True)

    class Meta:
        abstract = True
        unique_together = ('source', 'source_uid')


class GeoArea(SourcedGeoObject):
    """An area defined in a map, ideal for hit-testing GeoObjects
    against.

    """
    poly = models.MultiPolygonField(null=True, blank=True)
    objects = models.Manager()

    class Meta:
        abstract = True


class Locale(models.Model):
    name = models.CharField(max_length=50, unique=True)
    code = models.CharField(max_length=4, blank=True)
    lcid = models.CharField(max_length=5, blank=True)
    codepage = models.IntegerField(null=True)
    support = models.BooleanField(default=True)
    closest = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return "%s (%s)" % (self.name, self.lcid)


class Timezone(models.Model):
    name = models.CharField(max_length=50)
    offset = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        ordering = ('name',)

    @property
    def as_pytz_timezone(self):
        """
        Converts to the corresponding PyTZ timezone for this timezone

        Returns: a pytz.timezone object if the timezone was found, or pytz.utc
        if the lookup fails
        """

        try:
            tz = pytz.timezone(self.name)
        except pytz.UnknownTimeZoneError:
            return pytz.utc
        return tz

    def __str__(self):
        return "%s (GMT %d)" % (self.name, int(self.offset))


class DSTTimezone(models.Model):
    name = models.CharField(max_length=100)
    offset = models.DecimalField(max_digits=5, decimal_places=2)
    dst_offset = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = u'DST Timezone'
        verbose_name_plural = u'DST Timezones'

    def __str__(self):
        return self.name


class Country(GeoArea):

    class NetworkPermissions(CustomEnum):
        Disabled = 0
        Enabled = 1
        Restricted = 2

    code = models.CharField(max_length=2)
    name = models.CharField(max_length=100)
    tld = models.CharField(max_length=4)
    currency_name = models.CharField(max_length=40)
    currency_code = models.CharField(max_length=4)
    locales = models.ManyToManyField(Locale, related_name='countries')
    default_locale = models.ForeignKey(
        Locale, related_name='country_default_language', null=True, blank=True, on_delete=models.SET_NULL)
    country_code = models.IntegerField(null=True, blank=True)
    public = models.BooleanField(default=False)
    networks = models.BooleanField(default=True)
    contacts = models.BooleanField(default=True, verbose_name="contacts")
    contacts_service = models.ManyToManyField(
        'network_settings.Service', verbose_name='Contacts Service', related_name='contact_service', blank=True)
    public_service = models.ManyToManyField(
        'network_settings.Service', related_name='public_service', blank=True)
    network_service = JSONField(null=True, blank=True)
    supported_locales = models.ManyToManyField(
        Locale, related_name='countries_supported_locales', blank=True)
    public_category = models.ManyToManyField('PublicCategory', blank=True)
    posts_category = models.ManyToManyField('posts.Category', blank=True)
    points_enabled = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    class Meta:
        ordering = ('name',)
        verbose_name_plural = 'Countries'

    # @property
    # @cached
    # def simplified(self):
    #     return {
    #         'uid': self.uid,
    #         'name': self.name,
    #         'countryCode': self.country_code,
    #         'code': self.code,
    #     }

    @property
    def get_network_service(self):
        if self.network_service:
            return self.network_service
        return {}

    def get_network_permission(self, network_type):
        if self.network_service:
            perm = self.network_service.get(network_type.title())
            return int(perm) if perm else 0
        return 0


class State(GeoArea):
    name = models.CharField(max_length=60)
    long_name = models.CharField(max_length=120)
    country = models.ForeignKey(
        Country, related_name='states', on_delete=models.CASCADE)
    code = models.CharField(max_length=20)
    isocode = models.CharField(max_length=20, blank=True, null=True)
    # set True when is fetching neighbourhood data from openstreet
    is_fetching = models.BooleanField(default=False)
    # set True when is fetching neighbourhood data from openstreet is complete
    fetched = models.BooleanField(default=False)

    @property
    def parent_cities_count(self):
        """Meant to find the number of neighbourhoods for a parent city."""
        return City.objects.filter(state=self, is_parent=True).count()

    def __str__(self):
        return self.name


class CityQuerySet(QuerySet):
    def name_fulltext(self, string):
        """Performs full-text search but only on the city's name"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.annotate(search=SearchVector('name')).filter(
            Q(search=SearchQuery(string)) | Q(name__icontains=string))


class CityManagerQuerySet(CityQuerySet):
    def get_query_set(self):
        return CityQuerySet(self.model, using=self._db)


class City(GeoArea):
    parent_city = models.ForeignKey(
        "self", null=True, blank=True, related_name='cities_parent', on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    name_en = models.CharField(max_length=150, null=True, blank=True)
    country = models.ForeignKey(
        Country, related_name='cities', on_delete=models.CASCADE)
    timezone = models.ForeignKey(
        Timezone, null=True, blank=True, on_delete=models.SET_NULL)
    state = models.ForeignKey(
        State, related_name='cities', on_delete=models.CASCADE)
    verified = models.BooleanField(default=True)
    is_fetching = models.BooleanField(default=False)
    # set True when is fetching neighbourhood data from openstreet
    is_parent = models.BooleanField(default=False)
    # set True when is fetching neighbourhood data from openstreet is complete
    fetched = models.BooleanField(default=False)

    objects = models.Manager.from_queryset(CityManagerQuerySet)()

    def __str__(self):
        return self.name

    class Meta:
        ordering = ('name',)
        verbose_name_plural = 'Cities'

    @property
    def neighbouhood_count(self):
        """Meant to find the number of neighbourhoods for a parent city."""
        return City.objects.filter(parent_city=self).count()

    @property
    def formatted_name(self):
        bits = [self.name]
        if self.state:
            bits.append(self.state.name if self.state.name else "")
        return ", ".join(bits)

    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'name': self.name,
    #         'formattedName': ", ".join([self.name, self.state.name if self.state else ""]),
    #         'components': {
    #             'locality': self.name,
    #             'country': self.country.name if self.country else '',
    #             'administrativeArea': self.state.name if self.state else '',
    #         },
    #         'latitude': self.point.y if self.point else None,
    #         'longitude': self.point.x if self.point else None
    #     }

    # def find_relevant_consumers(self):
    #     """
    #     Finds all user/devices linked to this city either directly (via a DB
    #     relation) or through their geographical location.

    #     Returns:
    #         a (users, devices) tuple, where `users` are instances of
    #         `django.contrib.auth.models.User` and `devices` instances of
    #         `devices.models.Device`.
    #     """
    #     from django.contrib.auth.models import User
    #     from utils import find_relevant_devices

    #     # First find users linked directly
    #     users = User.objects.filter(profile__city=self)

    #     # Find devices around this area
    #     devices = find_relevant_devices(around=self.point)

    #     return (users, devices)

    # @property
    # def subscribed_profiles(self):
    #     "All profiles that have this city marked as home location"
    #     from users.models import Profile
    #     return Profile.objects.filter(city=self)

    # @property
    # def subscribed_devices(self):
    #     "Returns devices that are subscribed to this location"
    #     return self.devices.all()

    # @property
    # def relevant_devices(self):
    #     "All devices that are close to this point"
    #     from utils import find_relevant_devices
    #     return find_relevant_devices(self.point)


class Postcode(SourcedGeoObject):

    class States(CustomEnum):
        Draft = 0
        Active = 1
        Denied = 2

    country = models.ForeignKey(
        Country, related_name='postcodes', on_delete=models.CASCADE)
    code = models.CharField(max_length=20)
    user = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL)
    verified = models.BooleanField(default=True)
    state = models.IntegerField(default=1, choices=States.as_user_friendly())
    cities = models.ManyToManyField(
        City, blank=True, related_name='city_postcodes')

    objects = models.Manager()

    def __str__(self):
        return "%s:%s" % (self.country.code, self.code)

    class Meta:
        unique_together = ('country', 'code')


class Address(SourcedGeoObject):
    unit = models.CharField(max_length=250, null=True, blank=True)
    building_number = models.CharField(max_length=250, null=True, blank=True)
    street1 = models.CharField(max_length=250, null=True, blank=True)
    street2 = models.CharField(max_length=250, null=True, blank=True)
    postcode = models.CharField(max_length=30, null=True, blank=True)
    city = models.ForeignKey(City, related_name='addresses',
                             on_delete=models.SET_NULL, blank=True, null=True)
    contact_number = models.CharField(max_length=20, blank=True, null=True)
    contact_name = models.CharField(max_length=75, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    state_name = models.CharField(max_length=60, null=True, blank=True)
    country_code = models.CharField(max_length=2, null=True, blank=True)

    class Meta:
        verbose_name_plural = 'Addresses'

    def __str__(self):
        return "'%s'in %s (%s)" % (self.street1, self.city, self.postcode)

    @property
    def serialized_data(self):
        return {
            'uid': str(self.uid),
            'building_number': self.building_number,
            'city_uid': str(self.city_id),
            'state': self.state_name,
            'city': self.city.name if self.city else None,
            'point': None,
            'source_uid': self.source_uid,
            'unit': self.unit,
            'street1': self.street1,
            'street2': self.street2,
            'postcode': self.postcode,
            'contact_number': self.contact_number,
            'email': self.email,
            'country_code': self.country_code,
            'contact_name': self.contact_name,
            'source': self.source_id}


class PublicCategory(models.Model):
    """
    Categories to sort the events.
    """
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = 'Public Categories'
        ordering = ('name',)
