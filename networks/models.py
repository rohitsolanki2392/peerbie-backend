import uuid
from functools import reduce
import itertools
# import pytz
# import ast
import json
# import pattern.en
from uuid import UUID
import datetime as dt
from datetime import datetime

# from django.dispatch import receiver
# from uuidfield import UUIDField
from django.utils.translation import ugettext as _

from django.db import models
from django.db.models.signals import post_save      # , pre_delete
from django.conf import settings
from django.db.models import Q, QuerySet    # , Sum
# from django.db.models import QuerySet

from django.contrib.postgres.fields import ArrayField, JSONField
from utils.datastructures import SortedDict
from django.contrib.gis.db import models as gismodels

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from utils.datastructures import CustomEnum
# from api.interfaces import ISerializable
# from cache.mixins import CacheableMixin
from uploads.models import Upload
from utils.cache import cached
# from users.models import Profile
# from users.tasks import create_user_identity_in_mongo
from notifications.models import InAppNotifications, InAppNotificationType
#     UserContentNotification, UserNetworkNotificationSetting
# from search.utils.postgresql import generate_tsquery
# from geo.models import Postcode
from network_settings.models import GROUP_ROLES
from django.contrib.postgres.search import SearchVector, SearchQuery


DS_MEMBER_ID = "000001"
# SERVICES_ORDER = list(Service.objects.all().values_list('slug', flat=True))


def filterable_roles():
    keys = []
    for i in GROUP_ROLES:
        for k in GROUP_ROLES[i]:
            if GROUP_ROLES[i][k]['filterable'] is True:
                keys.append(GROUP_ROLES[i][k]['key'])
    return keys


class LimitExceedError(Exception):
    pass


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class GeoObject(gismodels.Model):
    point = gismodels.PointField(null=True, blank=True)
    objects = models.Manager()

    class Meta:
        abstract = True


class NetworkQuerySet(gismodels.QuerySet):

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        network_ct = ContentType.objects.get_for_model(Network)

        return self.extra(select=SortedDict([
                         ('rel_welcome', 'select uid from generic_welcome where \
                            generic_welcome.content_uid=networks_network.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1')]),
            select_params=(network_ct.pk, user.pk))

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector('name')).filter(
            Q(search=SearchQuery(string)) | Q(about__icontains=string) |
            Q(mission_statement__icontains=string) | Q(name__icontains=string) |
            Q(name_tr__icontains=string) | Q(name_en__icontains=string) |
            Q(validation_value__icontains=string) | Q(website__icontains=string))

    #     """Add SQL to do a full-text lookup on the tsvector fields"""
    #     # If the string is empty, then do nothing
    #     if not string:
    #         return self

    #     bits = generate_tsquery(string)
    #     string = '%' + string + '%'
    #     return self.extra(
    #         tables=['networks_network'],
    #         where=[
    #             "(networks_network.name_tsv @@ to_tsquery('simple', %s) OR\
    #               networks_network.about ilike %s OR\
    #               networks_network.mission_statement ilike %s OR\
    #               networks_network.name ilike %s OR\
    #               networks_network.name_tr ilike %s OR\
    #               networks_network.name_en ilike %s OR\
    #               networks_network.validation_value ilike %s OR\
    #               networks_network.website ilike %s)"
    #         ],
    #         params=[bits, string, string, string, string, string, string, string]
    #     )


class NetworkManagerQuerySet(NetworkQuerySet):
    def get_query_set(self):
        return NetworkQuerySet(self.model, using=self._db)


