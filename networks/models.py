import uuid
from functools import reduce
import itertools
import re

# import pytz
# import ast
import json

# import pattern.en
from uuid import UUID
import datetime as dt
from datetime import datetime, timedelta, date

import pytz
import stripe
from dateutil.relativedelta import relativedelta
from django.db.models.functions import Cast
from django.dispatch import receiver
from django.template.defaultfilters import default
from django.utils import timezone
# from uuidfield import UUIDField
from django.utils.translation import ugettext as _

from django.db import models
from django.db.models.signals import post_save, pre_delete
from django.conf import settings
from django.db.models import Q, QuerySet, FloatField, Sum

# from django.db.models import QuerySet

from django.contrib.postgres.fields import ArrayField
from googleapiclient import model
from stripe.error import InvalidRequestError
from utils.cache.mixins import CacheableMixin
from utils.constants import get_reminders_last_sent_default
from utils.datastructures import SortedDict
from django.contrib.gis.db import models as gismodels

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey

from oauth2_provider.models import RefreshToken
from utils.datastructures import CustomEnum

# from api.interfaces import ISerializable
# from cache.mixins import CacheableMixin
from uploads.models import Upload
from uploads.serializers import UploadSerializer

# from users.models import Profile
from users.tasks import create_user_identity_in_mongo, delete_user_info_from_mongo
from notifications.models import (
    InAppNotifications,
    InAppNotificationType,
    UserNetworkNotificationSetting,
    UserNotification,
)

#     UserContentNotification, UserNetworkNotificationSetting
# from search.utils.postgresql import generate_tsquery
# from geo.models import Postcode
from network_settings.models import GROUP_ROLES, Domain, NetworkRole
from django.contrib.postgres.search import SearchVector, SearchQuery
from users.models import get_user_full_name, ActivityLog

from utils.cache.utils import cached

# from networks.signals import update_new_member, update_new_channel_member

# SERVICES_ORDER = list(Service.objects.all().values_list('slug', flat=True))


def filterable_roles():
    keys = []
    for i in GROUP_ROLES:
        for k in GROUP_ROLES[i]:
            if GROUP_ROLES[i][k]["filterable"] is True:
                if GROUP_ROLES[i][k]["key"] not in keys:
                    keys.append(GROUP_ROLES[i][k]["key"])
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

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_welcome",
                        "select uid from generic_welcome where \
                            generic_welcome.content_uid=networks_network.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1",
                    )
                ]
            ),
            select_params=(network_ct.pk, user.pk),
        )

    def fulltext(self, string):

        if not string:
            return self

        return self.annotate(search=SearchVector("name")).filter(
            Q(search=SearchQuery(string))
            | Q(about__icontains=string)
            | Q(mission_statement__icontains=string)
            | Q(name__icontains=string)
            | Q(name_tr__icontains=string)
            | Q(name_en__icontains=string)
            | Q(validation_value__icontains=string)
            | Q(website__icontains=string)
        )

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


