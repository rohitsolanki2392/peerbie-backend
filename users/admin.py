# coding: utf-8
import copy
import csv

# import json
import uuid
from datetime import datetime, timedelta
import dateutil.parser as dparser

from django.shortcuts import render
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from django.contrib import admin
from django.conf import settings
from django.db.models.signals import post_save

# from django.contrib.contenttypes.models import ContentType
from django.utils import translation

# from django.core.mail import EmailMessage
# from django.contrib.sites.models import Site
# from collections import OrderedDict
from django.utils.html import mark_safe

# from django import forms
from django.contrib.auth.forms import UserChangeForm
from django.http import HttpResponse

from django.core.exceptions import ValidationError
from geo.models import City, Country
from payments.models import Transaction

from utils.helpers import admin_url_for_object
from django.urls import path
from django.db.models import Q

# from taggit.forms import TagWidget
from relationships.models import Relationship
from users.models import (
    AIAgentConfiguration,
    AIAgentType,
    Profile,
    UserAddress,
    Work,
    Education,
    ContactInformation,
    Family,
    Club,
    Tag,
    NetworkLeave,
    IdentityProvider,
    PartnerStackProfile,
)

from users.forms import BulkUploadForm, CSVGenerateForm
from users.models import create_profile, create_signup_credit
from networks.models import Member, Network, notify_verification
from network_settings.models import Department, SubscriptionTemplate, MemberRole, Role

from .filters import JoinedDateFilter, SignUpFilter, RecentActivityFilter

from utils.helpers import update_role_details


# from djcelery.models import (TaskState, WorkerState, PeriodicTask, IntervalSchedule, CrontabSchedule)

THUMBNAIL_SIZES = getattr(settings, "THUMBNAIL_SIZES", [112])
DEFAULT_FROM_EMAIL = getattr(settings, "DEFAULT_FROM_EMAIL")
IMPORT_EMAIL_RECIPIENTS = getattr(settings, "IMPORT_EMAIL_RECIPIENTS")
DAILY_EMAIL_SLUG = "dailyEmail"
DEFAULT_CITY_NAME = "Sacramento"
DEFAULT_STATE_CODE = "US.CA"
DEFAULT_COUNTRY_CODE = "US"

USER_EMAIL_SLUG = [
    "weeklyEmail",
    "accountEmail",
    "news-update-email",
    "dailyEmail",
    "new-points-email",
    "exclusive-deal-follow-email",
    "exclusive-event-email",
]

USER_NOTIFICATION_SLUG = [
    "freePush",
    "flashPush",
    "bookmarked-deal-expiry-push",
    "new-points-push",
    "exclusive-event-push",
    "exclusive-deal-follow-push",
    "dailyPush",
    "membership-approved-user",
    "membership-approved-merchant",
    "news-update-push",
    "post-like-push",
    "post-comment-push",
    "post-flag-push",
    "post-comment-like-push",
    "post-bookmark-push",
]


EMAIL_SLUG_FOR_DISABLE = [
    "event-attendance-email",
    "weeklyEmail",
    "accountEmail",
    "news-update-email",
    "dailyEmail",
    "new-points-email",
    "exclusive-deal-follow-email",
    "exclusive-event-email",
    "group-weekly-email",
]

NOTIFICATION_SLUG_FOR_DISABLE = [
    "post-like-push",
    "event-attendance-push",
    "post-comment-push",
    "post-flag-push",
    "post-bookmark-push",
    "post-comment-like-push",
    "deal-redeem-push",
    "event-flag-push",
    "freePush",
    "flashPush",
    "dailyPush",
    "bookmarked-deal-expiry-push",
    "new-points-push",
    "exclusive-deal-follow-push",
    "exclusive-event-push",
    "bookmarked-deal-expiry-push",
    "exclusive-deal-follow-push",
    "bookmarked-deal-expiry-push",
    "new-points-push",
    "membership-approved-user",
    "membership-approved-merchant",
    "news-update-push",
    "question-comment-push",
    "question-flag-push",
    "question-bookmark-push",
    "question-comment-like-push",
]

MERCHANT_EMAIL_SLUG = ["event-attendance-email"]

MERCHANT_NOTIFICATION_SLUG = [
    "post-like-push",
    "event-attendance-push",
    "post-comment-push",
    "post-flag-push",
    "post-bookmark-push",
    "post-comment-like-push",
    "question-comment-push",
    "question-flag-push",
    "question-bookmark-push",
    "question-comment-like-push",
]

GROUP_NOTIFICATION_SLUG = []

GROUP_EMAIL_SLUG = ["group-weekly-email"]


class ImageInline(admin.TabularInline):
    model = Profile.images.through
    extra = 0
    raw_id_fields = ["upload"]


# class ProfileForm(forms.ModelForm):
#     class Meta:
#         model = Profile
#         fields = '__all__'
#         widgets = {
#             'tags': TagWidget(attrs={"style": "width:500px"}),
#         }

#     def __init__(self, *args, **kwargs):
#         super(ProfileForm, self).__init__(*args, **kwargs)
#         self.fields['language'].queryset = self.fields['language'].queryset.filter(
#             id__in=self.fields['language'].queryset.filter(
#                 support=True, closest__isnull=False).values_list('closest_id', flat=True))