class Network(GeoObject):

    objects = BaseManager.from_queryset(NetworkManagerQuerySet)()

    class States(CustomEnum):
        Draft = 0
        Active = 1
        Inactive = 2

    class CoverageTypes(CustomEnum):
        Local = 0
        Region = 1
        Country = 2
        Global = 3

    class ApiRequestStates(CustomEnum):
        Open = 0
        Pending = 1
        Denied = 2
        Granted = 3
        Invite_Only = 4

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    admin = models.ForeignKey(User, related_name='network_admin', on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)
    # expires = models.DateTimeField(null=True, blank=True)
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    verified = models.BooleanField(default=False)
    volunteer_network = models.BooleanField(default=False)
    network_type = models.IntegerField(default=0, choices=[(settings.CONFIGURATIONS[i]['value'], i.title())
                                                           for i in settings.CONFIGURATIONS.keys()],
                                       verbose_name='Network Types')
    network_type_other = models.CharField(max_length=60, blank=True)
    website = models.URLField(max_length=200, blank=True)
    logo = models.ForeignKey(Upload, related_name='network_logo', blank=True, null=True, on_delete=models.SET_NULL)
    mission_statement = models.TextField(blank=True)
    about = models.CharField(max_length=150, blank=True)
    coverage = models.IntegerField(default=0, choices=CoverageTypes.as_user_friendly(), verbose_name='Coverage')
    city = models.ForeignKey('geo.City', related_name='city', null=True, blank=True, on_delete=models.SET_NULL)
    geostate = models.ForeignKey('geo.State', related_name='state', null=True, blank=True, on_delete=models.SET_NULL)
    address = models.ForeignKey('geo.Address', related_name='address', null=True, blank=True, on_delete=models.SET_NULL)
    api_request_state = models.IntegerField(default=0, choices=ApiRequestStates.as_user_friendly())
    # aggregates = models.BooleanField(default=False)
    pinned_post = models.OneToOneField('posts.Post', related_name="pinned_post", null=True, blank=True,
                                       on_delete=models.SET_NULL)
    pinned_post_expiration = models.DateTimeField(null=True, blank=True)
    send_weekly_report = models.BooleanField(default=True)
    department = models.ManyToManyField('network_settings.Department', blank=True)
    post_category = models.ManyToManyField('posts.Category', blank=True)
    validation_value = models.CharField(max_length=50, null=True, blank=True)
    role = models.ManyToManyField('network_settings.Role', blank=True)
    service = models.ManyToManyField('network_settings.Service', blank=True, related_name="network_service")
    sub_category = models.IntegerField(default=0, db_column="sub_category_id")
    reward_trigger = models.ManyToManyField('payments.RewardTrigger', related_name='networks', blank=True)
    points_earning = models.BooleanField(default=True)
    sharability = models.BooleanField(default=True, verbose_name='Shareability')
    welcome = models.BooleanField(default=True)
    referability = models.BooleanField(default=True)
    add_member = models.BooleanField(default=True)
    account = models.CharField(max_length=32, null=True, blank=True)
    welcome_duration = models.BigIntegerField(null=True, blank=True, default=30)
    country = models.ForeignKey(
        'geo.Country', related_name='networks_country', null=True, blank=True, on_delete=models.SET_NULL)
    sub_type = models.DecimalField(
        max_digits=10, decimal_places=1, null=True)
    # info_image = models.ForeignKey(Upload, null=True, blank=True)
    locations = models.ManyToManyField('network_settings.Location', blank=True, related_name="networks_locations")
    static_locations = models.BooleanField(default=False)
    list_locations = models.BooleanField(default=False)
    list_votes = models.BooleanField(default=False)
    title = models.CharField(max_length=100, null=True, blank=True)
    availability_choices = models.ManyToManyField('network_settings.AvailabilityChoice', blank=True,
                                                  related_name="networks_status")

    # Managed app settings
    contributor = models.ForeignKey('network_settings.Contributor', related_name='network_contributor',
                                    blank=True, null=True, on_delete=models.SET_NULL)
    app_logo = models.ForeignKey(Upload, related_name='app_logo', blank=True, null=True, on_delete=models.SET_NULL)
    splash_page = models.ForeignKey(
        Upload, related_name='app_splash_page', blank=True, null=True, on_delete=models.SET_NULL)
    ios_app_url = models.CharField(max_length=500, blank=True, null=True)
    and_app_url = models.CharField(max_length=500, blank=True, null=True)
    ios_app_id = models.CharField(max_length=500, blank=True, null=True)
    and_app_id = models.CharField(max_length=500, blank=True, null=True)
    ios_package_name = models.CharField(max_length=500, blank=True, null=True)
    and_package_name = models.CharField(max_length=500, blank=True, null=True)
    location_categories = models.ManyToManyField('network_settings.LocationCategory', blank=True,
                                                 related_name="networks_location_categories")
    subscriptions = models.ManyToManyField('network_settings.SubscriptionTemplate', blank=True,
                                           related_name="networks_membership_levels")
    post_category_title = models.BooleanField(default=False)
    issue_products = models.ManyToManyField('issues.Product', blank=True)

    timezone = models.CharField(max_length=20, null=True, blank=True)
    reminder_settings = JSONField()

    def __str__(self):
        return self.name

    @property
    def default_reminder_settings(self):
        return {
            "week_start": "Monday",
            "month_start": "1",
            "this_week": "Till Next Monday",
            "work_week": "Monday-Friday",
            "work_day_starts": "7 AM",
            "work_day_ends": "6 PM"
        }

    # class Meta:
    #     verbose_name = 'Network'

    # @models.permalink
    # def get_api_uri(self):
    #     return ('networks-detail', (), {'network_uid': self.uid})

    @property
    def formatted_name(self):
        if self.network_type == 3 and self.city:
            return '%s (%s)' % (self.city.name, self.name)
        return self.name

    # @property
    # def get_network_type(self):
    #     return [i for i in settings.CONFIGURATIONS if settings.CONFIGURATIONS[i]['value'] == self.network_type][0]

    # @property
    # def get_sub_type(self):
    #     sub_type = None
    #     if self.sub_type:
    #         network_type = settings.CONFIGURATIONS[[i for i in settings.CONFIGURATIONS if
    #                                               settings.CONFIGURATIONS[i]['value'] == self.network_type][0]]
    #         sub_type = [i for i in network_type['sub_type'] if
    #                     network_type['sub_type'][i]['value'] == str(self.sub_type)][0]
    #     return sub_type

    @property
    def availability_status_choices(self):
        return self.availability_choices.all().values_list('name', flat=True)

    # @property
    # # @cached
    # def simplified(self):
    #     """Creates a simplified version of the Network we can
    #     easily push to the search index, etc.
    #     """
    #     # from network_settings.models import Contributor
    #     simple = {
    #         'uid': self.uid,
    #         'name': self.formatted_name,
    #         'email': self.admin.email,
    #         'logo': self.safe_logo,
    #         'websiteUrl': self.website,
    #         'networkType': self.network_type,
    #         # 'activeDealCount': self.get_active_offers().count(),
    #         # 'activeEventCount': None,
    #         'missionStatement': self.mission_statement,
    #         'cityName': self.city.name if self.city else None,
    #         'stateName': self.geostate.name if self.geostate else None,
    #         'coverage': self.coverage,
    #         'latitude': self.safe_latitude,
    #         'longitude': self.safe_longitude,
    #         'about': self.about,
    #         'address': self.address.simplified if self.address else None,
    #         'networkTypeOther': self.network_type_other,
    #         'activeMembersCount': self.member_networks.filter(state=Member.States.Active.value).count(),
    #         'activeBusinessCount': None,
    #         'activeShopCount': None,
    #         'myRelations': {'state': -1},
    #         # 'apiRequestState': self.api_request_state,
    #         # 'aggregates': self.aggregates,
    #         'deniedAccountsCount': None,
    #         'deniedMembersCount': self.member_networks.filter(state=Member.States.Denied).count(),
    #         'author': {
    #             'firstName': self.admin.first_name,
    #             'lastName': self.admin.last_name},
    #         'state': self.state,
    #         'shareability': self.sharability,
    #         'welcome': self.welcome,
    #         'referability': self.referability,
    #         'addMember': self.add_member,
    #         'pointsEarning': self.points_earning,
    #         'staticLocations': self.static_locations,
    #         'listLocations': self.list_locations,
    #         'title': self.title,
    #         'listVotes': self.list_votes,
    #         'country': self.country.summarized if self.country else None,

    #         'and_app_url': self.and_app_url,
    #         'ios_app_url': self.ios_app_url,
    #         'ios_app_id': self.ios_app_id,
    #         'and_app_url': self.and_app_url,
    #         'inviteOnly': self.api_request_state == self.ApiRequestStates.Invite_Only,
    #     }
    #     return simple

    # @property
    # @cached
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'inviteOnly': self.api_request_state == self.ApiRequestStates.Invite_Only,
    #         'state': self.state,
    #         'name': self.formatted_name,
    #         'email': self.admin.email,
    #         'logo': self.safe_logo,
    #         'networkType': self.network_type,
    #         'cityName': self.city.name if self.city else None,
    #         'latitude': self.safe_latitude,
    #         'longitude': self.safe_longitude,
    #         'about': self.about,
    #         'activeMembersCount': self.member_networks.filter(state=Member.States.Active.value).count(),
    #         'myRelations': {'state': -1},
    #         # 'aggregates': self.aggregates,
    #         'shareability': self.sharability,
    #         'staticLocations': self.static_locations,
    #         'listLocations': self.list_locations,
    #         'title': self.title,
    #         'and_app_url': self.and_app_url,
    #         'ios_app_url': self.ios_app_url,
    #         'validationValue': self.validation_value,
    #         'SubscriptionTemplates': [level.summarized for level in self.subscriptions.all()]
    #     }

    @property
    def safe_logo(self):
        """Retrieves the logo for this store, the account or None"""
        if self.logo:
            return self.logo.serialized_data
        else:
            return None

    # @property
    # def get_logo_url(self):
    #     media_url = settings.MEDIA_URL
    #     try:
    #         logo = self.safe_logo['thumbnails']['112']
    #     except:
    #         if self.network_type == 0:
    #             logo = media_url + 'media/school.jpeg'
    #         elif self.network_type == 1:
    #             logo = media_url + 'media/university.jpeg'
    #         elif self.network_type == 2:
    #             logo = media_url + 'media/community.jpeg'
    #         elif self.network_type == 3:
    #             logo = media_url + 'media/neighborhood.jpeg'
    #         elif self.network_type == 4:
    #             logo = media_url + 'media/membership.jpeg'
    #         elif self.network_type == 5:
    #             logo = media_url + 'media/work.jpeg'
    #     return logo

    # @property
    # def safe_longitude(self):
    #     """Retrieves the logo for this store, the account or None"""
    #     if self.point:
    #         return self.point.x
    #     else:
    #         return None

    # @property
    # def safe_latitude(self):
    #     """Retrieves the logo for this store, the account or None"""
    #     if self.point:
    #         return self.point.y
    #     else:
    #         return None

    # def get_cache_associated_values(self):
    #     return [self.name, self.state, self.mission_statement]

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and
    #                   getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     if self.network_type == settings.CONFIGURATIONS.get('neighborhood')['value']:
    #         postcode = Postcode.objects.filter(code=self.name, country=self.country).first()
    #         if postcode and postcode.cities.all().first():
    #             self.city = postcode.cities.all().first()
    #             self.geostate = self.city.state
    #     super(Network, self).save(*args, **kwargs)
    #     self.delete_from_cache()

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Network, self).delete(*args, **kwargs)

    # def activate(self):
    #     self.state = self.States.Active
    #     self.save()

    # @property
    # def simplified_for_detail(self):
    #     annotated = self.simplified
    #     annotated['validationValue'] = self.validation_value
    #     annotated['roles'] = []
    #     from network_settings.models import Role
    #     for role in self.role.filter(type=Role.RoleTypes.MEMBER):
    #         annotated['roles'].append({
    #             'slug': role.slug,
    #             'name': role.name,
    #             'validationMethod': role.validation_method,
    #         })

    #     return annotated

    # def summarized_for_user(self, user=None, add_membership=False, member_role=True):
    #     from generic.models import Flag
    #     from network_settings.models import NetworkRole

    #     annotated = self.simplified_for_detail
    #     annotated['myRelations']['state'] = Member.objects.filter(network=self, user=user)[0].state \
    #         if Member.objects.filter(network=self, user=user).exists() else -1
    #     annotated['myRelations']['flagged'] = Flag.objects.filter(content_uid=self.uid, user=user)[0].uid \
    #         if Flag.objects.filter(content_uid=self.uid, user=user).exists() else None

    #     if add_membership:
    #         annotated['membership'] = None
    #         if user and user.network_member.filter(network=self).exists():
    #             annotated['membership'] = user.network_member.filter(network=self)[0].simplified_for_network
    #     if member_role:
    #         if user and user.network_member.filter(network=self).exists():
    #             member = user.network_member.filter(network=self)[0]
    #             if 'membership' not in annotated:
    #                 annotated['membership'] = {'memberType': member.member_type}
    #             if member.member_role:
    #                 annotated['membership']['memberRole'] = member.member_role.summarized
    #                 response = member.member_role.role.summarized_for_user(user, member)
    #                 annotated['membership']['memberRole'].update(response)
    #                 if NetworkRole.objects.filter(network=self, role=member.member_role.role).exists():
    #                     cr = NetworkRole.objects.filter(network=self, role=member.member_role.role)[0]
    #                     services = [{'name': i.name, 'slug': i.slug} for i in cr.service.all() if
    #                                 i in self.service.all()]
    #                     annotated['services'] = services

    #             annotated['muted'] = UserNetworkNotificationSetting.objects.filter(
    #                 user=user, network=self)[0].uid \
    #                 if UserNetworkNotificationSetting.objects.filter(
    #                     user=user, network=self).exists() else None

    #     return annotated

    # def simplified_for_user(self, user):
    #     return self.summarized_for_user(user)

    # def summarized_details_for_user(self, user=None, add_membership=False, member_role=True, point=None):
    #     from network_settings.models import NetworkRole, Role

    #     annotated = self.summarized
    #     annotated['availabilityStatusChoices'] = self.availability_status_choices
    #     annotated['roles'] = []

    #     for role in self.role.filter(type=Role.RoleTypes.MEMBER):
    #         annotated['roles'].append({
    #             'slug': role.slug,
    #             'name': role.name,
    #             'validationMethod': role.validation_method,
    #         })
    #     if add_membership:
    #         annotated['membership'] = None
    #         if user and user.network_member.filter(network=self).exists():
    #             annotated['membership'] = user.network_member.filter(network=self)[0].simplified_for_network
    #     if member_role:
    #         if user and user.network_member.filter(network=self).exists():
    #             member = user.network_member.filter(network=self)[0]
    #             annotated['membership'] = {'uid': str(member.uid), 'state': member.state,
    #                                        'memberType': member.member_type}
    #             if member.member_role:
    #                 annotated['membership']['memberRole'] = member.member_role.summarized
    #                 response = member.role.summarized_for_user(user, member)
    #                 annotated['membership']['memberRole'].update(response)
    #                 if NetworkRole.objects.filter(network=self, role=member.member_role.role).exists():
    #                     cr = NetworkRole.objects.filter(network=self, role=member.member_role.role)[0]
    #                     services = [{'name': i.name, 'slug': i.slug}
    #                                 for i in cr.service.all() if i in self.service.all()]
    #                     annotated['services'] = services
    #             annotated['muted'] = UserNetworkNotificationSetting.objects.filter(
    #                 user=user, network=self)[0].uid \
    #                 if UserNetworkNotificationSetting.objects.filter(
    #                     user=user, network=self).exists() else None
    #     annotated['iosAppUrl'] = self.ios_app_url
    #     annotated['androidAppUrl'] = self.and_app_url
    #     annotated['iosAppId'] = self.ios_app_id
    #     annotated['androidAppId'] = self.and_app_id
    #     annotated['iosPackageName'] = self.ios_package_name
    #     annotated['androidPackageName'] = self.and_package_name
    #     annotated['pendingMembershipCount'] = Member.objects.filter(
    #         network=self, state=Member.States.Pending).count()
    #     return annotated

    # def summarized_for_contributor(self, user, add_membership=False):
    #     # from network_settings.models import Contributor
    #     annotated = self.simplified_for_detail
    #     annotated['state'] = self.state
    #     annotated['myRelations']['state'] = None
    #     if add_membership:
    #         annotated['membership'] = None
    #         annotated['membership'] = None
    #     return annotated

    # def summarized_for_admin(self, user):
    #     # from network_settings.models import Contributor
    #     summarized = self.simplified_for_detail
    #     summarized['engagementMessageCount'] = self.get_engagement_message_count_network()
    #     summarized_for_user = self.summarized_for_user(user)
    #     summarized_for_contributor = self.summarized_for_contributor(user)
    #     summarized['pendingMembersCount'] = self.member_networks.filter(state=Member.States.Pending).count(),
    #     summarized['pendingBusinessCount'] = 0  # None
    #     try:
    #         profile = Profile.objects.get(user=self.admin)
    #         author_info = profile.summarized
    #         member = Member.objects.filter(user=self.admin, network=self).first()
    #         if member:
    #             author_info['formattedRole'] = member.formatted_role
    #             author_info['memberId'] = member.uid
    #             author_info['primaryRole'] = member.primary_role
    #     except:
    #         author_info = None

    #     summarized['author'] = author_info
    #     summarized['pendingMembersCount'] = summarized['pendingMembersCount'][0]
    #     # summarized['pendingBusinessCount'] = summarized['pendingBusinessCount'][0]
    #     summarized['newDealCount'] = self.get_new_offers().count()
    #     summarized_for_user['sendWeeklyReport'] = self.send_weekly_report
    #     # summarized['pinnedPostExpiration'] = self.pinned_post_expiration
    #     return dict(summarized.items() + summarized_for_user.items() + summarized_for_contributor.items())

    # def get_engagement_message_count_user(self):
    #     queryset = InAppNotifications.objects.filter(network=self)
    #     return queryset.count()

    # def get_engagement_message_count_network(self):
    #     queryset = InAppNotifications.objects.filter(network=self)
    #     return queryset.count()

    # def get_distance_of_network(self, location):
    #     """Return the distance between network and user."""
    #     if self.point and location:
    #         from geo.geo_utils import find_distance_between_points
    #         return find_distance_between_points(location.y, location.x, self.point.y, self.point.x)
    #     return None

    # def create_inappnotifications(self, inappnotification_type, user=None):
    #     msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self,
    #                              user=user, network=self)
    #     msg.save()


