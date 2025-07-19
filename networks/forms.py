# import string
import copy
import requests
from django.conf import settings
from datetime import datetime

# from decimal import Decimal
from django import forms
from django.utils.html import mark_safe
from django.utils.translation import ugettext as _

# from django.contrib import admin

from django.contrib.gis.geos import Point
from django.contrib.auth.models import User, Group
from django.shortcuts import get_object_or_404
from django.db.models.signals import post_save

# from utils.forms.widgets.location import LocationFormField
from users.models import create_signup_credit
from networks.models import Network, Member, Channel
from network_settings.models import (
    Contributor,
    Role,
    GROUP_ROLES,
    Department,
    Service,
    Location,
    Checkin,
    SavedLocation,
    LocationCategory,
    AvailabilityChoice,
)
from api.exceptions import ErrorBadRequest
from uploads.models import Upload
from uploads.fields import MultipleUploadField
from geo.models import City, State, Country, Address, GeoDataSource, Timezone
from posts.models import Category as PostCategory

DATA_SOURCE = GeoDataSource.from_code("geonames")
MULTIPLE_ACCOUNT_ENABLED_EMAILS = getattr(
    settings, "MULTIPLE_ACCOUNT_ENABLED_EMAILS", []
)


class NetworkForm(forms.Form):

    name = forms.CharField(max_length=120, required=False, initial="")
    # short_name = forms.CharField(max_length=15, required=False, initial='')
    logo = MultipleUploadField(max_uids=1, required=False)
    validation_value = forms.CharField(max_length=250, required=False)
    coverage = forms.ChoiceField(
        choices=Network.CoverageTypes.as_user_friendly(),
        initial=Network.CoverageTypes.Local.value,
        required=False,
    )
    api_request_state = forms.ChoiceField(
        choices=Network.ApiRequestStates.as_user_friendly(),
        initial=Network.ApiRequestStates.Open.value,
        required=False,
    )
    points_table_privacy = forms.ChoiceField(
        choices=Network.PointsTablePrivacyChoices.as_user_friendly(),
        # initial=Network.PointsTablePrivacyChoices.Team.value,
        required=False,
    )
    sharability = forms.BooleanField(required=False, initial=False)
    welcome = forms.BooleanField(required=False, initial=False)
    timezone = forms.CharField(max_length=50, required=False, initial="")
    reminder_settings = forms.CharField(widget=forms.Textarea, required=False)
    website = forms.URLField(required=False)
    latitude = forms.FloatField(min_value=-90.0, max_value=90.0, required=False)
    longitude = forms.FloatField(min_value=-180.0, max_value=180.0, required=False)
    about = forms.CharField(max_length=150, required=False, initial="")
    title = forms.CharField(max_length=100, required=False)
    static_locations = forms.BooleanField(required=False, initial=False)
    list_locations = forms.BooleanField(required=False, initial=False)
    status_change_notification = forms.BooleanField(required=False, initial=False)
    quick_messages = forms.BooleanField(required=False, initial=False)

    company_size = forms.CharField(max_length=50, required=False)
    company_goals = forms.CharField(max_length=500, required=False)

    FIELD_NAME_MAP = {
        "name": "name",
        # 'short_name': 'short_name',
        "validation_value": "validation_value",
        "coverage": "coverage",
        "api_request_state": "api_request_state",
        "sharability": "sharability",
        "welcome": "welcome",
        "timezone": "timezone",
        "reminder_settings": "reminder_settings",
        "website": "website",
        "about": "about",
        "title": "title",
        "quick_messages": "quick_messages",
        "static_locations": "static_locations",
        "list_locations": "list_locations",
        "points_table_privacy": "points_table_privacy",
        "status_change_notification": "status_change_notification",
        "company_size": "company_size",
        "company_goals": "company_goals"
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            if field_name not in ["email", "first_name", "last_name"]:
                self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(NetworkForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    # def clean_points_table_privacy(self):
    #     import ipdb;ipdb.set_trace()
    #     privacy = self.cleaned_data.get('points_table_privacy')
    #     print(self.cleaned_data)
    #     try:
    #         privacy = int(privacy)
    #     except ValueError:
    #         privacy = Network.PointsTablePrivacyChoices.from_slug(privacy)
    #     return privacy

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(NetworkForm, self).clean()
        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        timezone = cleaned_data.get("timezone")
        if timezone and not Timezone.objects.filter(name=timezone).exists():
            raise forms.ValidationError("Invalid timezone sent")
        return cleaned_data

    # def parse_address(self, network):
    #     """
    #     Creates an Address instance and attach address to the network.
    #     """
    #     data = self.cleaned_data
    #     address = None
    #     street_1 = data.get('addressStreet1') if data.get('addressStreet1') else data.get('addressstreet1', None)
    #     street_2 = data.get('addressStreet2') if data.get('addressStreet2') else data.get('addressstreet2', '')
    #     city_name = data.get('addressCity') if data.get('addressCity') else data.get('addresscity', None)
    #     state_name = data.get('addressState') if data.get('addressState') else data.get('addressstate', None)
    #     zipcode = data.get('addressZip') if data.get('addressZip') else data.get('addresszip', None)
    #     country = Country.objects.get(code='US')
    #     try:
    #         if street_1 or street_2 or city_name or state_name or zipcode:
    #             if not street_1:
    #                 raise forms.ValidationError(_('Address Line 1 is required'))
    #             if not city_name:
    #                 raise forms.ValidationError(_('City is required'))
    #             if not state_name:
    #                 raise forms.ValidationError(_('State is required'))
    #             if not zipcode:
    #                 raise forms.ValidationError(_('ZipCode is required'))
    #         else:
    #             return network
    #         try:
    #             state = self.get_state(state_name)
    #         except:
    #             raise forms.ValidationError(_('Invalid State.'))
    #         try:
    #             city = self.get_city(city_name, state)
    #         except:
    #             raise forms.ValidationError(_('Invalid City.'))
    #         if not Postcode.objects.filter(code=zipcode, country=country).exists():
    #             raise forms.ValidationError(_('Invalid ZipCode : %s') % zipcode)

    #         if Address.objects.filter(street1=street_1, street2=street_2, city=city, postcode=zipcode).exists():
    #             address = Address.objects.filter(street1=street_1, street2=street_2, city=city, postcode=zipcode)[0]
    #         else:
    #             address = Address()
    #             address.street1 = string.capwords(street_1)
    #             address.street2 = string.capwords(street_2)
    #             address.city = city
    #             address.postcode = zipcode
    #             address.source = DATA_SOURCE
    #             address.save()

    #     except Exception as exc:
    #         raise ErrorBadRequest(exc.message)
    #     network.address = address
    #     return network

    def set_network_point(self, network):
        latitude = self.cleaned_data.get("latitude", None)
        longitude = self.cleaned_data.get("longitude", None)

        if latitude and longitude:
            network.point = Point(longitude, latitude)
        else:
            if network.coverage == Network.CoverageTypes.Local:
                if network.city:
                    network.point = network.city.point
            elif network.coverage == Network.CoverageTypes.Region:
                if network.geostate:
                    network.point = network.geostate.point
        return network

    def copy_values(self, network):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present

            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                if cleaned_name == "city":
                    value = network.city
                if cleaned_name == "geostate":
                    value = network.geostate
                setattr(network, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(network, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(network, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            network = self.instance
        else:
            # Set sensible defaults if this is a newly created network
            network = Network()
        self.copy_values(network)

        return network

    def save_m2m(self, instance):
        """
        Attach images to the event.
        """
        try:
            images = self.data.getlist("logo") or self.data.getlist("images")
        except:
            images = self.data.get("images")

        # info_image_id = self.data.get('infoImage')
        if not images:
            return

        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore
        if not images:
            return

        for id in images:
            upload = Upload.objects.filter(uid=id).first()
            parent = get_object_or_404(Network, pk=instance.uid)
            parent.logo = upload
            parent.save()


class NetworkMemberForm(forms.Form):

    network = forms.CharField(required=False)
    expires = forms.DateTimeField(required=False)
    memberLevel = forms.CharField(required=False)
    memberInfo = forms.CharField(widget=forms.Textarea, required=False)
    deniedReason = forms.CharField(widget=forms.Textarea, required=False)
    state = forms.ChoiceField(
        choices=Member.States.as_user_friendly(),
        initial=Member.States.Pending.value,
        required=False,
    )

    FIELD_NAME_MAP = {
        "expires": "expires",
        "state": "state",
        # 'member_level': 'memberLevel',
        # 'member_info': 'memberInfo',
        # 'denied_reason': 'deniedReason',
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(NetworkMemberForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(NetworkMemberForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, member):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(member, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(member, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(member, field_name, value)

    def check_network_exists(self, member):
        network_uid = self.cleaned_data["network"]
        if network_uid:
            try:
                network = get_object_or_404(Network, pk=network_uid)
                member.network = network
            except Exception as exc:
                raise ErrorBadRequest(exc.message)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            member = self.instance
        else:
            # Set sensible defaults if this is a newly created network
            member = Member()

        # Save values to the network
        self.copy_values(member)
        self.check_network_exists(member)
        return member


class ContributorForm(forms.Form):

    # network = forms.CharField(required=False)
    expires = forms.DateTimeField(required=False)
    memberInfo = forms.CharField(widget=forms.Textarea, required=False)
    state = forms.ChoiceField(
        choices=Contributor.States.as_user_friendly(),
        initial=Contributor.States.Pending.value,
        required=False,
    )
    weeklyEmail = forms.BooleanField(required=False, initial=True)

    FIELD_NAME_MAP = {
        "expires": "expires",
        "state": "state",
        "member_info": "memberInfo",
        "weekly_email": "weeklyEmail",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ContributorForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(ContributorForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, contributor):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(contributor, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(contributor, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(contributor, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            contributor = self.instance
        else:
            # Set sensible defaults if this is a newly created network
            contributor = Contributor()

        # Save values to the network
        self.copy_values(contributor)

        return contributor


class NetworkSignupForm(forms.Form):
    username = forms.RegexField(
        regex=r"^[\w.@+-]+$",
        max_length=30,
        label=_("Username"),
        error_messages={
            "invalid": _(
                "This value must contain only letters, numbers and underscores."
            )
        },
    )
    email = forms.EmailField(
        widget=forms.TextInput(attrs=dict(maxlength=75)), label=_("E-mail")
    )
    password = forms.CharField(
        widget=forms.PasswordInput(render_value=False),
        label=_("Password"),
        max_length=20,
        min_length=6,
        error_messages={
            "invalid": _("The password length should minimum of 6 and maximum of 20 .")
        },
    )
    firstName = forms.CharField(required=False, max_length=30)
    lastName = forms.CharField(required=False, max_length=30)
    network = forms.CharField(required=True)
    networkTypeOther = forms.CharField(max_length=60, required=False, initial="")
    networkType = forms.ChoiceField(
        choices=[
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ],
        initial=0,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)
        super(NetworkSignupForm, self).__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super(NetworkSignupForm, self).clean()
        username = cleaned_data.get("username")
        email = cleaned_data.get("email")
        multiple_account_enabled = email in MULTIPLE_ACCOUNT_ENABLED_EMAILS
        try:
            if User.objects.filter(username=username).exists():
                raise forms.ValidationError(_("Username already used."))
            if (
                Network.objects.filter(admin__email=email).exists()
                and not multiple_account_enabled
            ):
                raise forms.ValidationError(
                    _("Email Address has already registered with another Network.")
                )
        except Exception as exc:
            raise ErrorBadRequest(exc.message)
        return self.cleaned_data

    def create_user_account(self):
        username = self.cleaned_data["username"]
        password = self.cleaned_data["password"]
        email = self.cleaned_data["email"]
        first_name = self.cleaned_data.get("firstName", None)
        last_name = self.cleaned_data.get("lastName", None)

        post_save.disconnect(
            create_signup_credit,
            sender=User,
            dispatch_uid="users.models.create_signup_credit",
        )
        user = User.objects.create_user(username, email, password)
        if first_name:
            user.first_name = first_name
        if last_name:
            user.last_name = last_name
        user.save()
        user_group = Group.objects.get(name="Users")
        user_group.user_set.remove(user)
        user_group = Group.objects.get(name="Groups")
        user_group.user_set.add(user)
        post_save.connect(
            create_signup_credit,
            sender=User,
            dispatch_uid="users.models.create_signup_credit",
        )
        return user

    def create_network(self, user):
        # account_type = self.cleaned_data.get('accountType')
        network_type = self.cleaned_data.get("networkType")
        network = Network()
        network.admin = user
        # email = self.cleaned_data['email']
        # network.phone_number = self.cleaned_data['phone']
        network.name = self.cleaned_data["networknetwork"]
        # if account_type:
        #     network.account_type = account_type
        if network_type:
            network.network_type = network_type
        network.network_type_other = self.cleaned_data.get("networkTypeOther")
        return network

    def save(self):
        user = self.create_user_account()
        network = self.create_network(user)
        return network


class ChannelForm(forms.Form):

    description = forms.CharField(widget=forms.Textarea, required=False)
    access = forms.ChoiceField(
        choices=[
            (0, _("Open")),
            (1, _("Closed")),
            (2, _("Hidden")),
            (3, _("Secret")),
            (4, _("External")),
        ],
        initial=Channel.AccessTypes.Open.value,
        required=False,
    )
    name = forms.CharField(required=True, max_length=100)

    FIELD_NAME_MAP = {"name": "name", "description": "description", "access": "access"}

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(ChannelForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(ChannelForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, channel):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(channel, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(channel, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(channel, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            channel = self.instance
        else:
            # Set sensible defaults if this is a newly created channel
            channel = Channel()

        # Save values to the network
        self.copy_values(channel)
        return channel

    def save_m2m(self, instance):
        """
        Attach images to the event.
        """
        try:
            images = self.data.getlist("logo")
        except:
            images = self.data["logo"]

        # remove duplication without altering order
        images = [x for i, x in enumerate(images) if x not in images[i + 1 :]]
        # If there's nothing to do, ignore

        if not images:
            instance.logo = None
            instance.save()
            return

        for id in images:
            if Upload.objects.filter(uid=id).exists():
                upload = Upload.objects.filter(uid=id)[0]
                instance.logo = upload
                instance.save()


class StringWidget(forms.widgets.Input):
    def render(self, name, value, attrs=None, renderer=None):
        # Create a hidden field first
        hidden_field = forms.HiddenInput(attrs)
        return mark_safe("<p>%s</p>%s" % (value, hidden_field.render(value, attrs)))


class RoleAdminForm(forms.ModelForm):

    department = forms.CharField(required=False, widget=forms.HiddenInput())
    year_start = forms.CharField(required=False, widget=forms.HiddenInput())
    year_end = forms.CharField(required=False, widget=forms.HiddenInput())
    location = forms.CharField(required=False, widget=forms.HiddenInput())
    title = forms.CharField(required=False, widget=forms.HiddenInput())
    sex = forms.CharField(required=False, widget=forms.HiddenInput())
    dob = forms.CharField(required=False, widget=forms.HiddenInput())
    family_name = forms.CharField(required=False, widget=forms.HiddenInput())
    member_level = forms.CharField(required=False, widget=forms.HiddenInput())
    street_name = forms.CharField(required=False, widget=forms.HiddenInput())
    building_number = forms.CharField(required=False, widget=forms.HiddenInput())
    unit = forms.CharField(required=False, widget=forms.HiddenInput())
    move_in = forms.CharField(required=False, widget=forms.HiddenInput())
    profession = forms.CharField(required=False, widget=forms.HiddenInput())
    admin = forms.CharField(required=False, widget=forms.HiddenInput())
    grew_location = forms.CharField(required=False, widget=forms.HiddenInput())
    email = forms.CharField(required=False, widget=forms.HiddenInput())
    admin = forms.CharField(required=False, widget=forms.HiddenInput())
    kid_sex = forms.CharField(required=False, widget=forms.HiddenInput())
    kid_age = forms.CharField(required=False, widget=forms.HiddenInput())
    kid_age = forms.CharField(required=False, widget=forms.HiddenInput())
    home_town = forms.CharField(required=False, widget=forms.HiddenInput())
    class_name = forms.CharField(required=False, widget=forms.HiddenInput())
    company = forms.CharField(required=False, widget=forms.HiddenInput())
    field_of_expertise = forms.CharField(required=False, widget=forms.HiddenInput())
    industry = forms.CharField(required=False, widget=forms.HiddenInput())
    school = forms.CharField(required=False, widget=forms.HiddenInput())
    responsibility = forms.CharField(required=False, widget=forms.HiddenInput())
    university = forms.CharField(required=False, widget=forms.HiddenInput())
    club = forms.CharField(required=False, widget=forms.HiddenInput())
    neighbourhood = forms.CharField(required=False, widget=forms.HiddenInput())
    classmates = forms.CharField(required=False, widget=forms.HiddenInput())
    primary_role = forms.ChoiceField(required=False)
    default_content_privacy = forms.ChoiceField(required=False)
    manager = forms.CharField(required=False, widget=forms.HiddenInput())
    # workplace_today = forms.CharField(required=False, widget=forms.HiddenInput())
    default_role = forms.BooleanField()

    class Meta:
        model = Role
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super(RoleAdminForm, self).__init__(*args, **kwargs)
        instance = kwargs.get("instance")
        if instance:
            choices = [(None, "None"), (instance.slug, instance.slug)]
            default_content_privacy_choices = [
                ("all", "All"),
                (instance.slug, instance.slug),
            ]
            if instance.slug in GROUP_ROLES:
                result = copy.deepcopy(GROUP_ROLES[instance.slug])
                display = [
                    "model",
                    "filterable",
                    "visible",
                    "mandatory",
                    "related_fields",
                    "simple",
                    "CP",
                ]
                for item in result:
                    text = ""
                    for field in result[item]:
                        if field in display:
                            text += "<b> %s </b>: <em>%s </em><br>" % (
                                str(field),
                                str(result[item][field]),
                            )
                    self.fields[item].initial = text
                    self.fields[item].widget = StringWidget()
                    choices.append((item, item))
                    if result[item]["CP"]:
                        default_content_privacy_choices.append((item, item))
            self.fields["primary_role"].choices = choices
            self.fields[
                "default_content_privacy"
            ].choices = default_content_privacy_choices


class NetworkCreateForm(forms.Form):
    networkType = forms.ChoiceField(
        label="Network Type",
        choices=[
            (settings.CONFIGURATIONS[i]["value"], i.title())
            for i in settings.CONFIGURATIONS.keys()
        ],
        initial=0,
        required=False,
    )
    subType = forms.ChoiceField(label="Sub Type", required=False)
    name = forms.CharField(label="Name", max_length=120, required=True, initial="")
    admin = forms.IntegerField(label="Admin", required=False)
    phone_number = forms.CharField(
        label="Phone Number",
        max_length=15,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "90-1234567890"}),
    )
    state = forms.ChoiceField(
        label="State",
        choices=Network.States.as_user_friendly(),
        initial=Network.States.Draft.value,
        required=False,
    )
    verify = forms.BooleanField(initial=True, label="Verify")
    validation_value = forms.CharField(max_length=250, required=False)
    api_request_state = forms.ChoiceField(
        choices=Network.ApiRequestStates.as_user_friendly(),
        initial=Network.ApiRequestStates.Open.value,
        required=False,
        label="Api Request State",
    )
    company_size = forms.CharField(max_length=50, required=False)
    company_goals = forms.CharField(max_length=500, required=False)

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)

    FIELD_NAME_MAP = {
        "name": "name",
        "state": "state",
        "validation_value": "validation_value",
        "network_type": "networkType",
        "admin_id": "admin",
        "verified": "verify",
        "sub_type": "subType",
        "api_request_state": "api_request_state",
        "company_size": "company_size",
        "company_goals": "company_goals"
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(NetworkCreateForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

        d = []
        for i in settings.CONFIGURATIONS:
            d.extend(
                [
                    (settings.CONFIGURATIONS[i]["sub_type"][k]["value"], k)
                    for k in settings.CONFIGURATIONS[i]["sub_type"]
                ]
            )
        self.fields["subType"].choices = d

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(NetworkCreateForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, member):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(member, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(member, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(member, field_name, value)

    def clean_subType(self):
        slug = self.cleaned_data.get("subType", None)
        if slug:
            return float(slug)

    def save_m2m_relations(self, network):
        if network.network_type == 4:
            for post in PostCategory.objects.filter(slug__in=["general", "events"]):
                network.post_category.add(post)

            for service in Service.objects.filter(slug__in=["post", "event"]):
                network.service.add(service)

        elif network.network_type == 2:
            for role in Role.objects.filter(
                slug__in=["company", "non-profit-organization"]
            ):
                network.roles.add(role)

            for post in PostCategory.objects.filter(
                slug__in=[
                    "general",
                    "events",
                    "roommate",
                    "recommendations",
                    "buy-sell",
                    "questions",
                    "crime-safety",
                    "meeting",
                    "status",
                ]
            ):
                network.post_category.add(post)

            for service in Service.objects.filter(
                slug__in=["post", "event", "buy-sell", "recommend"]
            ):
                network.service.add(service)
        elif network.network_type == 5:
            for department in Department.objects.filter(
                network_type__icontains="enterprise"
            ):
                network.department.add(department)

            for role in Role.objects.filter(slug__in=["employee", "external"]):
                network.roles.add(role)

            for post in PostCategory.objects.filter(
                slug__in=[
                    "general",
                    "events",
                    "announcements",
                    "questions" "meeting",
                    "status",
                    "project",
                ]
            ):
                network.post_category.add(post)

            for service in Service.objects.filter(
                slug__in=[
                    "add-issue",
                    "post",
                    "event",
                    "question",
                    "recommend",
                    "video-conference",
                    "add-issue",
                    "add-task",
                ]
            ):
                network.service.add(service)
            network.notification_settings = Network.NotificationSettings.RELAVANT.value

        elif network.network_type == 3:
            for role in Role.objects.filter(
                slug__in=["company", "non-profit-organization", "resident"]
            ):
                network.roles.add(role)

            for post in PostCategory.objects.filter(
                slug__in=[
                    "general",
                    "recommendations",
                    "events",
                    "crime-safety",
                    "lost-found",
                ]
            ):
                network.post_category.add(post)

            for service in Service.objects.filter(
                slug__in=["post", "event", "buy-sell", "recommend"]
            ):
                network.service.add(service)
        elif network.network_type == 0:
            for role in Role.objects.filter(
                slug__in=["high_school_student", "high_school_alumni"]
            ):
                network.roles.add(role)

            for post in PostCategory.objects.filter(
                slug__in=["questions", "announcements", "general", "events"]
            ):
                network.post_category.add(post)

            for service in Service.objects.filter(slug__in=["post", "event"]):
                network.service.add(service)

        elif network.network_type == 1:
            for department in Department.objects.filter(
                network_type__icontains="university"
            ):
                network.department.add(department)

            for role in Role.objects.filter(slug__in=["student", "alumni", "faculty"]):
                network.roles.add(role)

            for post in PostCategory.objects.filter(
                slug__in=[
                    "general",
                    "internship",
                    "jobs",
                    "roommate",
                    "recommendations",
                    "events",
                    "buy-sell",
                    "questions",
                    "announcements",
                    "crime-safety",
                    "lost-found",
                ]
            ):
                network.post_category.add(post)

            for service in Service.objects.filter(
                slug__in=["post", "event", "buy-sell", "recommend", "question"]
            ):
                network.service.add(service)
            network.title = _("Trendy Locations")
            network.static_locations = False
            network.list_locations = True
            network.save()
        network.availability_choices.set(
            AvailabilityChoice.objects.filter(
                name__in=[
                    _("Available"),
                    _("Not Available"),
                    _("Do not contact me"),
                    _("Urgent matters only"),
                    _("Custom"),
                ]
            )
        )

        if network.sub_type and Department.objects.filter(network_type__icontains=network.get_sub_type).exists():
            network.department.set(
                Department.objects.filter(network_type__icontains=network.get_sub_type)
            )
        if network.sub_type == float("5.7"):
            network.department.set(
                Department.objects.filter(network_type__icontains="MUNCIPALITY")
            )
        if network.sub_type == float("5.2"):
            network.department.set(
                Department.objects.filter(network_type__icontains="NON_PROFIT")
            )
            service = Service.objects.get(slug="add-issue")
            network.service.remove(service)
            network.points_earning = False
            network.sharability = True
            network.static_locations = False
            network.list_locations = True
            network.title = "Locations"
            role = Role.objects.get(slug="volunteer")
            network.roles.add(role)
            network.save()

        if network.sub_type == float("5.0"):
            service = Service.objects.get(slug="add-customer")
            network.service.add(service)
            network.points_earning = True
            peerbie = Network.objects.get(uid="f1f72d60-33d7-448d-b3a0-8df514895727")
            for reward_trigger in peerbie.reward_trigger.all():
                network.reward_trigger.add(reward_trigger)
            network.save()

        if network.sub_type == float("5.8"):
            network.post_category.set(
                PostCategory.objects.filter(
                    slug__in=[
                        "announcements",
                        "i-need-help",
                        "new-goods-warehouse",
                        "suspicious-person",
                        "help-customer",
                        "project",
                    ]
                )
            )
            network.service.set(
                Service.objects.filter(
                    slug__in=[
                        "add-customer",
                        "add-issue",
                        "add-task",
                        "event",
                        "post",
                        "question",
                        "recommend",
                        "video-conference",
                    ]
                )
            )
            network.availability_choices.set(
                AvailabilityChoice.objects.filter(
                    name__in=[
                        _("At lunch break"),
                        _("At work"),
                        _("Custom"),
                        _("Not working now"),
                        _("On Break"),
                    ]
                )
            )
            network.points_earning = True
            network.status_change_notification = True
            network.points_table_privacy = True

        for cr in network.networkrole_set.all():
            for service in network.service.all():
                cr.service.add(service)
        network.save()

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            network = self.instance
        else:
            # Set sensible defaults if this is a newly created network
            network = Network()

        # Save values to the network
        self.copy_values(network)
        if str(network.network_type) == str(settings.CIRCLE_TYPE_ENTERPRISE):
            network.sharability = False
            network.save()
        if not network.name and network.name_tr:
            network.name = network.name_tr
        # network.save()
        # self.save_m2m_relations(network)
        return network


class LocationForm(forms.Form):
    venue_id = forms.CharField(required=True, max_length=100, label="Venue Id")
    category = forms.CharField(required=True, max_length=50, label="Category")
    name = forms.CharField(required=True, max_length=200, label="Name")
    address = forms.CharField(required=False, max_length=200, label="Address")
    city = forms.CharField(required=False, max_length=200, label="City")
    state = forms.CharField(required=False, max_length=200, label="State")
    postcode = forms.CharField(required=False, max_length=50, label="PostCode")
    country = forms.CharField(required=False, max_length=200, label="Country")
    cross_street = forms.CharField(required=False, max_length=200, label="Cross Street")
    latitude = forms.CharField(required=False, max_length=200, label="latitude")
    longitude = forms.CharField(required=False, max_length=200, label="longitude")
    image = forms.CharField(required=False, max_length=500, label="image")
    rating = forms.FloatField(
        min_value=0.0, max_value=10.0, required=False, label="Rating"
    )
    icon_url = forms.URLField(required=False, label="iconUrl")
    phone = forms.CharField(required=False, max_length=20, label="Phone Number")
    website = forms.URLField(required=False, label="Website")

    FIELD_NAME_MAP = {
        "name": "name",
        "venue_id": "venue_id",
        "category": "category",
        "rating": "rating",
        "phone": "phone",
        "website": "website",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(LocationForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(LocationForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def clean_category(self):
        """Sets the channel from a uid sent by the app"""
        category = self.cleaned_data.get("category", None)

        if category:
            if not LocationCategory.objects.filter(category_id=category).exists():
                raise forms.ValidationError(
                    _("'%s' is not a valid category") % category
                )
            else:
                category = LocationCategory.objects.filter(category_id=category).first()
        return category

    def copy_values(self, location):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(location, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(location, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(location, field_name, value)

    def save_address(self, location):
        data = self.cleaned_data
        country = state = None
        street_1 = data.get("address", "")
        street_2 = data.get("cross_street", "")
        city = data.get("city", None)
        state_name = data.get("state", None)
        postcode = data.get("postcode", "")
        country_name = data.get("country")
        if country_name and Country.objects.filter(name__iexact=country_name).exists():
            country = Country.objects.filter(name__iexact=country_name).first()
            if state_name:
                if State.objects.filter(
                    name__iexact=state_name, country=country
                ).exists():
                    state = State.objects.filter(
                        name__iexact=state_name, country=country
                    ).first()
                else:
                    state = State(country=country)
                    state.name = state_name
                    state.source = GeoDataSource.objects.get(code="system")
                    state.save()

        if state and country and city:
            if (
                city
                and City.objects.filter(
                    state=state, country=country, name__iexact=city
                ).exists()
            ):
                city = City.objects.filter(
                    state=state, country=country, name__iexact=city
                ).first()
            else:
                city = City(
                    state=state,
                    country=country,
                    name=city,
                    verified=False,
                    source=GeoDataSource.objects.get(code="system"),
                )
                city.save()
            if Address.objects.filter(
                street1=street_1, street2=street_2, city=city, postcode=postcode
            ).exists():
                address = Address.objects.filter(
                    street1=street_1, street2=street_2, city=city, postcode=postcode
                ).first()
            else:
                address = Address(
                    street1=street_1,
                    street2=street_2,
                    city=city,
                    postcode=postcode,
                    source=GeoDataSource.objects.get(code="system"),
                )
                address.save()

            location.address = address
        return location

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            location = self.instance
        else:
            # Set sensible defaults if this is a newly created location
            if Location.objects.filter(
                venue_id=self.cleaned_data.get("venue_id")
            ).exists():
                location = Location.objects.filter(
                    venue_id=self.cleaned_data.get("venue_id")
                ).first()
            else:
                location = Location()

        # Save values to the network
        if self.cleaned_data.get("longitude", None) and self.cleaned_data.get(
            "latitude", None
        ):
            location.point = Point(
                float(self.cleaned_data["longitude"]),
                float(self.cleaned_data["latitude"]),
            )

        self.copy_values(location)
        self.save_address(location)
        if self.cleaned_data.get("image"):
            location.image_urls = [self.cleaned_data.get("image")]
        return location

    def save_m2m(self, instance, user):
        """
        Attach images to the event.
        """
        image = self.data.get("image", None)
        if image:
            if image.startswith("http"):
                image = image.replace("categories_v2", "categories") + "64.png"
                if requests.get(image).status_code == 200:
                    instance.image = Upload.create_from_url(image, user)
            else:
                instance.image = Upload.objects.get(uid=image)
            instance.save()
        return instance

    def save_details(self, instance):
        if instance.venue_id:
            venue_details_url = (
                    "https://api.foursquare.com/v2/venues/%s?client_id=%s&client_secret=%s&v=20160830"
                    % (
                        instance.venue_id,
                        settings.FOUR_SQ_CLIENT_ID,
                        settings.FOUR_SQ_CLIENT_SECRET,
                    )
            )
            try:
                response = requests.get(venue_details_url)
                response.raise_for_status()
                resp = response.json()
            except requests.exceptions.RequestException as e:
                print(f"Error fetching venue details: {e}")
                return instance
            if "response" in resp and "venue" in resp["response"]:
                result = resp["response"]["venue"]
            else:
                return instance
            if "contact" in result and "phone" in result["contact"]:
                instance.phone = result["contact"]["phone"]
            instance.website = result.get("url", None)
            # Fetch photos
            photos_url = (
                    "https://api.foursquare.com/v2/venues/%s/photos?client_id=%s&client_secret=%s&v=20160830"
                    % (
                        instance.venue_id,
                        settings.FOUR_SQ_CLIENT_ID,
                        settings.FOUR_SQ_CLIENT_SECRET,
                    )
            )
            try:
                photos_response = requests.get(photos_url)
                photos_response.raise_for_status()
                photos_data = photos_response.json()
                if "response" in photos_data and "photos" in photos_data["response"]:
                    items = photos_data["response"]["photos"]["items"]
                    photo_urls = [
                        f"{item['prefix']}original{item['suffix']}" for item in items
                    ]
                    # Assuming you have a field to store these URLs
                    instance.image_urls = photo_urls  # You may need to convert it to string if it's a CharField
            except requests.exceptions.RequestException as e:
                print(f"Error fetching venue photos: {e}")
            instance.save()
        return instance


class LocationFormForCron(LocationForm):
    venue_id = forms.CharField(required=False, max_length=100, label="Venue Id")
    category = forms.CharField(required=False, max_length=50, label="Category")


    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            location = self.instance
        else:
            # Set sensible defaults if this is a newly created location
            if self.cleaned_data.get("venue_id") and Location.objects.filter(
                venue_id=self.cleaned_data.get("venue_id")
            ).exists():
                print("exists", self.cleaned_data.get("venue_id"), self.cleaned_data.get('name'))
                location = Location.objects.filter(
                    venue_id=self.cleaned_data.get("venue_id")
                ).first()
            else:
                location = Location()

        # Save values to the network
        if self.cleaned_data.get("longitude", None) and self.cleaned_data.get(
            "latitude", None
        ):
            location.point = Point(
                float(self.cleaned_data["longitude"]),
                float(self.cleaned_data["latitude"]),
            )

        self.copy_values(location)
        self.save_address(location)
        if self.cleaned_data.get("image"):
            location.image_urls = [self.cleaned_data.get("image")]
        return location
    
class CheckinForm(forms.Form):
    location = forms.CharField(required=True, max_length=36)
    rating = forms.IntegerField(required=False, initial=0)
    body = forms.CharField(required=True, max_length=250)
    checkInDate = forms.DateTimeField(required=False)
    checkOutDate = forms.DateTimeField(required=False)

    FIELD_NAME_MAP = {
        "rating": "rating",
        "location": "location",
        "body": "body",
        "checkin_date": "checkInDate",
        "checkout_date": "checkOutDate",
    }

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(CheckinForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean_location(self):
        "Validate the location"
        loc_uid = self.cleaned_data.get("location", "")

        # If we have a uid, make sure it exists or can be imported
        if loc_uid:
            if not Location.objects.filter(uid=loc_uid).exists():
                raise forms.ValidationError(_("Location '%s' does not exist") % loc_uid)

        return Location.objects.filter(uid=loc_uid).first()

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(CheckinForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def copy_values(self, checkin):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(checkin, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(checkin, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(checkin, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            checkin = self.instance
        else:
            # Set sensible defaults if this is a newly created checkin
            checkin = Checkin()
        # Save values to the checkin
        self.copy_values(checkin)
        if not self.cleaned_data.get("checkInDate"):
            checkin.checkin_date = datetime.utcnow()
        return checkin


class SavedLocationForm(forms.Form):

    network = forms.CharField(required=True, max_length=32)

    FIELD_NAME_MAP = {"network": "network"}

    def _load_initial(self):
        """Extract data from the instance into a dictionary"""
        for field_name, initial_name in self.FIELD_NAME_MAP.items():
            self.initial[initial_name] = getattr(self.instance, field_name)

    def __init__(self, *args, **kwargs):
        """Initiate the form as if it was a ModelForm"""
        self.instance = kwargs.pop("instance", None)

        # Do the normal initialization
        super(SavedLocationForm, self).__init__(*args, **kwargs)

        # Prepopulate if the user passes an instance
        if self.instance is not None:
            self._load_initial()

    def remove_empty_fields(self, cleaned_data):
        """
        Remove fields that aren't required, so we don't get empty strings
        where we should get other defaults.
        """
        crap = []
        for field_name in cleaned_data:
            required = field_name in self.fields and self.fields[field_name].required

            if (field_name not in self.data) and (not required):
                crap.append(field_name)

        for field_name in crap:
            del cleaned_data[field_name]

        return cleaned_data

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(SavedLocationForm, self).clean()

        # Make it squeaky clean and return
        cleaned_data = self.remove_empty_fields(cleaned_data)
        return cleaned_data

    def clean_network(self):
        "Validate the location"
        network = self.cleaned_data.get("network", None)

        # If we have a uid, make sure it exists or can be imported
        if network:
            if not Network.objects.filter(uid=network).exists():
                raise forms.ValidationError("Network '%s' does not exist" % network)
            else:
                network = Network.objects.get(uid=network)

        return network

    def copy_values(self, saved_location):
        """
        Iterate over all the fields and decide what to copy from where
        """

        for field_name, cleaned_name in self.FIELD_NAME_MAP.items():
            # Copy over values from cleaned_data if present
            if cleaned_name in self.cleaned_data:
                value = self.cleaned_data[cleaned_name]
                setattr(saved_location, field_name, value)
            # If initial is defined, reuse that value
            elif cleaned_name in self.initial:
                value = self.initial[cleaned_name]
                setattr(saved_location, field_name, value)
            # Worst case situation, just use the default
            elif cleaned_name in self.fields:
                value = self.fields[cleaned_name].initial
                setattr(saved_location, field_name, value)

    def save(self):
        # If there's a previous instance, reuse that
        if self.instance is not None:
            saved_location = self.instance
        else:
            # Set sensible defaults if this is a newly created saved_location
            saved_location = SavedLocation()

        # Save values to the network
        self.copy_values(saved_location)
        return saved_location


class StateChoiceField(forms.ChoiceField):
    def validate(self, value):
        # from geo.models import State
        if value and not value == "0":
            value = State.objects.filter(uid=value)
            if not value.exists():
                raise forms.ValidationError(_("Invalid choice"))


class CityChoiceField(forms.ChoiceField):
    def validate(self, values):
        # from geo.models import City
        for value in values:
            value = City.objects.filter(uid=value)
            if not value.exists():
                raise forms.ValidationError(_("Invalid choice"))


class CustomLocationForm(forms.Form):

    CHOICES = []
    name = forms.CharField(required=True, max_length=200, label="Name")
    phone = forms.CharField(required=False, max_length=20, label="Phone Number")
    website = forms.URLField(required=False, label="Website")
    country = forms.ChoiceField(
        required=True,
        choices=Country.objects.all().values_list("uid", "name"),
        label="Country",
    )
    state = StateChoiceField(
        choices=CHOICES,
        required=True,
        label="State",
        widget=forms.Select(
            attrs={"onchange": "generic_drop_down(this.id);", "class": "generic_select"}
        ),
    )
    city = CityChoiceField(
        choices=CHOICES,
        required=False,
        label="City",
        widget=forms.Select(
            attrs={"onchange": "generic_drop_down(this.id);", "class": "generic_select"}
        ),
    )
    address = forms.CharField(required=False, max_length=200, label="Address")
    postcode = forms.CharField(required=False, max_length=50, label="PostCode")
    crossStreet = forms.CharField(required=False, max_length=200, label="Cross Street")
    # latitude = forms.CharField(required=False, max_length=200, label='latitude')
    # longitude = forms.CharField(required=False, max_length=200, label='longitude')
    # image = forms.CharField(required=False, max_length=500, label='image')
    category = forms.ChoiceField(
        required=True,
        choices=LocationCategory.objects.all().values_list("uid", "name"),
        label="Category",
    )

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)