class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user_username",
        "user_email",
        "name",
        "user_link",
        "city",
        "user_pic",
        'is_ai_agent'
    )
    list_filter = ("gender", JoinedDateFilter, SignUpFilter, 'is_ai_agent')
    raw_id_fields = ["user", "city", "contact", "country", "images"]
    search_fields = ["user__email"]
    inlines = [ImageInline]
    # exclude = ('images',)
    # form = ProfileForm

    def name(self, obj):
        return "%s %s" % (obj.user.first_name, obj.user.last_name)

    def user_username(self, obj):
        return obj.user.username

    user_username.short_description = "username"

    def user_email(self, obj):
        return obj.user.email

    user_email.short_description = "email"

    def user_link(self, obj):
        return mark_safe('<a href="%s">Edit</a>' % admin_url_for_object(obj.user))

    user_link.allow_tags = True
    user_link.short_description = "user"

    def user_pic(self, obj):
        result = ""

        # If not images, just return
        if not obj.images.count():
            return result

        image = obj.images.all()[0]
        thumbnails = image.thumbnails
        result = "<a href='%s'>" % image.url

        # Find the first (smallest possible) thumbnail
        if thumbnails:
            for size in THUMBNAIL_SIZES:
                size = str(size)
                if size in thumbnails:
                    result += '<img src="%s">' % thumbnails[size]
                    break
        result += "</a>"

        return mark_safe(result)

    user_pic.allow_tags = True
    user_pic.short_description = "picture"


class RelationshipInline(admin.TabularInline):
    model = Relationship
    raw_id_fields = ("from_user", "to_user", "network")
    extra = 1
    fk_name = "from_user"


class PeerbieUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "name",
        "date_joined",
        "account_link",
        "is_staff",
        "is_active",
    )
    date_hierarchy = "date_joined"
    search_fields = ("username", "email", "first_name", "last_name", "accounts__name")
    list_editable = ("is_active",)
    list_select_related = True
    UserAdmin.list_filter += (RecentActivityFilter,)

    inlines = [RelationshipInline]
    form = UserChangeForm

    def get_urls(self):
        urls = super(PeerbieUserAdmin, self).get_urls()

        bulk_upload_url = [
            path(
                "upload/",
                self.admin_site.admin_view(self.bulk_user_upload),
                name="bulk-user-upload",
            ),
            path(
                "generate-csv/",
                self.admin_site.admin_view(self.generate_csv),
                name="generate-csv",
            ),
            path(
                "export-csv/",
                self.admin_site.admin_view(self.export_csv),
                name="export-csv",
            ),
            path(
                "get-roles/",
                self.admin_site.admin_view(self.get_network_roles),
                name="get-network-roles",
            ),
            path(
                "get-channels/",
                self.admin_site.admin_view(self.get_network_channels),
                name="get-network-channels",
            ),
        ]
        return bulk_upload_url + urls

    def invalid_email(self, email):
        from django.core.validators import validate_email
        from django.core.exceptions import ValidationError

        try:
            validate_email(email)
            return False
        except ValidationError as e:
            print(e)
            return True

    def get_first_last_names(self, first_name="", last_name="", full_name=""):
        if first_name and last_name:
            return first_name, last_name
        elif full_name:
            return full_name.split()[0], " ".join(full_name.split()[1:])
        else:
            return first_name, last_name

    def get_username(self, first_name="", last_name="", email=""):

        if first_name and last_name:
            user_name = first_name + "." + last_name
        elif first_name or last_name:
            user_name = first_name + last_name
        else:
            user_name = email.split("@")[0]
        username = user_name[:28].lower()
        if User.objects.filter(username=username).exists():
            for i in range(1, 100):
                username = username + str(i)
                if User.objects.filter(username=username).exists():
                    username = user_name[:28].lower()
                    continue
                else:
                    break
        return username.lower()

    def name(self, obj):
        return "%s %s" % (obj.first_name, obj.last_name)

    def account_link(self, obj):
        if obj.accounts.all().exists():
            account = obj.accounts.all()[0]
            return mark_safe(
                '%s <a href="%s">(Edit)</a>'
                % (
                    account.name,
                    admin_url_for_object(account),
                )
            )
        else:
            return ""

    account_link.short_description = "account account"
    account_link.allow_tags = True

    def create_membership(self, network, user, role, row, level=None):
        row = dict(row)
        from network_settings.models import MemberRole  # , GROUP_ROLES, FIELD_NAME_MAP

        if "sex" in row:
            del row["sex"]

        if "DOB" in row:
            del row["DOB"]
        row = {
            k.strip().split("_")[0] + k.strip().split("_")[1].capitalize()
            if k in ["kid_sex", "kid_age"]
            else k: v
            for k, v in row.items()
        }

        if all(row.get(i) for i in ("location", "location_state")):
            location = City.objects.filter(
                name__iexact=row["location"], state__name__iexact=row["location_state"]
            )[0].uid
            row["location"] = location

        if all(row.get(i) for i in ("hometown", "hometown_state")):
            hometown = City.objects.filter(
                name__iexact=row["hometown"], state__name__iexact=row["hometown_state"]
            )[0].uid
            row["home_town"] = hometown

        if all(row.get(i) for i in ("grew_location", "grew_location_state")):

            grew_location = City.objects.filter(
                name__iexact=row["grew_location"],
                state__name__iexact=row["grew_location_state"],
            )[0].uid
            row["grewLocation"] = grew_location

        if row.get("department"):

            try:
                department_uid = uuid.UUID(str(row["department"]))
                row["department"] = department_uid
            except ValueError:
                department = Department.objects.filter(
                    name__iexact=row["department"]
                ).first()
                if not department:
                    department = Department.objects.filter(
                        name_tr=row["department"]
                    ).first()
                if department:
                    department = department.uid
                    row["department"] = department

        membership, created = Member.objects.get_or_create(network=network, user=user)
        if created:
            membership.joined = datetime.now()
            membership.state = Member.States.Active.value
            membership.validated = True
            member_role = MemberRole(role=role, content=membership)
            member_role.save()
            membership.member_role = member_role
            if level:
                membership.membership_level = level
            membership.save()
            membership.set_notification_controls

            membership.availability_status = row.get("availabilityStatus", "Available")
            membership.save()

        return membership

    def get_network_roles(self, request):
        from networks.models import Network

        from django.http import JsonResponse

        if request.is_ajax():
            try:
                network = Network.objects.get(uid=request.GET["network"])
                roles = [
                    {"name": str(i.name.encode("utf-8")), "id": i.id}
                    for i in network.roles.all()
                ]
                levels = [
                    {"name": str(i.name.encode("utf-8")), "id": i.uid}
                    for i in network.subscriptions.all()
                ]
            except Exception as e:
                print(e)
                roles = []
                levels = []
            response = {"roles": roles, "levels": levels}
            return JsonResponse(response, safe=False)

    def get_network_channels(self, request):
        from networks.models import Network, Channel

        from django.http import JsonResponse

        if request.is_ajax():
            try:
                network = Network.objects.get(uid=request.GET["network"])
                sub_networks = [
                    {"name": str(i.name), "uid": i.uid}
                    for i in Channel.objects.filter(network=network)
                ]

            except Exception as e:
                print(e)
                sub_networks = []
            response = {"sub_networks": sub_networks}
            return JsonResponse(response, safe=False)

    def generate_csv(self, request):
        from network_settings.models import GROUP_ROLES, Role
        from networks.models import Network, Channel
        import re

        form = CSVGenerateForm()
        context = {"form": form}
        if request.method == "POST":
            form = CSVGenerateForm(request.POST)
            if form.is_valid():
                network = request.POST["network"]
                sub_networks = request.POST.getlist("channel")
                role_id = request.POST["role"]
                level_id = request.POST.get("level")
                role = Role.objects.get(id=role_id)
                network_obj = Network.objects.get(uid=network)
                if (
                    level_id
                    and SubscriptionTemplate.objects.filter(uid=level_id).first()
                ):
                    level = SubscriptionTemplate.objects.get(uid=level_id)
                    network_name_modified = network_obj.name.replace(" ", "_")[:15]
                    filename = (
                        network_name_modified
                        + "_"
                        + role.slug
                        + "__"
                        + str(level.uid)
                        + ".csv"
                    )
                else:
                    network_name_modified = Network.objects.get(
                        uid=network
                    ).name.replace(" ", "_")[:15]
                    filename = network_name_modified + "_" + role.slug + ".csv"
                result = copy.deepcopy(GROUP_ROLES[role.slug])
                response = HttpResponse(content_type="text/csv")
                response["Content-Disposition"] = (
                    'attachment; filename="' + filename + '"'
                )

                writer = csv.writer(response, dialect="excel")
                filenames = [
                    "username",
                    "email_address",
                    "first_name",
                    "last_name",
                    "sex",
                    "DOB",
                    "country",
                    "role_name",
                    "state",
                ]
                # Membership values
                # State: (most important)
                # Subscription template and transaction related values
                # Membership level -subscription templates
                # Start date - transaction model
                # Renewal frequency - subscription template
                # Renew date (if not provided, it is calculated) - Transaction model
                # On Trial (defaults to Off) - Renewal Model
                subscription_fields = [
                    "membership_level",
                    "subscription_start_date",
                    "renewal_freequency",
                    "renewable_date",
                    "on_trial",
                ]
                filenames.extend(subscription_fields)

                for i in result:
                    if result[i]["key"] in ["grewLocation", "kidAge", "kidSex"]:
                        f = re.sub("([a-z])([A-Z])", r"\1 \2", result[i]["key"]).split()
                        f = "_".join([j.lower() for j in f])
                    else:
                        f = result[i]["key"]
                    if result[i]["key"] == "home_town":
                        f = "hometown"
                    filenames.append(f)
                if "location" in filenames:
                    filenames.append("location_state")

                if "hometown" in filenames:
                    filenames.append("hometown_state")
                for sub_network in Channel.objects.filter(uid__in=sub_networks):
                    filenames.append("channel: {0}".format(sub_network.name))

                values = [
                    "hello@peerbie.com",
                    "test@example.com",
                    "Dummy",
                    "User",
                    "m",
                    "12/29/1987",
                    "TR",
                    role.slug,
                ]

                # Member values
                values.append("/ ".join(item for item in Member.States.as_slugs()))

                # Subscription template and transaction related values
                # Membership level -subscription templates
                # Start date - transaction model
                # Renewal frequency - subscription template
                # Renew date (if not provided, it is calculated) - Transaction model
                # On Trial (defaults to Off) - Renewal Model
                subscription_fields_values = []
                subscriptions = network_obj.subscriptions.all()
                if subscriptions:
                    subscription_fields_values.append(
                        "/ ".join(
                            network_obj.subscriptions.all().values_list(
                                "name", flat=True
                            )
                        ).encode("utf-8")
                    )
                    subscription_fields_values.append("1/15/2020")
                    subscription_fields_values.append(
                        "/ ".join(
                            item[1]
                            for item in SubscriptionTemplate.RenewalFreequencies.as_slugs()
                        )
                    )
                    subscription_fields_values.append("2/15/2020")
                    subscription_fields_values.append(
                        "/ ".join(
                            item[1] for item in Transaction.TrialChoices.as_slugs()
                        )
                    )
                values.extend(subscription_fields_values)
                x = len(filenames) - len(values)
                for i in range(x):
                    values.append(None)

                writer.writerow(filenames)
                writer.writerow(values)
                return response
            else:
                context = {"form": form}
        return render(request, "admin/generate_csv.html", context)

    def bulk_user_upload(self, request):
        from django.http import HttpResponse
        from networks.models import Network, Member, Channel, ChannelMember
        from network_settings.models import NetworkRole
        from users.tasks import send_welcome_email

        if request.method == "POST":
            form = BulkUploadForm(request.POST, request.FILES)
            context = {"form": form}
            if form.is_valid():
                import csv
                import codecs

                is_external = form.cleaned_data.get("is_external", False)
                ext_channel_id = form.cleaned_data.get("channel")
                # if isinstance(ext_channel_id, list) and ext_channel_id:
                #     ext_channel_id = ext_channel_id[0]
                ext_channel = Channel.objects.filter(uid__in=ext_channel_id).first()

                # records = csv.reader(request.FILES['csv_file'])
                csv_file = form.cleaned_data["csv_file"]
                csv_file.open()

                try:
                    dialect = csv.Sniffer().sniff(csv_file.read(102400).decode("UTF-8"))
                    csv_file.seek(0)

                    # Use the detected delimiter
                    records = csv.DictReader(
                        codecs.iterdecode(form.cleaned_data["csv_file"], "utf-8"),
                        delimiter=dialect.delimiter
                    )
                except Exception as e:
                    raise ValidationError("Invalid CSV file format: " + str(e))

                file_name = csv_file.name
                file_name = file_name.split("__")[-1]
                membership_level_id = file_name.split(".")[0]
                membership_level = None

                if membership_level_id:
                    try:
                        membership_level_uuid = uuid.UUID(str(membership_level_id))
                        membership_level = SubscriptionTemplate.objects.filter(
                            uid=membership_level_uuid
                        ).first()
                    except ValueError:
                        membership_level = None

                existing_user_count = 0
                invalid_email_count = 0
                invalid_phone_count = 0
                added_user_count = 0
                added_member_count = 0
                added_channel_member_count = 0
                invalid_country_count = 0
                user_member_exist_count = 0
                invalid_channel_count = 0
                existing_channel_member_count = 0
                existing_users = []
                invalid_emails = []
                invalid_phoneno = []
                invalid_country = []
                invalid_channels = []
                user_member_exists = []
                should_send_welcome_email = form.cleaned_data.get("send_welcome_email")
                channel_names = [
                    key for key in records.fieldnames if key.startswith("channel")
                ]
                channel_dict = {}
                for channel in channel_names:
                    channel_name_stripped = channel.replace("channel: ", "")
                    if Channel.objects.filter(name=channel_name_stripped).exists():
                        channel_dict[channel] = Channel.objects.get(
                            name=channel_name_stripped
                        )
                    else:
                        invalid_channels.append(channel_name_stripped)
                        invalid_channel_count = invalid_channel_count + 1

                post_save.disconnect(
                    notify_verification, sender=Member, dispatch_uid="member_post_save"
                )

                for line in records:
                    # Skip empty lines
                    if not "".join(line.values()).strip():
                        continue
                    email = line["email_address"].lower().strip()
                    first_name, last_name = self.get_first_last_names(
                        first_name=line["first_name"], last_name=line["last_name"]
                    )
                    print ("email", email)
                    print("firstname", first_name)
                    print ("last_name", last_name)

                    username = line["username"].strip("+")

                    # should be country code US for USA
                    country = line["country"]
                    try:
                        country = Country.objects.get(code=country)
                        language = country.default_locale
                        if language:
                            translation.activate(language.code)
                    except:
                        country = None

                    if all(line.get(i) for i in ("location", "location_state")):
                        location = City.objects.filter(
                            name__iexact=line["location"],
                            state__name__iexact=line["location_state"],
                        )[0].uid
                        line["location"] = location

                    if all(line.get(i) for i in ("hometown", "hometown_state")):
                        hometown = City.objects.filter(
                            name__iexact=line["hometown"],
                            state__name__iexact=line["hometown_state"],
                        )[0].uid
                        line["home_town"] = hometown

                    if all(
                        line.get(i) for i in ("grew_location", "grew_location_state")
                    ):

                        grew_location = City.objects.filter(
                            name__iexact=line["grew_location"],
                            state__name__iexact=line["grew_location_state"],
                        )[0].uid
                        line["grewLocation"] = grew_location

                    if line.get("department"):
                        department = Department.objects.filter(
                            name__iexact=line["department"]
                        ).first()
                        if not department:
                            department = Department.objects.filter(
                                name_tr=line["department"]
                            ).first()
                        if department:
                            department = department.uid
                            line["department"] = department
                        else:
                            line.pop("department")

                    # values 'm' or 'f' is accepted
                    sex = line["sex"]

                    dob = line["DOB"]

                    if request.POST.get("network", None):
                        network = Network.objects.get(
                            uid=request.POST.get("network", None)
                        )
                        role = None
                        if "role_name" in line:
                            try:
                                role = NetworkRole.objects.get(
                                    role__slug__icontains=line["role_name"].strip(),
                                    network=network,
                                ).role
                            except:
                                role = None
                    else:
                        network = None
                    if line.get("manager"):
                        if network:
                            manager = line.get("manager")
                            if not self.invalid_email(manager):
                                manager = Member.objects.filter(user__username=manager, network=network).first()
                                if manager:
                                    line["manager"] = manager.pk
                                else:
                                    line.pop("manager")
                        else:
                            line.pop("manager")

                    if email and self.invalid_email(email):
                        invalid_email_count += 1
                        invalid_emails.append(
                            {
                                "line_no": records.line_num - 1,
                                "name": first_name + " " + last_name,
                                "email": email or "No email supplied",
                            }
                        )
                    elif not username:
                        invalid_phone_count += 1
                        invalid_phoneno.append(
                            {
                                "line_no": records.line_num - 1,
                                "name": first_name + " " + last_name,
                                "email": username or "No email supplied",
                            }
                        )
                    # elif not country:
                    #     invalid_country_count += 1
                    #     invalid_country.append({'line_no': records.line_num - 1,
                    #                             'name': first_name + ' ' + last_name,
                    #                             'country': country or 'No country supplied'})
                    elif User.objects.filter(username=username).exists():
                        user = User.objects.filter(username=username)[0]

                        membership = Member.objects.filter(
                            user=user, network=network
                        ).first()
                        if network and role:
                            if is_external:
                                role = Role.objects.filter(slug="external").first()
                            if not membership:
                                membership = self.create_membership(
                                    network, user, role, line, membership_level
                                )
                                added_member_count += 1
                            else:
                                member_role = MemberRole(role=role, content=membership)
                                member_role.save()
                                membership.member_role = member_role
                                membership.save()
                            print(line)
                            membership = update_role_details(membership, role, line)
                            membership.formatted_role = role.summarized_for_user(
                                membership.user, membership
                            )["formattedRole"]
                            membership.save()
                            if membership:
                                try:
                                    subs = SubscriptionTemplate.objects.get(
                                        name=line["membership_level"]
                                    )
                                    membership.membership_level = subs
                                    membership.save()
                                except Exception as e:
                                    print(e)

                                membership_state = line.get("state")
                                if membership_state in [
                                    i[1] for i in Member.States.as_slugs()
                                ]:
                                    membership.state = Member.States.from_slug(
                                        membership_state
                                    )
                                    membership.save()
                                subscription_start_date = line.get(
                                    "subscription_start_date"
                                )
                                renewal_freequency = line.get("renewal_freequency")
                                renewable_date = line.get("renewable_date")
                                on_trial = line.get("on_trial")
                                try:
                                    subscription_start_date = dparser.parse(
                                        subscription_start_date
                                    )
                                    renewal_freequency = SubscriptionTemplate.RenewalFreequencies.from_slug(
                                        renewal_freequency
                                    )
                                    try:
                                        if renewable_date and renewable_date != "":
                                            renewable_date = dparser.parse(
                                                renewable_date
                                            )
                                        else:
                                            if (
                                                renewal_freequency
                                                == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                                            ):
                                                renewable_date = (
                                                    subscription_start_date
                                                    + timedelta(days=30)
                                                )
                                            elif (
                                                renewal_freequency
                                                == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                                            ):
                                                renewable_date = (
                                                    subscription_start_date
                                                    + timedelta(days=365)
                                                )
                                        if isinstance(
                                            renewable_date, datetime
                                        ) and isinstance(
                                            subscription_start_date, datetime
                                        ):
                                            transaction = Transaction.objects.create(
                                                member=membership,
                                                start_date=subscription_start_date,
                                                renewable_date=renewable_date,
                                                amount=0,
                                                user_id=membership.user.id,
                                                currency_id="USD",
                                            )
                                            if on_trial and on_trial.lower() in [
                                                i[1]
                                                for i in Transaction.TrialChoices.as_slugs()
                                            ]:
                                                on_trial = (
                                                    Transaction.TrialChoices.from_slug(
                                                        on_trial
                                                    )
                                                )
                                                transaction.on_trial = on_trial
                                                transaction.save()
                                    except Exception as e:
                                        print(e)
                                except Exception as e:
                                    print(e)
                                # Create a membership for subnetwork with given subnetworks and user
                                if is_external:
                                    for channel in channel_dict:
                                        if line[channel] and line[channel].lower() in [
                                            "yes",
                                            "true",
                                        ]:
                                            if not ChannelMember.objects.filter(
                                                member=membership,
                                                channel=channel_dict.get(channel),
                                            ).exists():
                                                ChannelMember.objects.create(
                                                    member=membership,
                                                    channel=channel_dict.get(channel),
                                                )
                                                added_channel_member_count = (
                                                    added_channel_member_count + 1
                                                )
                                            else:
                                                existing_channel_member_count = (
                                                    existing_channel_member_count + 1
                                                )

                                elif is_external and ext_channel:
                                    (
                                        channel_mem,
                                        channel_mem_created,
                                    ) = ChannelMember.objects.get_or_create(
                                        member=membership, channel=ext_channel
                                    )
                                    if channel_mem_created:
                                        added_channel_member_count = (
                                            added_channel_member_count + 1
                                        )
                                    else:
                                        existing_channel_member_count = (
                                            existing_channel_member_count + 1
                                        )
                            existing_user_count += 1
                            existing_users.append(
                                {
                                    "line_no": records.line_num - 1,
                                    "name": first_name + " " + last_name,
                                    "email": username,
                                }
                            )
                        else:
                            user_member_exist_count += 1
                            user_member_exists.append(
                                {
                                    "line_no": records.line_num - 1,
                                    "name": first_name + " " + last_name,
                                    "email": username,
                                }
                            )
                    else:
                        user = User()
                        user.username = username
                        user.email = username
                        password = "welcome1"
                        if request.POST.get("password", None):
                            password = request.POST.get("password", None)
                        user.set_password(password)
                        user.first_name = first_name
                        user.last_name = last_name
                        user.save()

                        # disconnect post_save signal to do separate actions
                        post_save.disconnect(
                            create_profile,
                            sender=User,
                            dispatch_uid="users.models.create_profile",
                        )
                        post_save.disconnect(
                            create_signup_credit,
                            sender=User,
                            dispatch_uid="users.models.create_signup_credit",
                        )

                        user.last_login = None
                        user.save()

                        # connect post_save again
                        post_save.connect(
                            create_profile,
                            sender=User,
                            dispatch_uid="users.models.create_profile",
                        )
                        post_save.connect(
                            create_signup_credit,
                            sender=User,
                            dispatch_uid="users.models.create_signup_credit",
                        )

                        if ContactInformation.objects.filter(
                            Q(user_contact__user__isnull=True),
                            Q(email=user.username) | Q(phone1=user.username),
                        ).exists():
                            contact = ContactInformation.objects.filter(
                                Q(user_contact__user__isnull=True),
                                Q(email=user.username) | Q(phone1=user.username),
                            )[0]
                        else:
                            contact = ContactInformation(
                                first_name=user.first_name, last_name=user.last_name
                            )
                            if user.username.isdigit():
                                contact.phone1 = user.username
                            if user.email:
                                contact.email = user.email
                        if user.first_name:
                            contact.first_name = user.first_name
                        if user.last_name:
                            contact.last_name = user.last_name
                        contact.save()
                        profile = Profile.objects.filter(user=user).first()
                        if not profile:
                            profile = Profile(user=user)
                        profile.contact = contact
                        profile.is_validated = False
                        profile.user_platform = "BULK"
                        profile.country = country
                        city = City.objects.filter(
                            country=country, timezone__isnull=False
                        ).first()
                        if city:
                            profile.timezone = city.timezone.name

                        if dob:
                            try:
                                profile.dob = datetime.strptime(dob, "%m/%d/%Y").date()
                            except:
                                try:
                                    profile.dob = datetime.strptime(
                                        dob, "%m/%d/%y"
                                    ).date()
                                except:
                                    pass
                        if sex.lower() == "f":
                            profile.gender = Profile.Genders.FEMALE.value
                        elif sex.lower() == "m":
                            profile.gender = Profile.Genders.MALE.value

                        profile.save()
                        membership = Member.objects.filter(
                            user=user, network=network
                        ).first()
                        if network and role:
                            if not membership:
                                membership = self.create_membership(
                                    network, user, role, line, membership_level
                                )
                                added_member_count += 1
                            else:
                                if is_external:
                                    role = Role.objects.filter(slug="external").first()
                                member_role = MemberRole(role=role, content=membership)
                                member_role.save()
                                membership.member_role = member_role
                                membership.save()
                            membership = update_role_details(membership, role, line)
                            membership.formatted_role = role.summarized_for_user(
                                membership.user, membership
                            )["formattedRole"]
                            membership.save()
                            try:
                                subs = SubscriptionTemplate.objects.get(
                                    name=line["membership_level"]
                                )
                                membership.membership_level = subs
                                membership.save()
                            except Exception as e:
                                print(e)

                            membership_state = line.get("state")
                            if membership_state in [
                                i[1] for i in Member.States.as_slugs()
                            ]:
                                membership.state = Member.States.from_slug(
                                    membership_state
                                )
                                membership.save()
                            subscription_start_date = line.get(
                                "subscription_start_date"
                            )
                            renewal_freequency = line.get("renewal_freequency")
                            renewable_date = line.get("renewable_date")
                            on_trial = line.get("on_trial")
                            try:
                                subscription_start_date = dparser.parse(
                                    subscription_start_date
                                )
                                renewal_freequency = (
                                    SubscriptionTemplate.RenewalFreequencies.from_slug(
                                        renewal_freequency
                                    )
                                )
                                try:
                                    if renewable_date and renewable_date != "":
                                        renewable_date = dparser.parse(renewable_date)
                                    else:
                                        if (
                                            renewal_freequency
                                            == SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                                        ):
                                            renewable_date = (
                                                subscription_start_date
                                                + timedelta(days=30)
                                            )
                                        elif (
                                            renewal_freequency
                                            == SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                                        ):
                                            renewable_date = (
                                                subscription_start_date
                                                + timedelta(days=365)
                                            )
                                    if isinstance(
                                        renewable_date, datetime
                                    ) and isinstance(subscription_start_date, datetime):
                                        transaction = Transaction.objects.create(
                                            member=membership,
                                            start_date=subscription_start_date,
                                            renewable_date=renewable_date,
                                            amount=0,
                                            user_id=membership.user.id,
                                            currency_id="USD",
                                        )
                                        if on_trial and on_trial.lower() in [
                                            i[1]
                                            for i in Transaction.TrialChoices.as_slugs()
                                        ]:

                                            on_trial = (
                                                Transaction.TrialChoices.from_slug(
                                                    on_trial
                                                )
                                            )
                                            transaction.on_trial = on_trial

                                            transaction.save()
                                except Exception as e:
                                    print(e)
                            except Exception as e:
                                print(e)
                            if membership:
                                if not is_external:
                                    for channel in channel_dict:
                                        if line[channel] and line[channel].lower() in [
                                            "yes",
                                            "true",
                                        ]:
                                            if not ChannelMember.objects.filter(
                                                member=membership,
                                                channel=channel_dict.get(channel),
                                            ).exists():
                                                ChannelMember.objects.create(
                                                    member=membership,
                                                    channel=channel_dict.get(channel),
                                                )
                                                added_channel_member_count = (
                                                    added_channel_member_count + 1
                                                )
                                            else:
                                                existing_channel_member_count = (
                                                    existing_channel_member_count + 1
                                                )
                                elif is_external and ext_channel:
                                    (
                                        channel_mem,
                                        channel_mem_created,
                                    ) = ChannelMember.objects.get_or_create(
                                        member=membership, channel=ext_channel
                                    )
                                    if channel_mem_created:
                                        added_channel_member_count = (
                                            added_channel_member_count + 1
                                        )
                                    else:
                                        existing_channel_member_count = (
                                            existing_channel_member_count + 1
                                        )

                        added_user_count += 1
                post_save.connect(
                    notify_verification, sender=Member, dispatch_uid="member_post_save"
                )
                translation.activate("en")
                from django.template import loader
                import time

                date_string = time.strftime("%Y-%m-%d-%H-%M-%S")

                response = HttpResponse(content_type="text/plain")
                response["Content-Disposition"] = (
                    "attachment; filename=bulkuser-" + date_string + ".log"
                )
                t = loader.get_template("admin/bulk_user_upload_success.txt")

                c = {
                    "existing_user_count": existing_user_count,
                    "invalid_email_count": invalid_email_count,
                    "invalid_phone_count": invalid_phone_count,
                    "added_user_count": added_user_count,
                    "invalid_country_count": invalid_country_count,
                    "user_member_exist_count": user_member_exist_count,
                    "existing_users": existing_users,
                    "invalid_emails": invalid_emails,
                    "invalid_phoneno": invalid_phoneno,
                    "invalid_country": invalid_country,
                    "user_membership_already_exists": user_member_exists,
                    "added_member_count": added_member_count,
                    "invalid_channel_count": invalid_channel_count,
                    "invalid_channels": invalid_channels,
                    "added_channel_member_count": added_channel_member_count,
                    "existing_channel_member_count": existing_channel_member_count,
                }
                response.write(t.render(c))
                # if Site.objects.filter(domain__icontains='staging').exists():
                #     subject = "Staging: User Import summary"
                # else:
                #     subject = "User Import summary"

                # email = EmailMessage(subject,response.content,DEFAULT_FROM_EMAIL,IMPORT_EMAIL_RECIPIENTS)
                # email.send()
                return response
            else:
                return render(request, "admin/bulk_user_upload.html", context)
        else:
            form = BulkUploadForm()
            context = {"form": form}
            return render(request, "admin/bulk_user_upload.html", context)

    def export_csv(self, request):
        filename = "PeerbieUsers.csv"
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="' + filename + '"'

        columns = "UserID|Name|Surname|Email|Phone|Created|Last Login|Workspace(s)|Subscription Plan|Department|Title|Role|Registered Method (Email, Gmail, Apple, Phone)|Registered Platforms (IOS, Android, Web)"
        columns = [i.strip() for i in columns.split("|")]

        writer = csv.writer(response, dialect="excel")
        writer.writerow(columns)

        users = (
            User.objects.filter(is_active=True)
            .select_related(
                "profile",
            )
            .prefetch_related(
                "social_auth",
                "network_member__network",
                "network_member__network__network_current_plan",
            )
        )
        network_sub = {}
        department_data = {}
        social_auth_data = {}
        for user in users:
            profile = user.profile
            if user.id in social_auth_data:
                social_reg_method = social_auth_data[user.id]
            else:
                social_auth = user.social_auth.first()
                social_reg_method = None
                if social_auth:
                    if "google" in social_auth.provider:
                        social_reg_method = "Google"
                    else:
                        social_reg_method = "Apple"
                social_auth_data[user.id] = social_reg_method

            reg_method = "Email" if not user.username.isdigit() else "Phone"
            if social_reg_method:
                reg_method = social_reg_method

            memberships = user.network_member.all()
            for membership in memberships:
                network = membership.network
                if str(network.uid) in network_sub:
                    subscription = network_sub[str(network.uid)]
                else:
                    subscription = (
                        network.subscription_template.name
                        if network.subscription_template
                        else None
                    )
                    network_sub[str(network.uid)] = subscription

                department = None
                role_details = membership.role_details
                if (
                    role_details
                    and role_details.get("department")
                    and role_details.get("department") != "None"
                ):
                    if role_details.get("department") in department_data:
                        department = department_data[role_details.get("department")]
                    else:
                        department = (
                            Department.objects.filter(
                                uid=role_details.get("department")
                            )
                            .values_list("name", flat=True)
                            .first()
                        )
                        department_data[role_details.get("department")] = department

                data = [
                    user.id,
                    profile.get_full_name,
                    user.last_name,
                    user.email,
                    profile.phone_number,
                    str(user.date_joined),
                    str(user.last_login),
                    network.name,
                    subscription,
                    department,
                    "",
                    membership.primary_role,
                    reg_method,
                    profile.user_platform,
                ]

                writer.writerow(data)

        return response