class MemberQueryset(gismodels.QuerySet):

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        member_ct = ContentType.objects.get_for_model(Member)

        return self.extra(select=SortedDict([
                         ('rel_welcome', 'select uid from generic_welcome where \
                            generic_welcome.content_uid=networks_member.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1'),
                         ('rel_flagged', 'select uid from generic_flag where \
                            generic_flag.content_uid=networks_member.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1')]),
            select_params=(member_ct.pk, user.pk, member_ct.pk, user.pk))

    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.filter(Q(role_details__icontains=string) |
                           Q(formatted_role__icontains=string) |
                           Q(user__username__iexact=string) |
                           Q(user__first_name__iexact=string) |
                           Q(user__last_name__iexact=string))

        # # bits = generate_tsquery(string)
        # return self.extra(
        #     tables=['"auth_user" AS "atu"'],
        #     where=[
        #         'atu.id = networks_member.user_id',
        #         "((UPPER(atu.username) LIKE %s OR\
        #         UPPER(atu.first_name) LIKE %s OR\
        #         UPPER(atu.last_name) LIKE %s OR\
        #         networks_member.role_details ilike %s OR\
        #         networks_member.formatted_role ilike %s OR\
        #         UPPER(atu.email) LIKE %s ))"
        #     ],
        #     params=[string.upper(), "%" + string.upper() + "%", "%" + string.upper() + "%",
        #             '%' + string + '%', '%' + string + '%', "%" + string.upper() + "%"]
        # )

    def textsearch(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.filter(Q(role_details__icontains=string) | Q(formatted_role__icontains=string) |
                           Q(network__name__exact=string) | Q(network__about__exact=string) |
                           Q(netwrk__mission_statement__exact=string) | Q(member_id=string))

        # return self.extra(
        #     tables=['networks_network'],
        #     where=[
        #         'networks_network.uid = networks_member.network_id',
        #         "((UPPER(networks_member.member_id) = %s OR \
        #         UPPER(networks_network.name) LIKE %s OR\
        #         UPPER(networks_network.about) LIKE %s OR\
        #         UPPER(networks_network.mission_statement) LIKE %s OR\
        #         UPPER(networks_member.role_details) LIKE %s OR\
        #         UPPER(networks_member.formatted_role) LIKE %s))"
        #     ],
        #     params=[string.upper(), "%" + string.upper() + "%",
        #             "%" + string.upper() + "%",
        #             "%" + string.upper() + "%",
        #             "%" + string.upper() + "%",
        #             "%" + string.upper() + "%"]
        # )

    def weighted_by_state(self):
        """Add weights to the query and sort by them"""
        return self.extra(
            select=SortedDict([(
                'weight_state', 'case when networks_member.state=%d then 1.0 when \
                        networks_member.state=%d then 2.0 when networks_member.state=%d \
                        then 3.0 else 4.0 end' % (Member.States.Expired.value,
                                                  Member.States.Active.value,
                                                  Member.States.Pending.value)),
                               ]),
        )


class Member(models.Model):

    objects = BaseManager.from_queryset(MemberQueryset)()

    __original_state = None

    class States(CustomEnum):
        Pending = 0
        Active = 1
        Denied = 2
        Expired = 3

    class Types(CustomEnum):
        Normal = 0
        Admin = 1
        Lead = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    network = models.ForeignKey(Network, related_name='member_network', on_delete=models.CASCADE)
    user = models.ForeignKey(User, related_name='network_member', on_delete=models.CASCADE)
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    expires = models.DateTimeField(null=True, blank=True)
    referred_by_content_type = models.ForeignKey(ContentType, blank=True, null=True, on_delete=models.CASCADE)
    referred_by_id = models.CharField(max_length=32, null=True, blank=True)
    referred_object = GenericForeignKey('referred_by_content_type', 'referred_by_id')
    referred_by_member = models.CharField(max_length=32, null=True, blank=True)
    primary_role = models.CharField(max_length=250, null=True, blank=True)
    role_details = JSONField()
    joined = models.DateTimeField(default=datetime.utcnow)
    # member_info = models.TextField(null=True, blank=True)
    # primary_role = models.TextField(null=True, blank=True)
    member_role = models.ForeignKey('network_settings.MemberRole',
                                    related_name='member_role', null=True, blank=True, on_delete=models.SET_NULL)
    validated = models.BooleanField(default=False, blank=True, null=True)
    # lead = models.BooleanField(default=False)
    verification_code = models.CharField(max_length=8, null=True, blank=True)
    verification_expires = models.DateTimeField(null=True, blank=True)
    formatted_role = models.TextField(null=True, blank=True)
    bio_line = models.TextField(null=True, blank=True)
    availability_status = models.TextField(null=True, blank=True, default=_('Available'))
    last_seen = models.DateTimeField(blank=True, null=True)
    posts_last_seen = models.DateTimeField(blank=True, null=True)
    verification_email = models.EmailField(blank=True, null=True)
    type = models.IntegerField(default=0, choices=Types.as_user_friendly())
    visibility = models.BooleanField(default=True)
    profession = models.CharField(max_length=100, null=True, blank=True)
    current_location = models.ForeignKey('users.UserAddress', related_name='member_current_address',
                                         null=True, blank=True, on_delete=models.SET_NULL)
    hometown_location = models.ForeignKey('users.UserAddress', related_name='member_home_location',
                                          null=True, blank=True, on_delete=models.SET_NULL)
    folder = models.ForeignKey(
        'folders.Folder', related_name='favorite', null=True, blank=True, on_delete=models.SET_NULL)
    responsibility = models.CharField(max_length=250, null=True, blank=True)
    volunteer_network = models.ForeignKey(
        Network, related_name='volunteer_networks', null=True, blank=True, on_delete=models.SET_NULL)
    city = models.ForeignKey('geo.City', null=True, blank=True, on_delete=models.SET_NULL)
    membership_level = models.ForeignKey(
        'network_settings.SubscriptionTemplate', related_name="subscription",
        null=True, blank=True, on_delete=models.SET_NULL)

    todolist = models.ForeignKey('folders.Folder', null=True, blank=True, on_delete=models.SET_NULL)

    @property
    def my_relations(self):
        return {'flagged': getattr(self, 'rel_flagged', None)}

    @property
    def current_city(self):
        try:
            city = self.current_location.address.city.name
        except:
            city = None
        return city

    @property
    def volunteer_network_name(self):
        return self.volunteer_network.name if self.volunteer_network else None

    @property
    def current_street(self):
        try:
            street_1 = self.current_location.address.street1
        except:
            street_1 = None
        return street_1

    @property
    def address_building_number(self):
        try:
            building_number = self.current_location.address.building_number
        except:
            building_number = None
        return building_number

    @property
    def address_unit(self):
        try:
            unit = self.current_location.address.unit
        except:
            unit = None
        return unit

    @property
    def home_city(self):
        try:
            city = self.hometown_location.address.city.name
        except:
            city = None
        return city

    @property
    def post_uid(self):
        from posts.models import Post
        if Post.objects.filter(
                postattachment__member=self, welcome_post=True).exists():
            return Post.objects.filter(
                postattachment__member=self, welcome_post=True).first().uid

        return None

    @property
    def current_city_start(self):
        try:
            start = self.current_location.start
        except:
            start = None
        return start

    @property
    def city_name(self):
        return self.city.name if self.city else None

    @property
    def contact_work_email(self):
        return self.user.profile.contact.work_email

    # def __init__(self, *args, **kwargs):
    #     super(Member, self).__init__(*args, **kwargs)
    #     self.__original_state = self.state

    @property
    def activity_notification_count(self):
        return self.user.messages.filter(
            network=self.network, state=InAppNotifications.States.UNREAD.value,
            created__gt=self.last_seen or self.joined).exclude(
            inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value).count()

    @property
    def account_notification_count(self):
        return self.user.profile.get_content_account_inappnotifications(
            network=self.network).filter(
            created__gt=self.last_seen or self.joined,
            state=InAppNotifications.States.UNREAD.value).count(),

    @property
    def name(self):
        user_name = self.user.first_name if self.user.first_name else self.user.last_name
        if not user_name:
            user_name = self.user.profile.get_full_name
        return user_name

    @property
    def get_network_details(self):
        return {
            'uid': self.network.uid,
            'name': self.network.formatted_name,
            'logo': self.network.safe_logo,
            'networkType': self.network.network_type,
            'subType': str(self.network.sub_type) if self.network.sub_type else None,
            'and_app_url': self.network.and_app_url,
            'ios_app_url': self.network.ios_app_url,
            'inviteOnly': self.network.api_request_state == Network.ApiRequestStates.Invite_Only.value,
            'validationValue': self.network.validation_value
        }

    # @property
    # def points(self):
    #     return 0
    #     from payments.models import Reward
    #     result = Reward.objects.filter(user=self.user, context_uid=self.network.uid).aggregate(Sum('point'))
    #     points = result['point__sum']
    #     if points:
    #         return int(points)
    #     else:
    #         return 0

    # @property
    # def month_points(self):
    #     return 0
    #     from payments.models import Reward
    #     month_start = datetime.combine(datetime.today().replace(day=1), time(0, 0, 0))
    #     result = Reward.objects.filter(user=self.user, context_uid=self.network.uid,
    #                                    created__gte=month_start).aggregate(Sum('point'))
    #     points = result['point__sum']
    #     if points:
    #         return int(points)
    #     else:
    #         return 0

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['network', 'user'], name='user_network_pairs')
        ]

    def __str__(self):
        return "%s at %s" % (self.user.username, self.network.formatted_name)

    # @models.permalink
    # def get_api_uri(self):
    #     return ('members-detail', (), {'member_uid': self.uid})

    # def activate(self):
    #     self.state = self.States.Active
    #     self.joined = datetime.utcnow()
    #     self.save()

    # def deactivate(self):
    #     from users.models import NetworkLeave
    #     cirlce_leave = NetworkLeave(
    #         network=self.network, user=self.user, joined=self.joined, left=datetime.utcnow())
    #     cirlce_leave.save()
    #     self.delete()

    # @property
    # @cached
    # def role(self):
    #     return self.member_role.role if (self.member_role and self.member_role.role) else None

    # @property
    # @cached
    # def get_formatted_role(self):
    #     return self.role.summarized_for_user(self.user, self)['formattedRole'] if self.role else None

    # @property
    # @cached
    # def get_primary_role(self):
    #     return self.role.summarized_for_user(self.user, self)['primaryRole'] if self.role else None

    @property
    def member_type(self):
        mtype = self.Types.to_slug(self.type)
        if self.network.admin == self.user:
            mtype = 'admin'
        return mtype

    # @property
    # @cached
    # def summarized_with_image_list_view_basic(self):
    #     # select default price
    #     name = self.user.profile.get_full_name
    #     annotated = {
    #         'uid': self.uid,
    #         'username': self.user.username,
    #         'name': name,
    #         'userId': self.user.id,
    #         'firstName': self.user.first_name,
    #         'lastName': self.user.last_name,
    #         'images': [self.user.profile.get_recent_author_image],
    #         'formattedRole': self.formatted_role,
    #     }
    #     return annotated

    # @property
    # # @cached
    # def simplified(self):
    #     """Creates a simplified version of the Member we can
    #     easily push to the search index, etc.
    #     """

    #     simple = {
    #         'uid': self.uid,
    #         'expires': self.expires,
    #         'joined': self.joined,
    #         'state': self.state,
    #         # 'lead': self.lead,
    #         'validated': self.validated,
    #         'memberRole': self.member_role.summarized if self.member_role else None,
    #         'formattedRole': self.formatted_role,
    #         'totalReward': self.points,
    #         'monthReward': self.month_points,
    #         'availabilityStatus': self.availability_status,
    #         'availabilityStatusChoices': self.network.availability_status_choices,
    #         'bioLine': self.bio_line,
    #         'postsLastSeen': self.posts_last_seen,
    #         'memberType': self.member_type,
    #         'visibility': self.visibility,
    #         'favoriteId': self.folder_id,
    #     }

    #     try:
    #         profile = Profile.objects.get(user=self.user)
    #         author_info = profile.summarized
    #         author_info['formattedRole'] = self.formatted_role
    #         author_info['primaryRole'] = self.primary_role
    #         author_info['memberId'] = self.uid
    #         if self.user.first_name:
    #             name = self.user.first_name + " " + self.user.last_name
    #             author_info['name'] = name.strip()
    #         author_info['locations'] = {
    #             'primary': profile.city.summarized() if profile.city else None
    #         }
    #         author_info['images'] = [image.simplified for image in profile.images.all()]
    #         author_info['firstName'] = self.user.first_name
    #         author_info['lastName'] = self.user.last_name
    #     except:
    #         author_info = None
    #     simple['user'] = author_info
    #     return simple

    # @property
    # def summarized(self):
    #     summarized = self.simplified
    #     # summarized['memberInfo'] = self.member_info
    #     # summarized['deniedReason'] = self.denied_reason
    #     summarized['verificationEmail'] = self.verification_email
    #     return summarized

    # @property
    # def summarized_for_network_admin(self):
    #     summarized = self.summarized
    #     if summarized['user']:
    #         summarized['user']['firstName'] = self.user.first_name
    #         summarized['user']['lastName'] = self.user.last_name
    #     return summarized

    # @property
    # def summarized_for_member(self):
    #     summarized = self.summarized_for_network_admin
    #     if summarized['user']:
    #         summarized['user'].pop('verified')
    #         summarized['user'].pop('locations')
    #     return summarized

    # @property
    # def summarized_for_admin(self):
    #     summarized = self.summarized
    #     return summarized

    # def summarized_for_list_view(self, user):
    #     summarized = {
    #         'uid': self.uid,
    #         'state': self.state,
    #         'memberRole': self.member_role.summarized if self.member_role else None,
    #         'formattedRole': self.formatted_role,
    #         'availabilityStatus': self.availability_status,
    #         'availabilityStatusChoices': self.network.availability_status_choices,
    #         'bioLine': self.bio_line,
    #         'memberType': self.member_type,
    #         'favoriteId': self.folder_id,
    #     }

    #     try:
    #         profile = Profile.objects.get(user=self.user)
    #         author_info = profile.summarized_with_image_list_view
    #         # author_info['formattedRole'] = self.formatted_role
    #         # author_info['primaryRole'] = self.primary_role
    #         # author_info['memberId'] = self.uid
    #     except:
    #         author_info = None
    #     summarized['user'] = author_info
    #     # summarized['deniedReason'] = self.denied_reason
    #     summarized['myRelations'] = {'flagged': getattr(self, 'rel_flagged', None)}
    #     return summarized

    # def summarized_for_user(self, user, member_role=True):
    #     from network_settings.models import NetworkRole

    #     annotated = self.summarized
    #     annotated['network'] = self.network.summarized_details_for_user(user, member_role=member_role)
    #     annotated['network']['myRelations']['state'] = Member.objects.filter(
    #         network=self.network, user=user)[0].state \
    #         if Member.objects.filter(network=self.network, user=user).exists() else -1
    #     annotated['validationMethod'] = self.member_role.role.validation_method\
    #         if (self.member_role and self.member_role.role) else None
    #     annotated['services'] = []
    #     if self.member_role:
    #         for network_role in NetworkRole.objects.filter(role=self.member_role.role):
    #             services = [i.slug for i in network_role.service.all() if i in self.network.service.all()]
    #             services.sort(key=lambda x: SERVICES_ORDER.index(x))
    #             annotated['services'].extend(services)
    #     if self.role_details:
    #         annotated['roleInfo'] = self.role_info
    #     if annotated['memberRole'] and self.member_role:
    #         annotated['memberRole']['fields'] = self.member_role.role.summarized_for_user(user, self)['fields']
    #         annotated['memberRole']['formattedRole'] = self.formatted_role
    #     annotated['myRelations'] = {'flagged': getattr(self, 'rel_flagged', None)}
    #     return annotated

    # def simplified_for_user(self, user):
    #     return self.summarized_for_user(user)

    # @property
    # def role_info(self):
    #     if self.role_details:
    #         info = set(json.loads(self.role_details).values())
    #         if None in info:
    #             info.remove(None)
    #         return ",".join(str(info))
    #     return None

    # @property
    # @cached
    # def simplified_for_network(self):
    #     """Creates a simplified version of the Member we can
    #     easily push to the search index, etc.
    #     """
    #     simple = {
    #         'uid': self.uid,
    #         'expires': self.expires,
    #         # 'SubscriptionTemplate': self.member_level,
    #         'joined': self.joined,
    #         'state': self.state,
    #         'memberType': self.member_type,
    #         'favoriteId': self.folder_id,
    #     }
    #     return simple

    # @property
    # @cached
    # def summarized_for_userdetails(self):
    #     from network_settings.models import Role
    #     role_slug = None
    #     role = json.loads(self.role_details).get('role') if self.role_details else None
    #     if role and Role.objects.filter(slug=role).first():
    #         role = Role.objects.filter(slug=role).values('name', 'slug')[0]
    #         role_slug = role['slug']
    #         role = role['name']
    #     simple = {
    #         'uid': self.uid,
    #         'state': self.state,
    #         'role': role,
    #         'roleSlug': role_slug,
    #         'memberType': self.member_type,
    #         'visibility': self.visibility,
    #         'favoriteId': self.folder_id,
    #         'activityNotificationCount': self.user.messages.filter(
    #             network=self.network, state=InAppNotifications.States.UNREAD,
    #             created__gt=self.last_seen or self.joined).exclude(
    #             inappnotification_type__type=InAppNotificationType.Types.ACCOUNT).count(),
    #         'accountNotificationCount': self.user.profile.get_content_account_inappnotifications(
    #             network=self.network).filter(
    #             created__gt=self.last_seen or self.joined,
    #             state=InAppNotifications.States.UNREAD).count(),
    #         'network': {
    #             'uid': self.network.uid,
    #             'name': self.network.formatted_name,
    #             'logo': self.network.safe_logo,
    #             'networkType': self.network.network_type,
    #             'subType': str(self.network.sub_type) if self.network.sub_type else None,
    #             'and_app_url': self.network.and_app_url,
    #             'ios_app_url': self.network.ios_app_url,
    #             'inviteOnly': self.network.api_request_state == Network.ApiRequestStates.Invite_Only,
    #             'validationValue': self.network.validation_value
    #         },
    #         'bioLine': self.bio_line,
    #         'availabilityStatus': self.availability_status,
    #         'validationMethod': self.member_role.role.validation_method
    #         if (self.member_role and self.member_role.role) else None,
    #     }
    #     return simple

    # def get_cache_associated_values(self):
    #     return [self.state, self.joined]

    # def create_inappnotifications(self, inappnotification_type, user=None, send_notification_flag=False, post=None):
    #     msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self,
    #                              user=user, network=self.network)
    #     if post:
    #         msg.content_privacy = post.content_privacy
    #         msg.custom_privacy = post.custom_privacy
    #     msg.save()

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and
    #                   getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Member, self).save(*args, **kwargs)
    #     self.__original_state = self.state
    #     self.delete_from_cache()
    #     create_user_identity_in_mongo.delay(self.user, insert=False)

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(Member, self).delete(*args, **kwargs)

    @property
    def content_privacy_conditions(self):
        values = []
        if self.role_details:
            for i in range(len(self.role_details)):
                for j in map(dict, itertools.combinations(self.role_details.items(), i + 1)):
                    values.append(j)

        if self.membership_level:
            values.append({"membership_level": "%s"} % str(self.membership_level.uid))
            values.append({"renewalStatus": "%s"}
                          % str(self.membership_level.RenewalFreequencies.to_slug(
                                self.membership_level.renewal_freequency)))
        if self.member_transaction.first():
            transaction = self.member_transaction.first()
            values.append({"status": "%s"} % str(transaction.MembershipStatus.to_slug(transaction.status)))
            values.append({"trialPeriod": "%s"} % str(transaction.TrialChoices.to_slug(transaction.on_trial)))
        if values:
            query = reduce(lambda q, value: q | Q(content_privacy=value), values, Q())
            return query
        return None

    # @property
    # def set_notification_controls(self):
    #     if self.role.slug in ['employee', 'high_school_student', 'candidate',
    #                           'volunteer']:
    #         setting = UserNetworkNotificationSetting(
    #             network=self.network, user=self.user,
    #             notification_type=UserNetworkNotificationSetting.NotificationType.ALL,
    #             mute_period=UserNetworkNotificationSetting.MutePeriod.ALL_THE_TIME)
    #         setting.save()
    #     elif self.role.slug in ['student', 'high_school_alumni', 'alumni',
    #                             'school_faculty', 'faculty', 'graduate',
    #                             'immigrant', 'parent', 'resident']:
    #         setting = UserNetworkNotificationSetting(
    #             network=self.network, user=self.user,
    #             notification_type=UserNetworkNotificationSetting.NotificationType.ONLY_ME,
    #             mute_period=UserNetworkNotificationSetting.MutePeriod.ALL_THE_TIME)
    #         setting.save()