class Network(GeoObject, CacheableMixin):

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

    class PointsTablePrivacyChoices(CustomEnum):
        EveryOne = 0
        Team = 1
        Department = 2

    class NotificationSettings(CustomEnum):
        MANAGER = 0
        RELAVANT = 1
        NONE = 2

    class AIEnabledConf(CustomEnum):
        DISABLED = 0
        ENABLED = 1
        PENDING = 2
    
    class LanguageChoices(CustomEnum):
        English = 0
        Turkish = 1
        Japanese = 2
        

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin = models.ForeignKey(User, related_name="network_admin", on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)
    # expires = models.DateTimeField(null=True, blank=True)
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    verified = models.BooleanField(default=False)
    volunteer_network = models.BooleanField(default=False)
    network_type = models.IntegerField(
        default=0,
        choices=[(settings.CONFIGURATIONS[i]["value"], i.title()) for i in settings.CONFIGURATIONS.keys()],
        verbose_name="Network Types",
    )
    network_type_other = models.CharField(max_length=60, blank=True)
    website = models.URLField(max_length=200, blank=True)
    logo = models.ForeignKey(
        Upload,
        related_name="network_logo",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    mission_statement = models.TextField(blank=True)
    about = models.CharField(max_length=150, blank=True)
    coverage = models.IntegerField(default=0, choices=CoverageTypes.as_user_friendly(), verbose_name="Coverage")
    city = models.ForeignKey(
        "geo.City",
        related_name="city",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    geostate = models.ForeignKey(
        "geo.State",
        related_name="state",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    address = models.ForeignKey(
        "geo.Address",
        related_name="address",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    api_request_state = models.IntegerField(default=0, choices=ApiRequestStates.as_user_friendly())
    # aggregates = models.BooleanField(default=False)
    pinned_post = models.OneToOneField(
        "posts.Post",
        related_name="pinned_post",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    pinned_post_expiration = models.DateTimeField(null=True, blank=True)
    send_weekly_report = models.BooleanField(default=True)
    department = models.ManyToManyField("network_settings.Department", blank=True)
    post_category = models.ManyToManyField("posts.Category", blank=True)
    validation_value = models.CharField(max_length=50, null=True, blank=True)
    roles = models.ManyToManyField("network_settings.Role", blank=True, through="network_settings.NetworkRole")
    service = models.ManyToManyField("network_settings.Service", blank=True, related_name="network_service")
    sub_category = models.IntegerField(default=0, db_column="sub_category_id")
    reward_trigger = models.ManyToManyField("payments.RewardTrigger", related_name="networks", blank=True)
    points_earning = models.BooleanField(default=False)
    sharability = models.BooleanField(default=True, verbose_name="Shareability")
    welcome = models.BooleanField(default=True)
    referability = models.BooleanField(default=True)
    add_member = models.BooleanField(default=True)
    account = models.CharField(max_length=32, null=True, blank=True)
    welcome_duration = models.BigIntegerField(null=True, blank=True, default=30)
    country = models.ForeignKey(
        "geo.Country",
        related_name="networks_country",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    sub_type = models.DecimalField(max_digits=10, decimal_places=1, null=True)
    # info_image = models.ForeignKey(Upload, null=True, blank=True)
    locations = models.ManyToManyField("network_settings.Location", blank=True, related_name="networks_locations")
    static_locations = models.BooleanField(default=False)
    list_locations = models.BooleanField(default=False)
    list_votes = models.BooleanField(default=False)
    title = models.CharField(max_length=100, null=True, blank=True)
    availability_choices = models.ManyToManyField(
        "network_settings.AvailabilityChoice",
        blank=True,
        related_name="networks_status",
    )
    status_change_notification = models.BooleanField(default=False)

    # Managed app settings
    contributor = models.ForeignKey(
        "network_settings.Contributor",
        related_name="network_contributor",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    app_logo = models.ForeignKey(
        Upload,
        related_name="app_logo",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    splash_page = models.ForeignKey(
        Upload,
        related_name="app_splash_page",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    ios_app_url = models.CharField(max_length=500, blank=True, null=True)
    and_app_url = models.CharField(max_length=500, blank=True, null=True)
    ios_app_id = models.CharField(max_length=500, blank=True, null=True)
    and_app_id = models.CharField(max_length=500, blank=True, null=True)
    ios_package_name = models.CharField(max_length=500, blank=True, null=True)
    and_package_name = models.CharField(max_length=500, blank=True, null=True)
    app_url = models.CharField(max_length=500, blank=True, null=True)
    location_categories = models.ManyToManyField(
        "network_settings.LocationCategory",
        blank=True,
        related_name="networks_location_categories",
    )
    subscriptions = models.ManyToManyField(
        "network_settings.SubscriptionTemplate",
        blank=True,
        related_name="networks_membership_levels",
    )
    post_category_title = models.BooleanField(default=False)
    issue_products = models.ManyToManyField("issues.Product", blank=True, related_name="products")

    timezone = models.CharField(max_length=20, null=True, blank=True)
    reminder_settings = models.JSONField()
    share_url = models.URLField(max_length=255, blank=True, null=True)
    week_days = ArrayField(models.IntegerField(), null=True, blank=True)
    show_contents_from_period = models.IntegerField(default=0)
    privacy_settings = models.JSONField(null=True, blank=True)
    points_table_privacy = models.IntegerField(default=0, choices=PointsTablePrivacyChoices.as_user_friendly())
    notification_settings = models.IntegerField(default=1, choices=NotificationSettings.as_user_friendly())

    # To handle stripe subscriptions.
    stripe_customer_id = models.CharField(max_length=240, null=True, blank=True)
    stripe_payments_dump = models.TextField(blank=True, null=True)
    stripe_account_dump = models.TextField(blank=True, null=True)
    quick_messages = models.BooleanField(default=False)
    # external_link_expiration_time = models.DateTimeField(null=True, blank=True)
    external_link_key = models.CharField(max_length=50, null=True, blank=True)
    plan_quotas = models.JSONField(null=True, blank=True)

    # Used to store albato informations
    integration_data = models.JSONField(null=True, blank=True)

    ai_conf = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Configuration for AI integration. Example: "
            '{"api_key": "your_api_key_here", "domain_name": "domain name"}'
        ),
    )
    ai_enabled = models.IntegerField(default=0, choices=AIEnabledConf.as_user_friendly())

    company_size = models.CharField(max_length=50, null=True, blank=True)
    company_goals = models.CharField(max_length=500, null=True, blank=True)

    language = models.IntegerField(
        default=0,
        choices=LanguageChoices.as_user_friendly(),
        verbose_name="Workspace Language",
        help_text="Language used for the workspace default is English."
    )
    # For Instagram integration - AI agent functionalities
    instagram_token = models.TextField(
        null=True,
        blank=True,
        help_text=_("Instagram access token for the wrokespace, used for AI agent functionalities."),
    )

    instagram_token_expiry = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("Instagram access token expiry date and time."),
    )

    is_agent_enabled = models.BooleanField(
        default=False,
        help_text=_("Indicates if AI agent functionalities are enabled for the workspace."),
    )

    is_lucy_enabled = models.BooleanField(
        default=False,
        help_text=_("Indicates if Lucy functionalities are enabled for the workspace."),
    )


    def __str__(self):
        return self.name

    def add_default_ai_configuration(self):
        """
        Add default AI configuration and enable AI feature for free trail.
        """
        default_config = {
            "api_key": "_mkAt1oXFmCzd4JdayQpAuUkksuvErS2",  # Replace with free trail ai API key
            "domain_name": "peerbieinfo36-xujbnx",  # Replace with free trail ai default domain
        }
        self.ai_conf = default_config
        self.ai_enabled = True
        self.is_lucy_enabled = True
        self.save(update_fields=["ai_conf", "ai_enabled", "is_lucy_enabled"])
        return True

    def clear_ai_configuration(self):
        """
        Clear AI configuration and disable AI feature.
        """
        self.ai_conf = None
        self.ai_enabled = False
        self.is_lucy_enabled = False
        self.save(update_fields=["ai_conf", "ai_enabled", "is_lucy_enabled"])
        return True

    @property
    def integration_enabled(self):
        if self.integration_data:
            return True
        return False

    @property
    def integration_expiry(self):
        if self.integration_data:
            timestamp = self.integration_data.get("sessionTokenValidUntil")
            date_time_object = datetime.fromtimestamp(timestamp)
            return date_time_object
        return None

    @property
    def is_integration_expired(self):
        if self.integration_data:
            timestamp = self.integration_data.get("sessionTokenValidUntil")
            date_time_object = datetime.fromtimestamp(timestamp)
            if date_time_object <= datetime.now():
                return True
        return False

    @property
    def integration_token(self):
        if self.integration_data:
            token = self.integration_data.get("sessionToken")
            return token
        return None

    @property
    def default_reminder_settings(self):
        return {
            "month_start": "1",
            "this_week": "Till Next Monday",
            "work_week": "Monday-Friday",
            "time_zone": "Asia/Aden",
            "week_start": "Monday",
            "work_day_ends": "18",
            "work_day_starts": "7",
        }

    # class Meta:
    #     verbose_name = 'Network'

    # @models.permalink
    # def get_api_uri(self):
    #     return ('networks-detail', (), {'network_uid': self.uid})

    @property
    def follow_to_message(self):
        return True if self.network_type != 5 else False

    @property
    def serialized_data(self):
        from networks.serializers import NetworkSerializer

        return NetworkSerializer(instance=self).data

    @property
    def formatted_name(self):
        name = self.name or self.name_tr
        if self.network_type == 3 and self.city:
            return self.city.name
        return name

    @property
    def get_network_type(self):
        return [i for i in settings.CONFIGURATIONS if settings.CONFIGURATIONS[i]["value"] == self.network_type][0]

    @property
    def get_sub_type(self):
        sub_type = None
        if self.sub_type:
            network_type = settings.CONFIGURATIONS[
                [i for i in settings.CONFIGURATIONS if settings.CONFIGURATIONS[i]["value"] == self.network_type][0]
            ]
            if network_type.get("sub_type"):
                sub_type = [
                    i
                    for i in network_type["sub_type"]
                    if "sub_type" in network_type and network_type["sub_type"][i]["value"] == str(self.sub_type)
                ][0]
        return sub_type

    @property
    def availability_status_choices(self):
        return self.availability_choices.all().values_list("name", flat=True)

    @property
    def safe_logo(self):
        """Retrieves the logo for this store, the account or None"""
        if self.logo_id:
            return self.logo.serialized_data
        else:
            return None

    @property
    @cached
    def get_active_members_count(self):
        return Member.objects.filter(network=self, state=Member.States.Active.value).count()

    @property
    def get_logo_url(self):
        media_url = settings.MEDIA_URL
        try:
            logo = self.safe_logo["thumbnails"]["112"]
        except:
            if self.network_type == 0:
                logo = media_url + "media/school.jpeg"
            elif self.network_type == 1:
                logo = media_url + "media/university.jpeg"
            elif self.network_type == 2:
                logo = media_url + "media/community.jpeg"
            elif self.network_type == 3:
                logo = media_url + "media/neighborhood.jpeg"
            elif self.network_type == 4:
                logo = media_url + "media/membership.jpeg"
            elif self.network_type == 5:
                logo = media_url + "media/work.jpeg"
        return logo

    @property
    @cached
    def get_active_members_count(self):
        return Member.objects.filter(network=self, state=Member.States.Active.value).count()

    @property
    @cached
    def get_pending_membership_count(self):
        return Member.objects.filter(network=self, state=Member.States.Pending.value).count()

    @cached(timeout=21600)
    def get_logo(self):
        return UploadSerializer(self.logo).data if self.logo_id else None

    @cached(timeout=21600)
    def get_roles(self):
        from network_settings.models import Role

        roles = []
        role_list = self.roles.filter(type=Role.RoleTypes.MEMBER.value).values("slug", "name", "validation_method")
        for role in role_list:
            roles.append(
                {
                    "slug": role["slug"],
                    "name": role["name"],
                    "validationMethod": role["validation_method"],
                }
            )
        return roles

    def delete(self, *args, **kwargs):
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(self), content_uid=self.pk
        ).delete()
        from payments.models import Reward

        Reward.objects.filter(network=self).delete()
        super(Network, self).delete(*args, **kwargs)

    def activate(self):
        self.state = self.States.Active
        self.save()

    def get_distance_of_network(self, location):
        """Return the distance between network and user."""
        if self.point and location:
            from geo.geo_utils import find_distance_between_points

            return find_distance_between_points(location.y, location.x, self.point.y, self.point.x)
        return None

    def create_inappnotifications(self, inappnotification_type, user=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self,
        )
        msg.save()

    def add_default_ai_configuration(self):
        """
        Add default AI configuration and enable AI feature for free trail.
        """
        try:
            default_config = {
                "api_key": "_mkAt1oXFmCzd4JdayQpAuUkksuvErS2",  # Replace with actual default API key
                "domain_name": "peerbieinfo36-xujbnx",  # Replace with actual default domain
            }
            self.ai_conf = default_config
            self.ai_enabled = 1
            self.is_lucy_enabled = True
            self.save(update_fields=["ai_conf", "ai_enabled", "is_lucy_enabled"])
            return True
        except Exception as e:
            print(f"Error enabling AI configuration: {e}")
            return False

    def clear_ai_configuration(self):
        """
        Clear AI configuration and disable AI feature.
        """
        try:
            self.ai_conf = None
            self.ai_enabled = 0
            self.is_lucy_enabled = False
            self.save(update_fields=["ai_conf", "ai_enabled", "is_lucy_enabled"])
            print(f"AI configuration cleared for network {self.name}")
            return True
        except Exception as e:
            print(f"Error clearing AI configuration: {e}")
            return False

    def downgrade_free_plan(self, force=False):
        from network_settings.models import SubscriptionTemplate
        from payments.models import NetworkCurrentPlan

        role = self.roles.all().first()
        subscription_template = SubscriptionTemplate.get_free_plan(role_id=role.id if role else 6)
        member = Member.objects.filter(network=self, user=self.admin).first()
        if not member:
            member = Member.objects.filter(network=self, type=Member.Types.Admin.value).first()
        if not member:
            member = Member(user=self.admin, network=self, state=Member.States.Active.value)
            member.save()
            self.delete_from_cache()
        if not member:
            error_msg = "Subscription creation failed no membership for user {0}- on network {1}".format(
                self.admin, self.name
            )
            print(error_msg)
            return {"errors": error_msg}
        plan = NetworkCurrentPlan.objects.filter(network=self).first()
        if not plan:
            plan = NetworkCurrentPlan(user=self.admin, network=self)
        plan.renewal_freequency = SubscriptionTemplate.RenewalFreequencies.LIFETIME.value
        plan.subscription_template = subscription_template
        plan.number_of_seats = 20
        plan.start_date = timezone.now()
        plan.renewable_date = timezone.now() + timedelta(days=4380)  # 12 years.
        plan.user = self.admin
        plan.source = plan.OTHER
        plan.save()
        self.clear_ai_configuration()
        print(f"AI configuration cleared for network {self.name}")

    def create_trial_subscription(self, subscription_template=None, force=False):
        """Create a subscription plan for given network."""
        from network_settings.models import SubscriptionTemplate
        from payments.models import NetworkCurrentPlan

        if self.admin:
            current_plan = NetworkCurrentPlan.create_f2s6_subscription(self)
            if current_plan:
                return current_plan
            current_plan = NetworkCurrentPlan.create_appsumo_subscription(self)
            if current_plan:
                return current_plan
            current_plan = NetworkCurrentPlan.create_ces_subscription(self)
            if current_plan:
                return current_plan
        current_plan = NetworkCurrentPlan.objects.filter(network=self).first()
        errors = []
        if current_plan and not force:
            # print('Existing Subscription {0} for {1}'.format(current_plan.subscription_template.name, self.name))
            return False
        if not subscription_template:
            # subscription_template = SubscriptionTemplate.objects.filter(Q(network_type__iexact=str(self.network_type)
            #                                                               ) | Q(network=self)
            #                                                             ).order_by('-fee').exclude(fee=0).first()
            role = self.roles.all().first()

            # subscription_template = SubscriptionTemplate.get_free_plan(role_id = role.id if role else 6)
            # subscription_template = SubscriptionTemplate.objects.exclude(stripe_price_id__isnull=True).filter(
            #     name='Premium').first()
            subscription_template = (
                SubscriptionTemplate.objects.exclude(stripe_price_id__isnull=True).filter(name="Pro").first()
            )
        if subscription_template:
            member = Member.objects.filter(network=self, user=self.admin).first()
            if not member:
                member = Member.objects.filter(network=self, type=Member.Types.Admin.value).first()
            if not member:
                member = Member(user=self.admin, network=self, state=Member.States.Active.value)
                member.save()
                self.delete_from_cache()
            if not member:
                error_msg = "Subscription creation failed no membership for user {0}- on network {1}".format(
                    self.admin, self.name
                )
                print(error_msg)
                errors.append(error_msg)
                return {"errors": errors}
            if subscription_template.stripe_price_id:
                stripe_customer_id = self.admin.profile.get_stripe_customer_id()
                renewal_freq = subscription_template.RenewalFreequencies.MONTHLY.to_slug(
                    subscription_template.RenewalFreequencies.MONTHLY.value
                )
                response = subscription_template.purchase_subscription(
                    member,
                    stripe_customer_id,
                    None,
                    None,
                    renewal_freq,
                    seats_count=0,
                    is_trial=True,
                )
                print("Subscription {0} created for {1}".format(subscription_template.name, self.name))
                self.add_default_ai_configuration()
                print(f"AI configuration added for network {self.name}")
                return response
            else:

                plan = NetworkCurrentPlan.objects.filter(network=self).first()
                if not plan:
                    plan = NetworkCurrentPlan(user=self.admin, network=self)
                plan.renewal_freequency = SubscriptionTemplate.RenewalFreequencies.LIFETIME.value
                plan.subscription_template = subscription_template
                plan.number_of_seats = 20
                plan.start_date = timezone.now()
                plan.renewable_date = timezone.now() + timedelta(days=4380)  # 12 years.
                plan.user = self.admin
                plan.source = plan.OTHER
                plan.save()
        else:
            error_msg = "No Subscription template found for {0}-Type-{1}".format(
                self.name, self.get_network_type_display()
            )
            print(error_msg)
            errors.append(error_msg)
        return {"errors": errors}

    @property
    def points_table_privacy_as_slug(self):
        return self.PointsTablePrivacyChoices.to_slug(self.points_table_privacy.value)

    def save(self, *args, **kwargs):
        if not self.reminder_settings:
            self.reminder_settings = self.default_reminder_settings
        if not self.name_en and self.name_tr:
            self.name = self.name_tr
        super(Network, self).save(*args, **kwargs)

    #  ### Moving stripe user account to network to handle deleted admin or multiple admins.

    def get_stripe_customer_id(self):
        if not self.stripe_customer_id:
            user = self.admin
            if not getattr(user, "email", None):
                admin = (
                    Member.objects.filter(
                        network=self,
                        type=Member.Types.Admin.value,
                        user__email__isnull=False,
                    )
                    .exclude(user__email="")
                    .first()
                )
                user = admin if admin else user
            stripe.api_key = settings.STRIPE_SECRET_KEY
            if user.email:
                customer = stripe.Customer.create(email=user.email)
                self.stripe_customer_id = customer.id
                self.save()
            else:
                customer = stripe.Customer.create(email=f"{self.name}_test@peerbie.com")
                self.stripe_customer_id = customer.id
                self.save()
        return self.stripe_customer_id

    def get_stripe_account(self, use_cached=False):
        stripe.api_key = settings.STRIPE_SECRET_KEY
        if use_cached and self.stripe_account_dump:
            try:
                return json.loads(self.stripe_account_dump)
            except json.JSONDecodeError:
                pass
            except TypeError:
                pass
        user_data = stripe.Customer.retrieve(id=self.get_stripe_customer_id())
        self.stripe_account_dump = json.dumps(user_data)
        self.save()
        return user_data

    def get_stripe_payment_method(self, payment_method_id=None, update=True):
        if payment_method_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            return stripe.PaymentMethod.retrieve(payment_method_id)
        if not update and self.stripe_payments_dump:
            try:
                return json.loads(self.stripe_payments_dump)
            except json.JSONDecodeError:
                pass
            except TypeError:
                pass
        if self.stripe_customer_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            cards = stripe.PaymentMethod.list(customer=self.stripe_customer_id, type="card")
            try:
                card = cards.get("data")[0]
                self.stripe_payments_dump = json.dumps(card)
                self.save()
                return card
            except Exception:
                return {}
        return {}

    def update_stripe_payment(self, payment_method_id):
        if not self.stripe_customer_id:
            res = self.get_stripe_account()
        if self.stripe_customer_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            # Attach the payment method to the customer
            try:
                stripe.PaymentMethod.attach(
                    payment_method_id,
                    customer=self.stripe_customer_id,
                )
                # Set the default payment method on the customer
                stripe.Customer.modify(
                    self.stripe_customer_id,
                    invoice_settings={
                        "default_payment_method": payment_method_id,
                    },
                )
                return True, ""
            except InvalidRequestError as e:
                return False, e
        return False, ""

    def parse_stripe_data(self, response=None, use_cached=False):
        valid_data = ["name", "email", "phone", "address", "shipping"]
        if not response and self.stripe_customer_id:
            response = self.get_stripe_account(use_cached=use_cached)
        response_data = {"id": response.get("id")}
        for key in valid_data:
            response_data[key] = response.get(key)
        return response_data

    def update_stripe_data(self, post_data):
        valid_data = ["name", "email", "phone", "address", "shipping"]
        customer_id = self.get_stripe_customer_id()
        try:
            data = {}
            for key in post_data.keys():
                if key in valid_data:
                    data[key] = post_data.get(key)

            response = stripe.Customer.modify(customer_id, **data)
            return self.parse_stripe_data(response)

        except InvalidRequestError:
            sample = {
                "email": "email",
                "name": "name",
                "phone": "phone",
                "address": {
                    "city": "city",
                    "country": "Two-letter country code (ISO 3166-1 alpha-2)",
                    "line1": "line1",
                    "line2": "line2",
                    "postal_code": "postal_code",
                    "state": "state",
                },
                "shipping": {"address": {}},
            }
            return {"error": "Invalid Data", "sample": sample}

    @property
    def subscription_template(self):
        current_plan = self.network_current_plan.all().first()
        return current_plan.subscription_template if current_plan else None

    def sort_member_by_points(self, filter_by=None, year=None, members=None, rank_type="current"):
        """Return a sorted list of members based on the points"""
        from payments.models import PointTotal, DailyPoints, MonthlyPoints, WeeklyPoints
        today = timezone.now().date()
        sorted_members = None
        if not members:
            members = (
                Member.objects.filter(network=self, state=Member.States.Active.value)
                .exclude(member_role__role__slug="external")
                .values_list("uid", flat=True)
            )

        if filter_by == "All Time":
            sorted_members = list(
                PointTotal.objects.filter(network=self, member_id__in=members)
                .order_by("-total")
                .values_list("user_id", flat=True)
            )
        elif filter_by == "Daily":
            if rank_type == "previous":
                day = (today - timedelta(days=1))
            else:
                day = today
            sorted_members = list(
                DailyPoints.objects.filter(date=day, network=self, member_id__in=members)
                .order_by("-daily_points")
                .values_list("member_id", flat=True)
            )
        elif filter_by == "Yesterday":
            if rank_type == "previous":
                day = (today - timedelta(days=2))
            else:
                day = (today - timedelta(days=1))
            sorted_members = list(
                DailyPoints.objects.filter(date=day, network=self, member_id__in=members)
                .order_by("-daily_points")
                .values_list("member_id", flat=True)
            )
        elif filter_by == "Weekly":
            if rank_type == "previous":
                last_week_day = (today - timedelta(days=7))
                week_date = WeeklyPoints.get_week_starting_day(today=last_week_day)
            else:
                week_date = WeeklyPoints.get_week_starting_day()
            sorted_members = list(
                WeeklyPoints.objects.filter(date=week_date, network=self, member_id__in=members)
                .order_by("-weekly_points")
                .values_list("member_id", flat=True)
            )
        elif filter_by == "Monthly":
            if rank_type == "previous":
                last_month = date(day=1, month=today.month, year=today.year) - timedelta(days=1)
                month_date = MonthlyPoints.get_month_starting_day(today=last_month)
            else:
                month_date = MonthlyPoints.get_month_starting_day()
            sorted_members = list(
                MonthlyPoints.objects.filter(date=month_date, network=self, member_id__in=members)
                .order_by("-monthly_points")
                .values_list("member_id", flat=True)
            )
        elif filter_by == "Yearly":
            if year is None:
                year = today.year
            if rank_type == "previous":
                year = int(year) - 1
            sorted_members = list(
                MonthlyPoints.objects.filter(date__year=year, network=self, member_id__in=members)
                .values("member_id")
                .annotate(points=Sum("monthly_points"))
                .order_by("-points")
                .values_list("member_id", flat=True)
            )
        return sorted_members

    def create_default_apps(self):
        from manageable_apps.models import AppTemplate, CustomApp, CFReport, create_default_report
        from utils.views.branchio import generate_branch_io_share_url

        try:
            DEFAULT_CF_TEMPLATE_IDS = getattr(settings, "DEFAULT_CF_TEMPLATE_IDS", [])
            default_templates = AppTemplate.objects.filter(uid__in=DEFAULT_CF_TEMPLATE_IDS)
            for template in default_templates:
                (
                    actions, states, workflow, columns, icon, colour, 
                    form_title, industry, version, reports
                ) = template.get_template_details
                app = CustomApp(title=template.title)
                app.actions = actions
                app.states = states
                app.workflow = workflow
                app.columns = columns
                app.icon = icon
                app.version = version
                app.colour = colour
                app.form_title = form_title
                app.industry = industry
                app.status = 1  # default to published status
                app.network = self
                app.user = self.admin
                post_save.disconnect(create_default_report, sender=CustomApp, dispatch_uid="create_default_report_post_save")
                app.save()
                app.share_url = generate_branch_io_share_url(app)
                app.save()
                post_save.connect(create_default_report, sender=CustomApp, dispatch_uid="create_default_report_post_save")
                if reports:
                    for report in reports:
                        report['app'] = app
                        CFReport.objects.create(**report)
            if not self.plan_quotas:
                self.plan_quotas = {}
            self.plan_quotas["number_of_custom_flows"] = CustomApp.objects.filter(network=self).count()
            self.save()
        except:
            pass

    @property
    def llm_collection(self):
        from folders.models import Folder
        return (
            Folder.objects.filter(
                network=self, 
                collection_type=Folder.CollectionTypes.LLM_KNOWLEDGE_BASE.value
            )
        ).first()

    def create_llm_collection(self):
        from folders.models import Folder

        Folder.objects.create_llm_collection(self)   

    @property
    def digital_twin_total_count(self):
        return DigitalTwin.objects.filter(network=self).count()
    
    @property
    def digital_twin_left(self):
        return DigitalTwin.objects.filter(network=self, member__isnull=True).count()
    
    @property
    def lucy_count(self):
        return Member.objects.filter(network=self, is_lucy_enabled=True).count()
    
    @property
    def lucy_left(self):
        return self.subscription_template.number_of_lucy - self.lucy_count if self.subscription_template else 0 
    
    def get_instagram_access_token(self):
        """
        Get the Instagram access token for the user in the context of the member.
        """
        return self.instagram_token if self.instagram_token else None
    

    def get_instagram_user_id(self):
        """
        Get the Instagram access token for the user in the context of the member.
        """
        return "17841407762419627" # dummy page id we need to replace it with actual page id
    

class MemberQueryset(gismodels.QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        member_ct = ContentType.objects.get_for_model(Member)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_welcome",
                        "select uid from generic_welcome where \
                            generic_welcome.content_uid=networks_member.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1",
                    ),
                    (
                        "rel_flagged",
                        "select uid from generic_flag where \
                            generic_flag.content_uid=networks_member.uid \
                            and generic_flag.content_type_id=%s \
                            and generic_flag.user_id=%s limit 1",
                    ),
                ]
            ),
            select_params=(member_ct.pk, user.pk, member_ct.pk, user.pk),
        )

    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.filter(
            Q(role_details__icontains=string)
            | Q(formatted_role__icontains=string)
            | Q(user__username__icontains=string)
            | Q(user__first_name__icontains=string)
            | Q(user__last_name__icontains=string)
        )

    def textsearch(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.filter(
            Q(role_details__icontains=string)
            | Q(formatted_role__icontains=string)
            | Q(network__name__exact=string)
            | Q(network__about__exact=string)
            | Q(network__mission_statement__exact=string)
        )

    def weighted_by_state(self):
        """Add weights to the query and sort by them"""
        return self.extra(
            select=SortedDict(
                [
                    (
                        "weight_state",
                        "case when networks_member.state=%d then 1.0 when \
                        networks_member.state=%d then 2.0 when networks_member.state=%d \
                        then 3.0 else 4.0 end"
                        % (
                            Member.States.Expired.value,
                            Member.States.Active.value,
                            Member.States.Pending.value,
                        ),
                    ),
                ]
            ),
        )
    


class Member(models.Model, CacheableMixin):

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

    class InviteStatus(CustomEnum):
        Invited = 0
        Uninvited = 1
        Accepted = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey(Network, related_name="member_network", on_delete=models.CASCADE)
    user = models.ForeignKey(User, related_name="network_member", on_delete=models.CASCADE)
    state = models.IntegerField(default=0, choices=States.as_user_friendly())
    expires = models.DateTimeField(null=True, blank=True)
    referred_by_content_type = models.ForeignKey(ContentType, blank=True, null=True, on_delete=models.CASCADE)
    referred_by_id = models.CharField(max_length=32, null=True, blank=True)
    referred_object = GenericForeignKey("referred_by_content_type", "referred_by_id")
    referred_by_member = models.CharField(max_length=32, null=True, blank=True)
    primary_role = models.CharField(max_length=250, null=True, blank=True)
    role_details = models.JSONField(null=True, blank=True)
    joined = models.DateTimeField(default=datetime.utcnow)
    # member_info = models.TextField(null=True, blank=True)
    # primary_role = models.TextField(null=True, blank=True)
    member_role = models.ForeignKey(
        "network_settings.MemberRole",
        related_name="member_role",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    validated = models.BooleanField(default=False, blank=True, null=True)
    # lead = models.BooleanField(default=False)
    verification_code = models.CharField(max_length=8, null=True, blank=True)
    verification_expires = models.DateTimeField(null=True, blank=True)
    formatted_role = models.TextField(null=True, blank=True)
    bio_line = models.TextField(null=True, blank=True)
    availability_status = models.TextField(null=True, blank=True, default=_("Available"))
    last_seen = models.DateTimeField(blank=True, null=True)
    posts_last_seen = models.DateTimeField(blank=True, null=True)
    verification_email = models.EmailField(blank=True, null=True)
    type = models.IntegerField(default=0, choices=Types.as_user_friendly())
    visibility = models.BooleanField(default=True)
    profession = models.CharField(max_length=100, null=True, blank=True)
    current_location = models.ForeignKey(
        "users.UserAddress",
        related_name="member_current_address",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    hometown_location = models.ForeignKey(
        "users.UserAddress",
        related_name="member_home_location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    folder = models.ForeignKey(
        "folders.Folder",
        related_name="favorite",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    responsibility = models.CharField(max_length=250, null=True, blank=True)
    volunteer_network = models.ForeignKey(
        Network,
        related_name="volunteer_networks",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    city = models.ForeignKey("geo.City", null=True, blank=True, on_delete=models.SET_NULL)
    membership_level = models.ForeignKey(
        "network_settings.SubscriptionTemplate",
        related_name="subscription",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    todolist = models.ForeignKey("folders.Folder", null=True, blank=True, on_delete=models.SET_NULL)
    manager = models.ForeignKey(
        "Member",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="role_manager",
    )
    paid = models.BooleanField(default=False)
    notifications_last_seen = models.DateTimeField(blank=True, null=True)
    privacy_settings = models.JSONField(null=True, blank=True)
    contact = models.ForeignKey("users.ContactInformation", null=True, blank=True, on_delete=models.CASCADE)

    # User import :- i
    invite_status = models.IntegerField(default=0, choices=InviteStatus.as_user_friendly())
    reminders_last_sent = models.JSONField(default=get_reminders_last_sent_default)

    zapier = models.ForeignKey(RefreshToken, null=True, blank=True, on_delete=models.SET_NULL)
    apps_used = models.CharField(max_length=250, null=True, blank=True)
    workplace_today = models.CharField(max_length=100, null=True, blank=True)
    start_day = models.BooleanField(default=False)
    end_day = models.BooleanField(default=False)

    twin = models.ForeignKey("DigitalTWin", null=True, blank=True, on_delete=models.SET_NULL)

    ai_comment = models.BooleanField(default=False)
    workspace_summary = models.BooleanField(default=False)

    daily_messages = models.TextField(null=True, blank=True)
    daily_slug = models.CharField(max_length=100, null=True, blank=True)
    hourly_cost = models.CharField(max_length=50, null=True, blank=True)

    pinned_apps = models.ManyToManyField(
        "manageable_apps.CustomApp",
        related_name="pinned_by_members",
        blank=True,
    )

    is_lucy_enabled = models.BooleanField(
        default=False,
        help_text=_("Indicates if Lucy functionalities are enabled for the member."),
    )

    @property
    def my_relations(self):
        return {"flagged": getattr(self, "rel_flagged", None)}

    @property
    def serialized_data(self):
        from users.serializers import UserSerializer

        summarized = UserSerializer(instance=self.user, property="simplified").data

        # 'images': [{
        #         'sizes': self.user.profile.image.sizes,
        #         'thumbnails': self.user.profile.image._gen_thumbnails(),
        #         'uid': self.user.profile.image.uid,
        #         'url': self.user.profile.image.url}] if self.user.profile.image else [],
        #     'username': self.user.username,
        #     'first_name': self.user.first_name,
        #     'last_name': self.user.last_name,
        #     'user_id': self.user_id,
        #     'name': self.user.profile.get_full_name,
        summarized.update(
            {
                "primary_role": self.get_primary_role,
                "formatted_role": self.get_formatted_role,
                "manager": True if Member.objects.filter(manager=self).exists() else False,
                "uid": str(self.uid),
                "availability_status": self.availability_status,
                "paid": self.paid,
            }
        )
        return summarized

    @property
    # @cached
    def current_city(self):
        try:
            city = self.current_location.address.city.name
        except:
            city = None
        return city

    @property
    def is_manager(self):
        return Member.objects.filter(manager=self).exists()

    @property
    def volunteer_network_name(self):
        return self.volunteer_network.name if self.volunteer_network_id else None

    @property
    def manager_name(self):
        return get_user_full_name(self.manager.user) if self.manager_id else None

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
    @cached
    def address_unit(self):
        try:
            unit = self.current_location.address.unit
        except:
            unit = None
        return unit

    @property
    @cached
    def home_city(self):
        try:
            city = self.hometown_location.address.city.name
        except:
            city = None
        return city

    @property
    def post_uid(self):
        from posts.models import Post

        if Post.objects.filter(postattachment__member=self, welcome_post=True).exists():
            return Post.objects.filter(postattachment__member=self, welcome_post=True).values("uid").first()["uid"]

        return None

    @property
    def current_city_start(self):
        try:
            start = self.current_location.start.year
        except:
            start = None
        return start

    @property
    def title(self):
        from users.models import Work

        return (
            Work.objects.filter(network=self.network, user=self.user).values("title").first()["title"]
            if Work.objects.filter(network=self.network, user=self.user).exists()
            else None
        )

    @property
    def company(self):
        from users.models import Work

        return (
            Work.objects.filter(network=self.network, user=self.user).values("company").first()["company"]
            if Work.objects.filter(network=self.network, user=self.user).exists()
            else None
        )

    @property
    def set_notification_controls(self):
        if self.role.slug in [
            "employee",
            "high_school_student",
            "candidate",
            "volunteer",
        ]:
            setting = UserNetworkNotificationSetting(
                network=self.network,
                user=self.user,
                notification_type=UserNetworkNotificationSetting.NotificationType.ALL.value,
                mute_period=UserNetworkNotificationSetting.MutePeriod.ALL_THE_TIME.value,
            )
            setting.save()
        elif self.role.slug in [
            "student",
            "high_school_alumni",
            "alumni",
            "school_faculty",
            "faculty",
            "graduate",
            "immigrant",
            "parent",
            "resident",
        ]:
            setting = UserNetworkNotificationSetting(
                network=self.network,
                user=self.user,
                notification_type=UserNetworkNotificationSetting.NotificationType.ONLY_ME.value,
                mute_period=UserNetworkNotificationSetting.MutePeriod.ALL_THE_TIME.value,
            )
            setting.save()

    @property
    @cached
    def city_name(self):
        return self.city.name if self.city_id else None

    @property
    @cached
    def contact_work_email(self):
        return self.contact.work_email if self.contact else None

    def __init__(self, *args, **kwargs):
        super(Member, self).__init__(*args, **kwargs)
        self.__original_state = self.state

    @property
    def activity_notification_count(self):
        return (
            self.user.messages.filter(
                network_id=self.network_id,
                state=InAppNotifications.States.UNREAD.value,
                created__gt=self.notifications_last_seen or self.joined,
            )
            .exclude(inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value)
            .count()
        )

    @property
    def account_notification_count(self):
        return (
            self.user.profile.get_content_account_inappnotifications(network=self.network)
            .filter(
                created__gt=self.notifications_last_seen or self.joined,
                state=InAppNotifications.States.UNREAD.value,
            )
            .count()
        )

    @property
    @cached
    def name(self):
        user_name = self.user.first_name if self.user.first_name else self.user.last_name
        if not user_name:
            user_name = get_user_full_name(self.user)
        return user_name

    @property
    def get_network_details(self):
        return {
            "uid": self.network.uid,
            "name": self.network.formatted_name,
            "logo": self.network.safe_logo,
            "networkType": self.network.network_type,
            "sub_type": str(self.network.sub_type) if self.network.sub_type else None,
            "and_app_url": self.network.and_app_url,
            "ios_app_url": self.network.ios_app_url,
            "inviteOnly": self.network.api_request_state == Network.ApiRequestStates.Invite_Only.value,
            "validationValue": self.network.validation_value,
        }

    @property
    def done_end_day(self):
        today = timezone.now().date()
        return (
            False
            if UserActivityLog.objects.filter(
                user=self.user,
                network=self.network,
                start_time__date=today,
                end_time__isnull=True,
            ).exists()
            else True
        )

    class Meta:
        ordering = ("-joined",)
        constraints = [models.UniqueConstraint(fields=["network", "user"], name="user_network_pairs")]

    def __str__(self):
        return "%s at %s" % (self.user.username, self.network.formatted_name)

    # @models.permalink
    # def get_api_uri(self):
    #     return ('members-detail', (), {'member_uid': self.uid})

    def activate(self):
        self.state = self.States.Active.value
        self.joined = datetime.utcnow()
        self.save()

    def deactivate(self):
        from users.models import NetworkLeave

        network_leave = NetworkLeave(
            network=self.network,
            user=self.user,
            joined=self.joined,
            left=datetime.utcnow(),
        )
        network_leave.save()
        self.delete()

    @property
    # @cached
    def role(self):
        return self.member_role.role if (self.member_role and self.member_role.role) else None

    @property
    # @cached
    def get_formatted_role(self):
        return self.formatted_role

    @property
    # @cached
    def get_primary_role(self):
        return self.primary_role

    @property
    def member_type(self):
        mtype = self.Types.to_slug(self.type)
        if self.network.admin_id == self.user_id:
            mtype = "admin"
        return mtype

    def create_inappnotifications(self, inappnotification_type, user=None, send_notification_flag=False, post=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        if post:
            msg.content_privacy = post.content_privacy
            msg.custom_privacy = post.custom_privacy
        msg.save()

    def save(self, *args, **kwargs):
        is_new = self.pk is None

        if self.pk and Member.objects.filter(pk=self.pk).exists():  # Ensure the instance already exists
            old_instance = Member.objects.filter(pk=self.pk).first()
            if old_instance.twin and not self.twin:
                from personal_ai.models import MyTwinConversation
                MyTwinConversation.objects.filter(member=self).delete()  # Delete all conversations

        if str(self.network_id) == "9405571b-8df0-4ea6-80cf-5a4ff294874b":
            self.state = self.States.Active.value
            
        if is_new and not self.is_lucy_enabled:
            current_plan = self.network.network_current_plan.first()
            if current_plan and current_plan.status == "On Trial":
                self.is_lucy_enabled = True
                
        super(Member, self).save(*args, **kwargs)
        mute = UserNotification.objects.filter(user=self.user, network=self.network).order_by("-created").first()
        if not mute:
            notification_type = UserNotification.NotificationType.ALL.value
            if self.network.network_type == 3:
                notification_type = UserNotification.NotificationType.ONLY_ME.value
            mute = UserNotification.objects.get_or_create(
                user=self.user,
                network=self.network,
                notification_type=notification_type,
                notification_method=["phone", "email"],
            )

        create_user_identity_in_mongo.delay(self.user_id, insert=False)


    @property
    @cached
    def mute_settings(self):
        return UserNotification.objects.filter(user=self.user, network=self.network).order_by("-created").first()

    @property
    def user_items(self):
        from issues.models import Issue, ToDo, Customer

        if hasattr(self, "tasksExists"):
            return {
                "tasksExists": self.tasksExists,
                "issuesExists": self.issuesExists,
                "customerExists": self.customerExists,
            }
        else:
            return {
                "tasksExists": ToDo.objects.filter(user=self.user, network=self.network).exists(),
                "issuesExists": Issue.objects.filter(user=self.user, network=self.network).exists(),
                "customerExists": Customer.objects.filter(user=self.user, network=self.network).exists(),
            }

    @property
    @cached(timeout=1800)
    def content_privacy_conditions(self):
        values = []
        if self.role_details:
            for i in range(len(self.role_details)):
                for j in map(dict, itertools.combinations(self.role_details.items(), i + 1)):
                    values.append(j)

        if self.membership_level_id:
            values.append({"membership_level": str(self.membership_level.uid)})
            values.append(
                {
                    "renewalStatus": str(
                        self.membership_level.RenewalFreequencies.to_slug(self.membership_level.renewal_freequency)
                    )
                }
            )
        if self.member_transaction.exists():
            from payments.models import Transaction

            transaction = self.member_transaction.values("status", "on_trial").first()
            values.append({"status": str(Transaction.MembershipStatus.to_slug(transaction["status"]))})
            values.append({"trialPeriod": str(Transaction.TrialChoices.to_slug(transaction["on_trial"]))})
        if values:
            query = reduce(lambda q, value: q | Q(content_privacy=value), values, Q())
            return query
        return None

    def privacy_settings_conditions(self, key="calendar"):
        values = []
        if self.role_details:
            for i in range(len(self.role_details)):
                for j in map(dict, itertools.combinations(self.role_details.items(), i + 1)):
                    values.append({key: j})

        if self.membership_level_id:
            values.append({key: {"membership_level": str(self.membership_level.uid)}})
            values.append(
                {
                    key: {
                        "renewalStatus": str(
                            self.membership_level.RenewalFreequencies.to_slug(self.membership_level.renewal_freequency)
                        )
                    }
                }
            )
        if self.member_transaction.exists():
            from payments.models import Transaction

            transaction = self.member_transaction.values("status", "on_trial").first()
            values.append({key: {"status": str(Transaction.MembershipStatus.to_slug(transaction["status"]))}})
            values.append({key: {"trialPeriod": str(Transaction.TrialChoices.to_slug(transaction["on_trial"]))}})
        if values:
            query = reduce(lambda q, value: q | Q(privacy_settings=value), values, Q())
            return query
        return None

    def get_points(self, filter_by=None, year=None):
        """Prefetching the relevent points in views.
        All date filters are included in prefetch
        """
        from payments.models import PointTotal

        starting_point = 0
        points = 0
        if filter_by == "All Time":
            starting_point = 0
            total_points = PointTotal.objects.filter(user=self.user, network=self.network).only("total").first()
            points = total_points.total if total_points else 0
        elif filter_by == "Daily":
            daily_reward = self.member_daily_reward.all()
            starting_point = daily_reward[0].starting_points if daily_reward else 0
            points = daily_reward[0].daily_points if daily_reward else 0
        elif filter_by == "Yesterday":
            yesterday_reward = self.member_daily_reward.all()
            starting_point = yesterday_reward[0].starting_points if yesterday_reward else 0
            points = yesterday_reward[0].daily_points if yesterday_reward else 0
        elif filter_by == "Weekly":
            weekly_reward = self.member_weekly_reward.all()
            points = weekly_reward[0].weekly_points if weekly_reward else 0
            starting_point = weekly_reward[0].starting_points if weekly_reward else 0
        elif filter_by == "Monthly":
            monthly_reward = self.member_monthly_reward.all()
            points = monthly_reward[0].monthly_points if monthly_reward else 0
            starting_point = monthly_reward[0].starting_points if monthly_reward else 0
        elif filter_by == "Yearly":
            if year is None:
                year = datetime.now().year
            monthly_rewards = self.member_monthly_reward.all()
            starting_point = monthly_rewards[0].starting_points if monthly_rewards else 0
            total = monthly_rewards.annotate(reward=Cast("monthly_points", FloatField())).aggregate(Sum("reward"))
            points = total.get("reward__sum", 0) or 0
        return starting_point, points

    def get_current_rank(self, filter_by=None, year=None, members=None):
        sorted_members = self.network.sort_member_by_points(filter_by=filter_by, year=year, members=members)

        try:
            if filter_by == "All Time":
                return list(sorted_members).index(self.user.id) + 1
            else:
                return list(sorted_members).index(self.uid) + 1
        except ValueError:
            return len(sorted_members) + 1

    def get_previous_rank(self, filter_by=None, year=None, members=None):
        if filter_by == "All Time":
            return 1

        sorted_members = self.network.sort_member_by_points(
            filter_by=filter_by, year=year, members=members, rank_type="previous"
        )
        try:
            return list(sorted_members).index(self.uid) + 1
        except ValueError:
            return len(sorted_members) + 1

    def get_team_members(self):
        if self.manager:
            return (
                Member.objects.filter(network=self.network, state=Member.States.Active.value)
                .exclude(member_role__role__slug="external")
                .filter(Q(manager=self) | Q(manager=self.manager))
                .select_related("user", "user__profile")
            )
        else:
            return Member.objects.filter(manager=self).select_related("user", "user__profile")

    def get_department_members(self):
        department = self.role_details.get("department") if self.role_details else None
        return (
            Member.objects.filter(
                role_details__department=department,
                network=self.network,
                state=Member.States.Active.value,
            )
            .exclude(member_role__role__slug="external")
            .select_related("user", "user__profile")
        )

    def get_open_tasks(self):
        """Open Tasks for member."""
        from issues.models import ToDo

        return (
            ToDo.objects.filter(Q(network=self.network), Q(user=self.user) | Q(assignee=self.user))
            .exclude(~Q(assignee=self.user))
            .exclude(folder__archived=True)
            .filter(status=ToDo.Status.OPEN.value)
        )

    # def get_open_tasks(self):
    #     """Open Tasks for member."""
    #     from issues.models import ToDo
    #     return ToDo.objects.filter(user=self.user, network=self.network, status=ToDo.Status.OPEN.value)

    @property
    def get_reminders_last_sent(self):
        if isinstance(self.reminders_last_sent, dict):
            return self.reminders_last_sent
        elif isinstance(self.reminders_last_sent, str):
            try:
                return json.loads(self.reminders_last_sent)
            except:
                return {}
        return {}

    @property
    def get_network_reminder_settings(self):
        """
        Sample data
        {'this_week': 'Till Next Monday', 'time_zone': 'Asia/Aden', 'work_week': 'Monday-Friday',
        'week_start': 'Monday', 'month_start': '1', 'work_day_ends': '18', 'work_day_starts': '7'}
        :return:
        """
        if isinstance(self.network.reminder_settings, str):
            reminder_settings = json.loads(self.network.reminder_settings.replace("'", '"'))
        elif isinstance(self.network.reminder_settings, dict):
            reminder_settings = self.network.reminder_settings
        else:
            reminder_settings = {}
        return reminder_settings

    @property
    def reminder_task_email_sent_time(self):
        return self.get_reminders_last_sent.get("task_email")

    @property
    def reminder_start_day_sent_time(self):
        return self.get_reminders_last_sent.get("start_day")

    @property
    def reminder_end_day_sent_time(self):
        return self.get_reminders_last_sent.get("end_day")

    @property
    def reminder_no_tasks_sent_time(self):
        return self.get_reminders_last_sent.get("no_tasks")

    @property
    def member_localized_time(self):
        if self.user and self.user.profile and self.user.profile.timezone:
            return datetime.now(pytz.timezone(self.user.profile.timezone))
        return datetime.now()

    @property
    def is_working_day(self):
        if self.network.week_days:
            return self.member_localized_time.weekday() in self.network.week_days
        return self.member_localized_time.weekday() not in [5, 6]

    def check_working_day(self, user_date):
        if self.network.week_days:
            return user_date.weekday() in self.network.week_days
        return user_date.weekday() not in [5, 6]

    @property
    def network_work_start_hour(self):
        return int(self.get_network_reminder_settings.get("work_day_starts", "9"))

    @property
    def network_work_end_hour(self):
        return int(self.get_network_reminder_settings.get("work_day_ends", "18"))

    def get_today_closed_tasks(self):
        """Get Tasks member closed today."""
        now = self.member_localized_time
        from issues.models import ToDo

        return ToDo.objects.filter(user=self.user, network=self.network, closed_date__date=now.date())

    @property
    def has_started_day(self):
        """Check if user has already started day."""
        now = self.member_localized_time
        return UserActivityLog.objects.filter(
            user=self.user, network=self.network, start_time__date=now.date()
        ).exists()

    @property
    def has_ended_day(self):
        """Check if user has already started day."""
        now = self.member_localized_time
        return UserActivityLog.objects.filter(
            user=self.user,
            network=self.network,
            start_time__date=now.date(),
            end_time__isnull=False,
        ).exists()

    def check_send_notification(self, inappnotification_type):
        """Send in app notification if doesnt exits."""
        now = self.member_localized_time
        if not InAppNotifications.objects.filter(
            inappnotification_type=inappnotification_type,
            user=self.user,
            created__date=now.date(),
            network=self.network,
        ).exists():
            msg = InAppNotifications(
                custom_privacy=[self.user.id],
                inappnotification_type=inappnotification_type,
                content=self,
                user=self.user,
                network=self.network,
            )
            msg.save()

    def check_send_forgot_start_day_notification(self):
        """Check and send forgot start-day notification."""
        if self.get_open_tasks() and not self.has_started_day:
            inappnotification_type = InAppNotificationType.objects.get(slug="forgot-start-day")
            self.check_send_notification(inappnotification_type)
            print('Have you forgotten to take "Start-Day" action?')

    def check_send_create_todo_tasks(self):
        """Check and send forgot create to-do tasks notification."""
        if self.has_started_day and not self.get_open_tasks():
            inappnotification_type = InAppNotificationType.objects.get(slug="create-todo-tasks")
            self.check_send_notification(inappnotification_type)
            print("It's time to add some to-do tasks and get productive!")

    def check_send_forgot_end_day(self):
        """Check and send forgot-end-day tasks notification."""
        if self.has_started_day and not self.has_ended_day:
            inappnotification_type = InAppNotificationType.objects.get(slug="forgot-end-day")
            self.check_send_notification(inappnotification_type)
            print('Have you forgotten to take "End-Day" action?')

    def check_send_pending_tasks_complete_notification(self):
        """Check and send pending-tasks-complete tasks notification."""
        if self.has_started_day and not self.get_today_closed_tasks():
            inappnotification_type = InAppNotificationType.objects.get(slug="pending-tasks-complete")
            self.check_send_notification(inappnotification_type)
            print("You have pending tasks to complete today")

    def check_send_congrats_end_day_notification(self):
        """Check and send pending-tasks-complete tasks notification."""
        if self.has_started_day and self.get_today_closed_tasks():
            inappnotification_type = InAppNotificationType.objects.get(slug="congrats-end-day")
            self.check_send_notification(inappnotification_type)
            print("Good Job! You've achieved plenty today :)")
            from utils.helpers import validate_assign_reward

            validate_assign_reward(
                instance_id=str(self.uid),
                instance_type="Member",
                slug="congrats-end-day",
                member_id=str(self.uid),
                user_id=self.user.id,
                network_id=str(self.network.uid),
            )

    def get_grouped_tasks(self):
        """Grouped tasks"""
        tasks = self.get_open_tasks().order_by("-created")
        today_tasks = self.get_open_tasks_today()
        all_tasks = [t.title for t in today_tasks]
        data = {"present": today_tasks}
        for t in tasks:
            if t.title not in all_tasks:
                if t.one_off and t.one_off > datetime.today():
                    future = data.get("future", [])
                    future.append(t)
                    data["future"] = future
                elif t.is_past:
                    pasts = data.get("past", [])
                    pasts.append(t)
                    data["past"] = pasts
                # elif t.one_off and t.one_off.date() == datetime.today().date():
                #     present = data.get("present", [])
                #     present.append(t)
                #     data["present"] = present
            all_tasks.append(t.title)
        return data

    def get_open_tasks_today(self):
        """Fetch users today's open tasks"""

        from issues.models import ToDo

        created_date = datetime.now()
        end_of_month = created_date + relativedelta(day=1, months=+1, days=-1)
        start_of_month = created_date + relativedelta(day=1)

        weekday = created_date.weekday()
        start_delta = timedelta(days=weekday)
        start_of_week = created_date - start_delta
        end_of_week = start_of_week + timedelta(days=5)
        queryset = self.get_open_tasks()
        filter_conditions = [
            Q(
                created__date=created_date.date(),
                repeat_cycle=ToDo.RepeatCycles.DAILY.value,
            )
            | Q(
                one_off__date=created_date.date(),
                repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
            )
            | Q(
                open_date__range=[start_of_month, end_of_month],
                repeat_cycle=ToDo.RepeatCycles.MONTHLY.value,
            )
            | Q(
                open_date__range=[start_of_week, end_of_week],
                repeat_cycle=ToDo.RepeatCycles.WEEKLY.value,
            )
        ]
        queryset = queryset.filter(reduce(lambda a, b: a & b, filter_conditions)) if filter_conditions else queryset
        queryset = queryset.distinct().order_by("status", "estimated_time", "one_off", "repeat_cycle", "folder")
        return list(queryset)

    def get_start_tasks(self):
        now = self.member_localized_time
        if self.is_working_day:
            if self.reminder_task_email_sent_time and self.reminder_task_email_sent_time.date() == now.date():
                return []
            elif now.hour == self.network_work_start_hour:
                self.get_reminders_last_sent["task_email"] = now
                self.task_reminder_last_sent = self.get_reminders_last_sent
                self.save()
                qs = self.get_open_tasks().values_list("title", flat=True).distinct()
                self.fetch_send_task_reminder_mail()
                return list(qs)
        return []

    def fetch_send_task_reminder_mail(self):
        """Send tasks email."""
        from networks.tasks import send_task_reminder_mail

        send_task_reminder_mail.delay(member_id=self.pk)

    @cached
    def get_member_role_info(self, user):
        return self.member_role.role.summarized_for_user(user, self)

    @cached
    def get_member_based_services(self, network):
        services = None
        if NetworkRole.objects.filter(network=network, role_id=self.member_role.role_id).exists():
            cr = NetworkRole.objects.filter(network=network, role_id=self.member_role.role_id)[0]
            service_list = self.network.service.all().values("slug", "name")
            services = [
                {"name": i["name"], "slug": i["slug"]}
                for i in cr.service.all().values("slug", "name")
                if i in service_list
            ]
            return services


    @property
    def plm_collection(self):
        from folders.models import Folder
        return (
            Folder.objects.filter(
                network=self.network, 
                collection_type=Folder.CollectionTypes.PLM_KNOWLEDGE_BASE.value, 
                custom_privacy__icontains=self.user_id
            ).first()
        )

    def create_plm_collection(self):
        from folders.models import Folder

        Folder.objects.create_plm_collection(self.network, self.user)
    
    # def save(self, *args, **kwargs):
    #     """
    #     Before saving, check if the twin field was removed.
    #     If removed, delete all related AI conversations.
    #     """
    #     if self.pk and Member.objects.filter(pk=self.pk).exists():  # Ensure the instance already exists
    #         old_instance = Member.objects.filter(pk=self.pk).first()
    #         if old_instance.twin and not self.twin:
    #             from personal_ai.models import MyTwinConversation
    #             MyTwinConversation.objects.filter(member=self).delete()  # Delete all conversations

    #     super().save(*args, **kwargs)  


class ChannelBaseManager(models.Manager):
    """Filter objects that are Promotions"""

    def get_queryset(self):
        return super(ChannelBaseManager, self).get_queryset().exclude(archived=True)


class ArchivedManager(models.Manager):
    def get_queryset(self):
        return super(ArchivedManager, self).get_queryset().exclude(archived=False)


class ChannelQuerySet(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        channel_ct = ContentType.objects.get_for_model(Channel)
        return self.extra(
            select=SortedDict(
                [
                    (
                        "channel_member_id",
                        "select cm.uid from networks_channelmember as cm inner join \
                            networks_member ON cm.member_id = networks_member.uid \
                            and networks_member.user_id=%s and cm.channel_id=networks_channel.uid limit 1",
                    ),
                    (
                        "rel_muted",
                        "select uid from notifications_usercontentnotification where \
                            notifications_usercontentnotification.content_uid=networks_channel.uid \
                            and notifications_usercontentnotification.content_type_id=%s \
                            and notifications_usercontentnotification.user_id=%s limit 1",
                    ),
                ]
            ),
            select_params=(user.pk, channel_ct.pk, user.pk),
        )

    def fulltext(self, string):
        """Add SQL to do a full-text lookup on the tsvector fields"""
        # If the string is empty, then do nothing
        if not string:
            return self

        return self.annotate(search=SearchVector("name", "description")).filter(
            Q(search=SearchQuery(string)) | Q(description__icontains=string) | Q(name__icontains=string)
        )


class ChannelManagerQuerySet(ChannelQuerySet):
    def get_query_set(self):
        return ChannelQuerySet(self.model, using=self._db)


class Channel(models.Model, CacheableMixin):

    # objects = BaseManager.from_queryset(ChannelQuerySet)()

    objects = ChannelBaseManager.from_queryset(ChannelQuerySet)()
    archived_objects = ArchivedManager.from_queryset(ChannelQuerySet)()
    all_objects = models.Manager.from_queryset(ChannelQuerySet)()

    class AccessTypes(CustomEnum):
        Open = 0
        Closed = 1
        Hidden = 2
        Secret = 3
        External = 4

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey(Network, related_name="networks", on_delete=models.CASCADE)
    moderator = models.ForeignKey(User, related_name="channel_moderator", on_delete=models.CASCADE)
    access = models.IntegerField(default=0, choices=AccessTypes.as_user_friendly())
    created = models.DateTimeField(auto_now_add=True)
    logo = models.ForeignKey(
        Upload,
        related_name="channel_logo",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    share_url = models.URLField(max_length=255, blank=True, null=True)
    archived = models.BooleanField(default=False)
    ai_team_analysis_date = models.DateTimeField(null=True, blank=True)
    ai_team_analysis = models.TextField(null=True, blank=True)

    def __str__(self):
        return self.name

    @property
    @cached
    def serialized_data(self):
        from networks.serializers import ChannelSerializer

        return ChannelSerializer(instance=self).data

    @property
    # @cached
    def member_count(self):
        return ChannelMember.objects.filter(channel=self, state=ChannelMember.States.Active.value).count()

    # @cached
    def get_memberships(self, user):
        return ChannelMember.objects.filter(member__user=user, channel=self).first()

    @property
    def post_count(self):
        from posts.models import Post

        return Post.objects.filter(channel=self).count()

    @property
    # @cached
    def request_count(self):
        return ChannelMember.objects.filter(channel=self, state=ChannelMember.States.Requested.value).count()

    @property
    # @cached
    def user_ids(self):
        return self.channel_member.filter(state=ChannelMember.States.Active.value).values_list(
            "member__user__username", flat=True
        )

    @property
    # @cached
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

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

    @property
    # @cached
    def get_admins(self):
        admins = list(
            ChannelMember.objects.filter(channel=self, type=ChannelMember.Types.Admin.value).values_list(
                "member__user__username", flat=True
            )
        )
        if self.moderator.username not in admins:
            admins.append(self.moderator.username)
        return admins

    @property
    @cached
    def simplified(self):
        return {
            "uid": str(self.uid),
            "name": self.name,
            "admins": self.get_admins,
            "access": self.access,
        }


class ChannelMemberQueryset(QuerySet):
    def weighted_by_type(self):
        """Add weights to the query and sort by them"""
        return self.extra(
            select=SortedDict(
                [
                    (
                        "weight_type",
                        "case when networks_subnetwork_member.type=%d then 1.0 when \
                networks_subnetwork_member.type=%d then 2.0 else 3.0 end"
                        % (
                            ChannelMember.Types.Admin.value,
                            ChannelMember.Types.Normal.value,
                        ),
                    )
                ]
            ),
        )


class ChannelMember(models.Model, CacheableMixin):
    class States(CustomEnum):
        Requested = 0
        Active = 1
        Rejected = 2

    class Types(CustomEnum):
        Normal = 0
        Admin = 1

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    channel = models.ForeignKey(Channel, related_name="channel_member", on_delete=models.CASCADE)
    member = models.ForeignKey(Member, related_name="member", on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    state = models.IntegerField(default=1, choices=States.as_user_friendly())
    type = models.IntegerField(default=0, choices=Types.as_user_friendly())

    objects = BaseManager.from_queryset(ChannelMemberQueryset)()

    @property
    # @cached
    def member_type(self):
        mtype = self.Types.to_slug(self.type)
        if self.channel.moderator_id == self.member.user_id:
            mtype = "admin"
        return mtype

    @property
    @cached
    def serialized_data(self):
        from networks.serializers import ChannelMemberSerializer

        return ChannelMemberSerializer(instance=self).data

    def create_inappnotifications(self, inappnotification_type, user=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.member.network,
        )
        msg.save()


class UserActivityLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(null=True, blank=True)
    post = models.ForeignKey("posts.Post", null=True, blank=True, on_delete=models.CASCADE)
    tasks_uids = ArrayField(models.CharField(max_length=50), null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=['network', 'user', 'end_time']),
        ]

    @property
    def member(self):
        return Member.objects.filter(user=self.user, network=self.network).first()

    @property
    def working_hours(self):
        if self.end_time:
            time_diff = self.end_time - self.start_time
            total_hours = time_diff.seconds // 3600
            total_minutes = (time_diff.seconds // 60) % 60
            if len(str(total_minutes)) == 1:
                total_minutes = "0%s" % total_minutes
            total_time = "%s.%s" % (total_hours, total_minutes)
            if total_time == "0.00" and self.member:
                if self.end_day_activity_log:
                    text_worked = re.findall(
                        r"(\d+.\d+)",
                        self.end_day_activity_log.end_day_properties["textWorked"],
                    )
                    total_time = text_worked[0] if text_worked else "0"
            return total_time
        return "0"

    @property
    def member(self):
        return Member.objects.filter(user=self.user, network=self.network).first()

    def create_inappnotifications(self, inappnotification_type):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=self.user,
            network=self.network,
        )
        msg.save()

    @property
    def end_day_activity_log(self):
        return (
            ActivityLog.objects.filter(
                member=self.member,
                network=self.network,
                created__date=self.start_time.date(),
                activity_type=ActivityLog.ActivityType.END_DAY.value,
            )
            .order_by("-created")
            .first()
        )

    @property
    def all_tasks_uids(self):
        if not self.tasks_uids and self.end_day_activity_log:
            return self.end_day_activity_log.tasks_uids
        return self.tasks_uids

    @property
    def total_tasks(self):
        count = 0
        today = timezone.now().date() # This is a property on a model, can't get user timezone easily. Using server's today.
        for log in UserActivityLog.objects.filter(
            network=self.network, user=self.user, start_time__date=today
        ):
            count += len(log.tasks_uids) if log.tasks_uids else 0
        if self.end_day_activity_log and self.end_day_activity_log.tasks_uids:
            count = (
                len(self.end_day_activity_log.tasks_uids)
                if len(self.end_day_activity_log.tasks_uids) > count
                else count
            )
        return count


class NetworkSSOConfig(models.Model):
    """Model to save sso connfigurtions of  networks"""

    # default_attrs = {'attr_user_permanent_id': 'name_id',
    #     'attr_username': 'name_id',
    #     'attr_email': 'name_id'}

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="sso_created_by")
    network = models.OneToOneField(Network, on_delete=models.CASCADE)
    provider_name = models.CharField(max_length=250)
    saml_url = models.URLField(max_length=500)
    saml_issuer_url = models.URLField(max_length=500)
    saml_certificate = models.TextField()
    attributes = models.JSONField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "{}-{}".format(self.network.name, self.provider_name)

    @classmethod
    def get_value_for_network(cls, network_uid):
        if cls.objects.filter(network_id=network_uid).exists():
            config = cls.objects.filter(network_id=network_uid).first()
            config_dict = {
                str(config.network_id): {
                    "entity_id": config.saml_issuer_url,
                    "url": config.saml_url,
                    "x509cert": config.saml_certificate.replace("\r", ""),
                }
            }
            if config.attributes:
                config_dict[str(config.network_id)].update(config.attributes)
            return config_dict
        return None


class Domain(models.Model):
    """network domains"""

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name="domain_created_by")
    network = models.ForeignKey(Network, on_delete=models.CASCADE)
    name = models.CharField(max_length=150, unique=True)
    verified = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "{}-{}".format(self.name, self.network.name)


class SCIMApplication(models.Model):
    """SCIM authenticated user and network relation"""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="scim_user")
    network = models.ForeignKey(Network, on_delete=models.CASCADE, related_name="scim_network")
    invite = models.BooleanField(default=False)
    refresh_token = models.TextField(null=True, blank=True)
    expiry = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return "{}-{}".format(self.user_id, self.network.name)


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


def push_to_queue(body, queue="socketio-queue"):
    import pika
    from django.conf import settings

    parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
    connection = pika.BlockingConnection(parameters)

    channel = connection.channel()

    channel.queue_declare(queue=queue, durable=True, exclusive=False, auto_delete=False)
    channel.basic_publish(exchange="", routing_key=queue, body=body)

    connection.close()


def send_verification(instance):
    from users.serializers import UserSerializer

    profile = instance.user.profile
    profile.delete_from_cache()
    instance.delete_from_cache()
    data = UserSerializer(instance=instance.user, network=instance.network).data
    membership = {}
    membership["formatted_role"] = instance.formatted_role
    membership["primary_role"] = instance.primary_role
    membership["member_id"] = str(uuid.UUID(str(instance.uid)))
    data["membership"] = membership

    body = json.dumps({"type": "verification", "user": data}, cls=UUIDEncoder)
    push_to_queue(body)


def notify_verification(sender, instance, created, raw, **kwargs):
    if (instance._Member__original_state != instance.state) and (instance.state == Member.States.Active.value):
        send_verification(instance)


post_save.connect(notify_verification, sender=Member, dispatch_uid="member_post_save")


@receiver(pre_delete, sender=Member)
def membership_removal_cleanup(sender, instance, using, **kwargs):
    member = instance

    body = json.dumps({"type": "member-delete", "memberId": str(member.uid)})

    push_to_queue(body)

    system = User.objects.filter(username="system").get()

    other_admin = (
        Member.objects.filter(network=member.network, type=Member.Types.Admin.value).exclude(uid=member.uid).first()
        or system
    )

    if member.network.admin == member.user and other_admin == system:
        member.network.admin = other_admin
    from folders.models import Folder

    Folder.objects.filter(network=member.network, user=member.user).update(user=system)
    member_owned_channels = Channel.all_objects.filter(moderator=member.user, network=member.network)
    if not member.network.admin == member.user:
        member_owned_channels.update(moderator=member.network.admin)
    else:
        member_owned_channels.update(moderator=system)

    ChannelMember.objects.filter(member=member).delete()

    delete_user_info_from_mongo.delay(member.user_id, str(member.network_id))
    create_user_identity_in_mongo.delay(member.user_id, insert=False)


@receiver(pre_delete, sender=ChannelMember)
def membership_removal_cleanup(sender, instance, using, **kwargs):
    from networks.tasks import update_visible_contents_of_channel

    update_visible_contents_of_channel.delay(str(instance.channel_id), instance.member.user_id)


def update_channel_member(sender, instance, created, raw, **kwargs):
    from networks.tasks import update_visible_contents_of_channel
    from utils.helpers import update_visible_users_with_member_creation

    update_visible_users_with_member_creation.delay(str(instance.member_id), str(instance.channel_id))


def assign_welcome_tasks_new_member(sender, instance, created, raw, **kwargs):
    """Create welcome tasks for new network member or admin."""

    if created and instance.network:
        from posts.models import Post, Category
        from networks.tasks import add_member_to_mailchimp

        if instance.type == Member.Types.Admin.value or instance.network.admin == instance.user:
            post = Post(
                author=instance.user,
                network=instance.network,
                commentable=True,
                shareable=True,
                state=Post.States.ACTIVE.value,
                welcome_post=True,
                category=Category.objects.get(slug="recommendations"),
            )
            post.title = "Welcome to Peerbie! 🎉"
            body = [
                "Welcome to Peerbie! 🎉",
                "We're excited to have you join our community, and we're here to help you make the most of your experience.",
                "To get started, we've put together a few resources and key actions for you:",
                "Check out our quick 'Peerbie Solutions' video series to explore how our platform streamlines collaboration, boosts productivity, and enhances workflows.",
                "These short videos showcase real-world applications to help you get started effortlessly.",
                "Watch them here: https://youtube.com/playlist?list=PLnC-HIYYbPoqvB4_vPs3IEzzAe9PrJVPo&si=GiLvlo5TUx-4SstX",
                "2. Visit Peerbie Academy 🎓 Dive deeper into Peerbie's features and functionalities by exploring our Peerbie Academy.",
                "Here, you'll find comprehensive articles, guides, and tips to help you master the platform and enhance your collaboration experience.",
                "Start learning now: http://www.peerbie.com",
                "3. Schedule a Demo Call 📞 For a personalized walkthrough and answers to your questions, schedule a demo call with one of our experts.",
                "This one-on-one session will help you better understand how Peerbie can benefit your team and organization."
                "Book your demo here: http://www.peerbie.com",
                "4. Invite Your Teammates 🤝 Maximize the potential of Peerbie by inviting your teammates to join the platform.",
                "Collaborate, communicate, and share information seamlessly with your colleagues to foster a culture of innovation and productivity.",
                "Send invites here: %s" % instance.network.share_url,
                "We're committed to supporting you every step of the way."
                "If you have any questions or need assistance, feel free to reach out. We're always here to help!",
                "Happy collaborating! 🚀",
                "Your friends at Peerbie",
            ]
            post.body = "\n".join(body)
            try:
                if instance.member_role.role.default_content_privacy:
                    resp = instance.role_details
                    post.content_privacy = {
                        instance.member_role.role.default_content_privacy: resp[
                            instance.member_role.role.default_content_privacy
                        ]
                    }
            except:
                pass
            # if member.member.all().count() == 1:
            #     post.channel = member.member.first().channel
            post.save()
            post.summarized = post.get_serialized_data
            post.update_related_counts
            post.save()

            instance.network.pinned_post = post
            post.save()

        add_member_to_mailchimp.delay(str(instance.uid))

    if instance.twin:
        if not instance.plm_collection:
            instance.create_plm_collection()

        # if instance.type == Member.Types.Admin.value or instance.network.admin == instance.user:
        #     from issues.tasks import create_assign_admin_tasks
        #     create_assign_admin_tasks.delay(instance.uid)
        #     print(f'creating admin tasks for {instance.network.name} {instance.user.username}')
        # else:
        #     from issues.tasks import create_assign_member_tasks
        #     create_assign_member_tasks.delay(instance.uid)
        #     print(f'creating user tasks for {instance.network.name} {instance.user.username}')

    # if instance.joined > timezone.now() - timedelta(days=5):
    #     if instance.todolist_id:

    # else:
    #     print("updated")


class DigitalTwin(models.Model):
    class Status(CustomEnum):
        DISABLED = 0
        ENABLED = 1
        PENDING = 2
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey(Network, related_name="twins", on_delete=models.CASCADE)
    name = models.CharField(max_length=200, null=True)
    status = models.IntegerField(default=0, choices=Status.as_user_friendly())
    ai_conf = models.JSONField(
        null=True,
        blank=True,
        help_text=(
            "Configuration for AI integration. Example: "
            '{"api_key": "your_api_key_here", "domain": "domain name"}'
        ),
    )
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    

    
post_save.connect(assign_welcome_tasks_new_member, sender=Member)
post_save.connect(update_channel_member, sender=ChannelMember)