class UserAddressAdmin(admin.ModelAdmin):
    list_display = ("start", "end")
    raw_id_fields = ("address",)


class WorkAdmin(admin.ModelAdmin):
    list_display = ("name", "title", "current", "user", "department")
    raw_id_fields = (
        "user",
        "location",
        "department",
    )


class EducationAdmin(admin.ModelAdmin):
    list_display = ("name", "current", "user", "department")
    raw_id_fields = (
        "user",
        "department",
    )


class FamilyAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "relationship")
    raw_id_fields = ("user",)


class ClubAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "level", "joined")
    raw_id_fields = ("user",)


class UserInline(admin.TabularInline):
    model = ContactInformation.imported_users.through
    extra = 1
    raw_id_fields = ["user"]
    verbose_name = "User"
    verbose_name_plural = "Users having this contact"


class ContactInformationAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "email", "phone1")
    exclude = ("imported_users",)
    inlines = (UserInline,)


class NetworkLeaveAdmin(admin.ModelAdmin):
    pass


def dd_email_preview(request):
    import collections
    from django.shortcuts import render
    from datetime import datetime, timedelta
    from posts.models import Post

    # from events.models import Event
    # from offers.models import Offer
    from generic.models import Welcome
    from users.models import ContactInformation, Profile

    # from networks.models import Network, Member
    from django.contrib.contenttypes.models import ContentType
    from django.db.models import Q
    from users.tasks import send_daily_digest_email

    data_selection_period = getattr(settings, "DATA_SELECTION_PERIOD", 24)

    date = datetime.utcnow() + timedelta(hours=-data_selection_period)

    network_types = {
        0: "School",
        1: "University",
        2: "Community",
        3: "Neighborhood",
        4: "Clubs",
        5: "Enterprise",
        6: "Public",
    }

    network_names = {"Enterprise": "WORK", "Clubs": "Memberships"}
    username = request.GET["username"]
    send = int(request.GET.get("send", 0))
    if not User.objects.filter(username=username).exists():
        return HttpResponse("No user found with this username")
    user = User.objects.get(username=username)
    user_data = collections.OrderedDict()
    profile = Profile.objects.get(user=user)
    user_data["Friends and Family"] = collections.OrderedDict()
    contact_info = ContactInformation.objects.filter(imported_users=user)

    members_count = Profile.objects.filter(
        contact__in=contact_info, user__date_joined__gte=date
    ).count()
    if members_count:
        user_data["Friends and Family"]["memberss"] = members_count, None

    welcome_count = Welcome.objects.filter(
        content_type=ContentType.objects.get_for_model(ContactInformation),
        content_uid=profile.contact.uid,
        created__gte=date,
    ).count()
    if welcome_count:
        user_data["Friends and Family"]["welcomes"] = welcome_count, None

    post_count = Post.objects.filter(
        custom_privacy__contains=user.id,
        created__gte=date,
        content_type=ContentType.objects.get_for_model(ContactInformation),
    ).count()
    if post_count:
        posts = Post.objects.filter(
            custom_privacy__contains=user.id,
            created__gte=date,
            content_type=ContentType.objects.get_for_model(ContactInformation),
        )[:5]
        user_data["Friends and Family"]["posts"] = post_count, posts

    # event_count = Event.objects.filter(custom_privacy__contains=user.id, created__gte=date,
    #                                    content_type=ContentType.objects.get_for_model(ContactInformation)).count()
    # if event_count:
    #     events = Event.objects.filter(custom_privacy__contains=user.id, created__gte=date,
    #                                   content_type=ContentType.objects.get_for_model(ContactInformation))[:5]
    #     user_data['Friends and Family']['events'] = event_count, events

    # classified_count = Offer.objects.filter(custom_privacy__contains=user.id, created__gte=date,
    #                                         content_type=ContentType.objects.get_for_model(ContactInformation)).count()
    # if classified_count:
    #     classifieds = Offer.objects.filter(custom_privacy__contains=user.id, created__gte=date,
    #                                        content_type=ContentType.objects.get_for_model(ContactInformation))[:5]
    #     user_data['Friends and Family']['classifieds'] = classified_count, classifieds

    if not user_data["Friends and Family"]:
        del user_data["Friends and Family"]

    for m in user.network_member.filter(
        network__ios_app_url__isnull=True, network__and_app_url__isnull=True
    ).order_by("network__network_type"):
        has_content = True
        network = m.network
        # if not profile.has_enabled_dd(network):
        #     continue
        network_name = network_types[network.network_type]
        if network_name in network_names:
            network_name = network_names[network_name]
        if network_name not in user_data:
            user_data[network_name] = []

        d = {network: {}}

        members_count = network.member_networks.filter(joined__gte=date).count()
        if members_count:
            d[network].update({"members": (members_count, None)})

        welcome_count = Welcome.objects.filter(
            content_type=ContentType.objects.get_for_model(Network),
            content_uid=network.uid,
            created__gte=date,
        ).count()
        if welcome_count:
            d[network].update({"welcomes": (welcome_count, None)})

        post_count = (
            Post.objects.filter(network=network, created__gte=date)
            .filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | m.content_privacy_conditions
                | Q(custom_privacy__icontains=user.id)
            )
            .exclude(type__slug="recommendations")
            .count()
        )
        if post_count:
            posts = (
                Post.objects.filter(network=network, created__gte=date)
                .filter(
                    Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                    | m.content_privacy_conditions
                    | Q(custom_privacy__icontains=user.id)
                )
                .exclude(type__slug="recommendations")
            )
            d[network].update({"posts": (post_count, posts)})

        recommentation_count = (
            Post.objects.filter(network=network, created__gte=date)
            .filter(
                Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                | m.content_privacy_conditions
                | Q(custom_privacy__icontains=user.id)
            )
            .filter(type__slug="recommendations")
            .count()
        )
        if recommentation_count:
            recommentations = (
                Post.objects.filter(network=network, created__gte=date)
                .filter(
                    Q(content_privacy__isnull=True, custom_privacy__isnull=True)
                    | m.content_privacy_conditions
                    | Q(custom_privacy__icontains=user.id)
                )
                .filter(type__slug="recommendations")
            )
            d[network].update(
                {"recommentations": (recommentation_count, recommentations)}
            )

        if any(d.values()):
            user_data[network_name].append(d)
        else:
            has_content = False

        if (not user_data[network_name]) or not has_content:
            del user_data[network_name]

    if user_data:
        context = {
            "user_data": user_data,
        }
        if send:
            send_daily_digest_email(context, str(user.email))
        return render(request, "email/daily_digest.html", context)