class ChannelQuerySet(QuerySet):
    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.annotate(search=SearchVector('name', 'description')).filter(
            Q(search=SearchQuery(string)) |
            Q(description__icontains=string) | Q(name__icontains=string))


class ChannelManagerQuerySet(ChannelQuerySet):
    def get_query_set(self):
        return ChannelQuerySet(self.model, using=self._db)


class Channel(models.Model):

    objects = BaseManager.from_queryset(ChannelQuerySet)()

    class AccessTypes(CustomEnum):
        Open = 0
        Closed = 1
        Hidden = 2
        Secret = 3
        External = 4

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    network = models.ForeignKey(Network, related_name='networks', on_delete=models.CASCADE)
    moderator = models.ForeignKey(User, related_name='channel_moderator', on_delete=models.CASCADE)
    access = models.IntegerField(default=0, choices=AccessTypes.as_user_friendly())
    created = models.DateTimeField(auto_now_add=True)
    logo = models.ForeignKey(Upload, related_name='channel_logo', blank=True, null=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    share_url = models.URLField(max_length=255, blank=True, null=True)

    def __str__(self):
        return self.name

    @property
    def member_count(self):
        return ChannelMember.objects.filter(
            channel=self, state=ChannelMember.States.Active.value).count()

    def get_memberships(self, user):
        return ChannelMember.objects.filter(member__user=user, channel=self)

    @property
    def post_count(self):
        from posts.models import Post
        return Post.objects.filter(channel=self).count()

    @property
    def request_count(self):
        return ChannelMember.objects.filter(
                channel=self,
                state=ChannelMember.States.Requested.value).count()

    @property
    def user_ids(self):
        return self.channel_member.filter(
                state=ChannelMember.States.Active.value).values_list('member__user__username', flat=True),

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and
    #                   getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Channel, self).save(*args, **kwargs)

    # @property
    # def safe_logo(self):
    #     """Retrieves the logo for this channel or None"""
    #     if self.logo:
    #         return self.logo.simplified
    #     else:
    #         return None

    # @property
    # # @cached
    # def simplified(self):
    #     from posts.models import Post
    #     simple = {
    #         'uid': self.uid,
    #         'access': self.access,
    #         'name': self.name,
    #         'description': self.description,
    #         'network': self.network.formatted_name,
    #         'networkUid': self.network_id,
    #         'logo': self.logo.simplified if self.logo else None,
    #         'requestCount': ChannelMember.objects.filter(
    #             channel=self,
    #             state=ChannelMember.States.Requested).count(),
    #         'userIds': self.channel_member.filter(
    #             state=ChannelMember.States.Active.value).values_list('member__user__username', flat=True),
    #         'contentPrivacy': self.safe_content_privacy,
    #         'customPrivacy': self.formatted_custom_privacy,
    #         'shareUrl': self.share_url,
    #     }

    #     try:
    #         profile = Profile.objects.get(user=self.moderator)
    #         author_info = profile.summarized
    #         member = Member.objects.filter(user=self.moderator, network=self.network).first()
    #         if member:
    #             author_info['formattedRole'] = member.formatted_role
    #             author_info['memberId'] = member.uid
    #             author_info['primaryRole'] = member.primary_role
    #         if self.moderator.first_name:
    #             name = self.moderator.first_name + " " + self.moderator.last_name
    #             author_info['name'] = name.strip()
    #         author_info['locations'] = {
    #             'primary': profile.city.summarized() if profile.city else None
    #         }
    #         author_info['images'] = [image.simplified for image in profile.images.all()]

    #     except:
    #         author_info = None
    #     simple['moderator'] = author_info
    #     simple['membership'] = None
    #     simple['memberCount'] = ChannelMember.objects.filter(
    #         channel=self, state=ChannelMember.States.Active.value).count()
    #     simple['postCount'] = Post.objects.filter(channel=self).count()

    #     return simple

    # @property
    # def formatted_custom_privacy(self):
    #     if self.custom_privacy and self.custom_privacy != []:
    #         return [{'id': user.id, 'username': user.profile.user_full_name} for user in User.objects.filter(
    #             id__in=self.custom_privacy)]
    #     return None

    # @property
    # def safe_content_privacy(self):
    #     from network_settings.models import Role
    #     if self.content_privacy:
    #         try:
    #             resp = ast.literal_eval(self.content_privacy)
    #             if 'role' in resp and Role.objects.filter(slug=resp['role']).exists():
    #                 resp['role'] = Role.objects.get(slug=resp['role']).name
    #             return resp

    #         except:
    #             return None
    #     return None

    # @property
    # def summarized(self):
    #     return self.simplified

    # @property
    # @cached
    # def simplified_for_list_view(self):
    #     return {
    #         'uid': self.uid,
    #         'access': self.access,
    #         'name': self.name,
    #         'description': self.description,
    #         'network': self.network.formatted_name,
    #         'logo': self.logo.simplified if self.logo else None,
    #         'userIds': self.channel_member.filter(
    #             state=ChannelMember.States.Active.value).values_list('member__user__username', flat=True)
    #     }

    # def simplified_for_user(self, user):
    #     memberships = ChannelMember.objects.filter(member__user=user, channel=self)
    #     annotated = self.simplified
    #     if memberships:
    #         annotated['membership'] = {'uid': memberships[0].uid,
    #                                    'state': memberships[0].state, 'channelMemberType': memberships[0].member_type}
    #     if UserContentNotification.objects.filter(
    #             user=user, content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).exists():
    #         annotated['muted'] = UserContentNotification.objects.filter(
    #             user=user, content_uid=self.uid, content_type=ContentType.objects.get_for_model(self)).first().uid
    #     return annotated


class ChannelMemberQueryset(QuerySet):

    def weighted_by_type(self):
        """Add weights to the query and sort by them"""
        return self.extra(
            select=SortedDict([(
                'weight_type', 'case when networks_subnetwork_member.type=%d then 1.0 when \
                networks_subnetwork_member.type=%d then 2.0 else 3.0 end' %
                (ChannelMember.Types.Admin.value, ChannelMember.Types.Normal.value))
            ]),
        )


class ChannelMember(models.Model):

    class States(CustomEnum):
        Requested = 0
        Active = 1
        Rejected = 2

    class Types(CustomEnum):
        Normal = 0
        Admin = 1

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    channel = models.ForeignKey(Channel, related_name='channel_member', on_delete=models.CASCADE)
    member = models.ForeignKey(Member, related_name='member', on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    state = models.IntegerField(default=1, choices=States.as_user_friendly())
    type = models.IntegerField(default=0, choices=Types.as_user_friendly())

    objects = BaseManager.from_queryset(ChannelMemberQueryset)()

    # class Meta:
    #     db_table = 'networks_channel_member'

    # def __str__(self):
    #     return self.channel.name

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if (isinstance(i, models.DateTimeField) and
    #                   getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(ChannelMember, self).save(*args, **kwargs)

    # @property
    # # @cached
    # def simplified(self):
    #     simple = {
    #         'uid': self.uid,
    #         'channel': {'name': self.channel.name, 'uid': self.channel.uid},
    #         'channelMemberType': self.member_type,
    #         'state': self.state}
    #     return simple

    @property
    # @cached
    def member_type(self):
        mtype = self.Types.to_slug(self.type)
        if self.channel.moderator == self.member.user:
            mtype = 'admin'
        return mtype

    # @property
    # def summarized(self):
    #     return self.simplified

    # @property
    # def summarized_for_list_view(self):
    #     summarized = self.member.summarized
    #     summarized['channelMemberUid'] = self.uid
    #     summarized['channelMemberType'] = self.member_type
    #     return summarized

    # @property
    # def network(self):
    #     return self.channel.network

    # def create_inappnotifications(self, inappnotification_type, user=None, send_notification_flag=False):
    #     msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self,
    #                              user=user, network=self.network, channel=self.channel)
    #     msg.save()

    # def delete(self, *args, **kwargs):
    #     InAppNotifications.objects.filter(content_type=ContentType.objects.get_for_model(self),
    #                                       content_uid=self.pk).delete()
    #     super(ChannelMember, self).delete(*args, **kwargs)


class UUIDEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, UUID):
            # if the obj is uuid, we simply return the value of uuid
            return obj.hex
        elif isinstance(obj, dt.datetime):
            return str(obj)
        elif isinstance(obj, QuerySet):
            return list(obj)

        return json.JSONEncoder.default(self, obj)


def notify_verification(sender, instance, created, raw, **kwargs):

    if (instance._Member__original_state != instance.state) and (instance.state == Member.States.Active.value):
        import pika
        from django.conf import settings
        # Start the connection
        parameters = pika.URLParameters(settings.BROKER_URL)
        connection = pika.BlockingConnection(parameters)

        channel = connection.channel()
        profile = instance.user.profile
        profile.delete_from_cache()
        instance.delete_from_cache()
        body = json.dumps({
            'type': 'verification',
            'user': instance.user.profile.simplified_full(**{
                'network': instance.network,
                'network_type': instance.network.network_type})}, cls=UUIDEncoder)
        # channel.exchange_declare(exchange=uri, exchange_type='direct')
        channel.queue_declare(queue="socketio-queue", durable=True, exclusive=False, auto_delete=False)
        channel.basic_publish(exchange='', routing_key='socketio-queue', body=body)

        connection.close()


post_save.connect(notify_verification, sender=Member, dispatch_uid='member_post_save')


# @receiver(pre_delete, sender=Member)
# def membership_removal_cleanup(sender, instance, using, **kwargs):
#     member = instance
#     print "member delete"
#     system = User.objects.filter(username='system').get()

#     other_admin = Member.objects.filter(network=member.network,
#                                         type=Member.Types.Admin).exclude(uid=member.uid).first() or system

#     if member.network.admin == member.user and other_admin == system:
#         member.network.admin = other_admin
#     from folders.models import Folder
#     Folder.objects.filter(network=member.network, user=member.user).update(user=system)
#     member_owned_channels = Channel.objects.filter(moderator=member.user, network=member.network)
#     if not member.network.admin == member.user:
#         member_owned_channels.update(moderator=member.network.admin)
#     else:
#         member_owned_channels.update(moderator=system)

#     ChannelMember.objects.filter(member=member).delete()