class TagAdmin(admin.ModelAdmin):
    raw_id_fields = ["user"]


class IdentityProviderAdmin(admin.ModelAdmin):
    raw_id_fields = ["user", "network"]

    list_display = ("user", "network", "provider")


class AIAgentTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


class AIAgentConfigurationAdmin(admin.ModelAdmin):
    list_display = ("agent_type", "api_url", "modified")
    list_filter = ("agent_type",)
    search_fields = ("agent_type__name",)
    raw_id_fields = ("agent_type",)


admin.site.register(Profile, ProfileAdmin)
admin.site.register(UserAddress, UserAddressAdmin)
admin.site.register(Work, WorkAdmin)
admin.site.register(Education, EducationAdmin)
admin.site.unregister(User)
# admin.site.register(NotificationType, NotificationTypeAdmin)
admin.site.register(User, PeerbieUserAdmin)
# admin.site.register(InAppNotificationType, InAppNotificationTypeAdmin)
# admin.site.register(InAppNotifications, CustomInAppNotificationsAdmin)
admin.site.register(Club, ClubAdmin)
admin.site.register(Family, FamilyAdmin)
admin.site.register(ContactInformation, ContactInformationAdmin)
admin.site.register(Tag, TagAdmin)
admin.site.register(NetworkLeave, NetworkLeaveAdmin)
admin.site.register(IdentityProvider, IdentityProviderAdmin)




admin.site.register(AIAgentType, AIAgentTypeAdmin)
admin.site.register(AIAgentConfiguration, AIAgentConfigurationAdmin)


admin.site.register(PartnerStackProfile)
# admin.site.unregister(WorkerState)
# admin.site.unregister(IntervalSchedule)
# admin.site.unregister(CrontabSchedule)
# admin.site.unregister(PeriodicTask)