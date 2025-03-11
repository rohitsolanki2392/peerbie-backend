from django.contrib import admin
from django import forms
from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from django.http import HttpResponseRedirect
from django.contrib import messages

# from django.contrib.gis.geos import Point
# from utils.forms.widgets.location import LocationFormField
from .filters import CustomTypeFilter
from networks.filters import (
    JoinedDateFilter,
    PayTypeAccountUserFilter,
    LastSignInAccountUserFilter,
)
from network_settings.models import (
    Contributor,
    Department,
    Role,
    MemberRole,
    Service,
    Domain,
    School,
    Club,
    Location,
    Checkin,
    NetworkRole,
    SavedLocation,
    LocationCategory,
    SubscriptionTemplate,
    AvailabilityChoice,
)

from networks.models import Member, Network
from networks.forms import RoleAdminForm, CustomLocationForm

THUMBNAIL_SIZES = getattr(settings, "THUMBNAIL_SIZES", [112])


class ContributorAdmin(admin.ModelAdmin):

    search_fields = ["account__name"]
    list_display = ["industry", "email", "referred_by", "state", "joined"]
    list_filter = [
        "state",
        JoinedDateFilter,
        LastSignInAccountUserFilter,
        PayTypeAccountUserFilter,
    ]

    raw_id_fields = ["contributor", "referred_by_content_type"]
    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "industry",
                    "contributor",
                    "state",
                    "expires",
                    "joined",
                    "referred_by_content_type",
                    "referred_by_id",
                    "referred_by_member",
                ]
            },
        ),
        (
            "Advanced",
            {
                "fields": [
                    "membership_details",
                    "member_id",
                    "member_level",
                    "member_info",
                    "denied_reason",
                    "weekly_email",
                ]
            },
        ),
    )

    def email(self, obj):
        return obj.contributor.admin.email if obj.contributor else None

    def referred_by(self, obj):
        return_obj = None
        if obj.referred_by_id and obj.referred_by_id.replace(" ", ""):
            return_obj = obj.referred_object
        return return_obj


class DepartmentAdminForm(forms.ModelForm):
    CHOICES = (
        (
            "University",
            (
                ("university", "University"),
                ("COMMUNITY", "--Community"),
                ("ONLINE", "--Online"),
                ("COLLEGE", "--College"),
            ),
        ),
        (
            "enterprise",
            (
                ("enterprise", "Enterprise"),
                ("CORPORATE", "--Corporate"),
                ("GOVERNMENT", "--Government"),
                ("NON_PROFIT", "--Non Profit"),
                ("EDUCATION", "--Education"),
                ("SMALL_BUSINESS", "--Small Business"),
                ("ALUMNI", "--Alumni"),
                ("CUSTOMER_GROUP", "--Customer Group"),
                ("MUNCIPALITY", "--Muncipality"),
                ("RETAIL", "--Retail"),
                ("TECHNOLOGY", "--Technology"),
                ("HEALTHCARE", "--Healthcare"),
                ("FINANCE", "--Finance"),
                ("REAL_ESTATE", "--Real Estate"),
                ("MANUFACTURING", "--Manufacturing")
            ),
        ),
        ("public", (("public", "Public"),)),
        ("neighborhood", (("neighborhood", "Neighborhood"),)),
        (
            "clubs",
            (
                ("clubs", "--Clubs"),
                ("WAREHOUSE", "--Warehouse"),
                ("HEALTH", "--Health"),
                ("DEVELOPMENT", "--Development"),
                ("SPORT_MEMBERSHIP", "--Sport Membership"),
            ),
        ),
        (
            "school",
            (
                ("school", "School"),
                ("HIGH_SCHOOL", "--High School"),
                ("MIDDLE_SCHOOL", "--Middle School"),
                ("ELEMENTARY_SCHOOL", "--Elementary School"),
                ("PRE_SCHOOL", "--Pre School"),
                ("DAY_CARE", "--Day Care"),
            ),
        ),
        (
            "community",
            (
                ("community", "community"),
                ("EXPATS", "--Expats"),
                ("IMMIGRANTS", "--Immigrants"),
                ("FAN_CLUBS", "--Fan Clubs"),
            ),
        ),
        ("friends_family", (("friends_family", "Friends and Family"),)),
        ("elections", (("elections", "Elections"),)),
    )
    network_type = forms.MultipleChoiceField(
        required=False,
        widget=forms.SelectMultiple(),
        choices=CHOICES,
        label="Network Types",
    )

    class Meta:
        model = Department
        fields = "__all__"


class DepartmentAdmin(admin.ModelAdmin):
    search_fields = (
        "name",
        "abbreviation",
    )
    list_display = ("name", "abbreviation")
    list_filter = (CustomTypeFilter,)
    form = DepartmentAdminForm


class RoleAdmin(admin.ModelAdmin):
    # raw_id_fields = ('content_type',)
    prepopulated_fields = {"slug": ("name",)}
    list_display = ("name", "slug", "type", "validation_method", "default_role")
    form = RoleAdminForm


class MemberRoleAdmin(admin.ModelAdmin):
    search_fields = ("role__name",)
    list_filter = ["role__type"]
    list_display = (
        "role_name",
        "role_type",
        "member_name",
        "network_name",
    )
    raw_id_fields = ("role",)

    def member_name(self, obj):
        return obj.member.user.profile.get_full_name if obj.member else None

    def network_name(self, obj):
        return obj.member.network.formatted_name if obj.member else None

    def role_name(self, obj):
        return obj.role.name

    def role_type(self, obj):
        return Role.RoleTypes.to_slug(obj.role.type)

    def get_search_results(self, request, queryset, search_term):
        queryset1, use_distinct = super(MemberRoleAdmin, self).get_search_results(
            request, queryset, search_term
        )
        if search_term:
            uids = queryset.values_list("uid", flat=True)
            member_uids = (
                Member.objects.filter(member_role__uid__in=uids)
                .filter(network__name__icontains=search_term)
                .values_list("member_role__uid", flat=True)
            )
            queryset = queryset.filter(uid__in=member_uids)
        return queryset, use_distinct


class ServiceAdminForm(forms.ModelForm):
    CHOICES = (
        ("anyone", "All"),
        ("my_self", "Self"),
        ("public", "Public"),
        ("network", "Network"),
        ("exclusive", "Exclusive"),
        ("contributor", "Contributor"),
    )
    Rules = forms.MultipleChoiceField(
        required=False, widget=forms.CheckboxSelectMultiple(), choices=CHOICES
    )

    class Meta:
        model = Service
        fields = "__all__"
        exclude = (
            "anyone",
            "my_self",
            "public",
            "network",
            "exclusive",
            "contributor",
            "contributor_type",
            "network_type",
        )

    def __init__(self, *args, **kwargs):
        super(ServiceAdminForm, self).__init__(*args, **kwargs)
        self.fields["Rules"].initial = {}
        if self.instance.anyone:
            self.fields["Rules"].initial["anyone"] = self.instance.anyone
        if self.instance.my_self:
            self.fields["Rules"].initial["my_self"] = self.instance.my_self
        if self.instance.public:
            self.fields["Rules"].initial["public"] = self.instance.public
        if self.instance.network:
            self.fields["Rules"].initial["network"] = self.instance.network
        if self.instance.exclusive:
            self.fields["Rules"].initial["exclusive"] = self.instance.exclusive
        if self.instance.contributor:
            self.fields["Rules"].initial["contributor"] = self.instance.contributor


class ServiceAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ("name",)}
    list_display = ("name", "slug", "posts")
    form = ServiceAdminForm

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("Rules", None):
            for item in form.cleaned_data.get("Rules"):
                setattr(obj, item, True)
        obj.save()


class NetworkRoleAdminForm(forms.ModelForm):
    class Meta:
        model = NetworkRole
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super(NetworkRoleAdminForm, self).__init__(*args, **kwargs)
        if "service" in self.initial:
            self.fields["service"].queryset = self.instance.network.service.all()
        else:
            self.fields["service"].queryset = Service.objects.all()


class NetworkRoleAdmin(admin.ModelAdmin):
    search_fields = ["network__name", "role__name"]

    list_filter = ["network__network_type", "role__type"]

    list_display = (
        "network_name",
        "role_name",
    )
    raw_id_fields = (
        "role",
        "network",
    )

    form = NetworkRoleAdminForm
    filter_horizontal = ["service"]

    def network_name(self, obj):
        return obj.network.formatted_name

    def role_name(self, obj):
        return obj.role.name


# class RoleServiceAdmin(admin.ModelAdmin):
#     search_fields = ('networkrole__network__name',)
#     list_display = ('network_name', 'service_slug', 'role_name',)
#     raw_id_fields = ('service', 'networkrole',)
#     list_filter = ('networkrole__network__network_type', 'networkrole__role__name',)

#     def service_slug(self, obj):
#         return obj.service.slug

#     def role_name(self, obj):
#         return obj.networkrole.role.name

#     def network_name(self, obj):
#         return obj.networkrole.network.formatted_name


class PostCategoryAdmin(admin.ModelAdmin):
    search_fields = ("network__name",)
    list_filter = ("network__network_type", "category")
    list_display = (
        "network_name",
        "category_slug",
    )
    raw_id_fields = (
        "category",
        "network",
    )

    def network_name(self, obj):
        return obj.network.formatted_name

    def category_slug(self, obj):
        return obj.category.slug


class SchoolAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user_name",
    )
    raw_id_fields = (
        "user",
        "country",
    )

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"


# class LocationForm(forms.ModelForm):
#     point = LocationFormField()

#     class Meta:
#         fields = "__all__"
#         model = Location


class LocationAdmin(admin.ModelAdmin):
    raw_id_fields = (
        "image",
        "address",
    )
    search_fields = (
        "name",
        "category__name",
    )
    # form = LocationForm

    def get_urls(self):
        """Override to include custom views"""
        from django.conf.urls import url

        urls = [
            url(
                r"^create/$",
                self.admin_site.admin_view(self.add_location),
                name="add_location_template",
            ),
            url(
                r"^get-states/$",
                self.admin_site.admin_view(self.get_states),
                name="get-states",
            ),
            url(
                r"^get-cities/$",
                self.admin_site.admin_view(self.get_cities),
                name="get-cities",
            ),
        ]
        return urls + super(LocationAdmin, self).get_urls()

    def get_states(self, request):
        from geo.models import Country

        from django.http import JsonResponse

        if request.is_ajax():
            try:
                country = Country.objects.get(uid=request.GET["country"])
                states = [
                    {"name": i.name, "id": i.uid}
                    for i in country.states.all().order_by("name")
                ]
            except Exception as e:
                print(e)
                states = []
            response = {"states": states}
            return JsonResponse(response, safe=False)

    def get_cities(self, request):
        from geo.models import State, City, Country

        from django.http import JsonResponse

        # import ipdb; ipdb.set_trace()
        country_uid = request.GET["country"]
        state_uid = request.GET["state"]
        if request.is_ajax():
            try:
                country = Country.objects.get(uid=country_uid)
                state = State.objects.get(uid=state_uid)
                cities = [
                    {"name": i.name, "id": i.uid}
                    for i in City.objects.filter(country=country, state=state).order_by(
                        "name"
                    )
                ]
            except Exception as e:
                print(e)
                cities = []
            response = {"cities": cities}
            return JsonResponse(response, safe=False)

    def add_location(self, request):
        from geo.models import GeoDataSource, Address, City

        form = CustomLocationForm()
        context = {"form": form}
        network_uid = request.GET.get("network_uid")

        if request.method == "POST":
            data = request.POST.copy()
            form = CustomLocationForm(data)
            context["form"] = form
            # if form.is_valid():
            location = Location(
                source=Location.Sources.MANUAL.value,
                venue_id="manual",
                website=data["website"],
                name=data["name"],
                phone=data["phone"],
                category_id=data["category"],
            )
            if data["city"] and data["address"]:
                address = Address(
                    source=GeoDataSource.from_code("geonames"),
                    street1=data["address"],
                    street2=data["crossStreet"],
                    postcode=data["postcode"],
                    city_id=data["city"],
                )

                address.save()
                location.address = address
            # if data['latitude'] and data['longitude']:
            #     location.point = Point(float(data['longitude']), float(data['latitude']))
            if data["city"]:
                city = City.objects.get(uid=data["city"])
                location.point = city.point

            location.save()
            location.venue_id = location.uid
            location.save()
            if network_uid and Network.objects.filter(uid=network_uid).exists():
                network = Network.objects.get(uid=network_uid)
                network.locations.add(location)
                url = reverse("network-edit", kwargs={"network_uid": network_uid})
                messages.add_message(
                    request, messages.INFO, "Manual Location '%s' added" % location.name
                )
                return HttpResponseRedirect(url)
            messages.add_message(
                request, messages.INFO, "Manual Location '%s' added" % location.name
            )
            url = reverse("admin:network_settings_location_changelist")
            return HttpResponseRedirect(url)

        return render(request, "admin/add_locations.html", context)


class CheckinAdmin(admin.ModelAdmin):
    search_fields = ("network__name", "user__username", "user__first_name")
    list_display = ("location_name", "network_name", "user_name", "checkin_date")
    raw_id_fields = (
        "user",
        "location",
    )
    list_filter = ("network__network_type", "created", "location__category")

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"

    def location_name(self, obj):
        return obj.location.name

    def network_name(self, obj):
        return obj.network.formatted_name if obj.network else None


class DomainAdmin(admin.ModelAdmin):
    list_display = ("def_name", "user_name", "domain_pic")
    raw_id_fields = (
        "user",
        "country",
    )
    search_fields = ("country__name", "name", "website")

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"

    def def_name(self, obj):
        return obj.name or obj.website

    def domain_pic(self, obj):
        result = ""

        # If not images, just return
        if not obj.image:
            return result

        image = obj.image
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

        return result

    domain_pic.allow_tags = True
    domain_pic.short_description = "picture"


class ClubAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "user_name",
    )
    raw_id_fields = (
        "user",
        "country",
    )

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"


class SavedLocationAdmin(admin.ModelAdmin):
    list_display = ("location_name", "network_name", "user_name")
    raw_id_fields = (
        "user",
        "network",
        "location",
    )

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"

    def network_name(self, obj):
        return obj.network.formatted_name if obj.network else "--"

    def location_name(self, obj):
        return obj.location.name if obj.location else "--"


class LocationCategoryAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "created",
    )


class SubscriptionTemplateForm(forms.ModelForm):

    network_sub_type = forms.ChoiceField(label="Sub Type", required=False)

    class Meta:
        fields = "__all__"
        model = SubscriptionTemplate

    def clean_sub_type(self):
        slug = self.cleaned_data.get("network_sub_type", None)
        if slug:
            return float(slug)

    def __init__(self, *args, **kwargs):
        super(SubscriptionTemplateForm, self).__init__(*args, **kwargs)
        for i in settings.CONFIGURATIONS:
            if settings.CONFIGURATIONS[i]["value"] == self.instance.network_type:
                self.fields["network_sub_type"].choices = [
                    (settings.CONFIGURATIONS[i]["sub_type"][k]["value"], k)
                    for k in settings.CONFIGURATIONS[i]["sub_type"]
                ]
                self.fields["network_sub_type"].initial = str(
                    self.instance.network_sub_type
                )


class SubscriptionTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "renewal_freequency",
        "role",
        "network_type",
        "get_network_sub_type",
        "fee_type",
        "stripe_price_id",
    )
    raw_id_fields = ("role", "network")
    search_fields = ["network__name", "name"]
    list_filter = [
        "subscription_type",
        "renewal_freequency",
        "support",
        "cp_enabled",
        "role",
        "network_sub_type",
    ]
    form = SubscriptionTemplateForm
    filter_horizontal = ("enabled_services",)
    fieldsets = (
        (
            "Basic",
            {
                "fields": (
                    "name",
                    "fee",
                    "subscription_type",
                    "renewal_freequency",
                    "trial_period",
                    "stripe_price_id",
                    "is_add_on"
                )
            },
        ),
        (
            "Individual",
            {
                "fields": (
                    "role",
                    "hierarchy",
                    "cp_enabled",
                    "filter_enabled",
                    "external_purchase_link",
                ),
            },
        ),
        (
            "Business",
            {
                "fields": (
                    "fee_type",
                    "support",
                    "support_fee",
                    "network_type",
                    "network_sub_type",
                    "network",
                ),
            },
        ),
        (
            "Features",
            {
                "fields": ("enabled_services",),
            },
        ),
        (
            "Quotas",
            {
                "fields": (
                    "number_of_todos",
                    "data_history_days",
                    "file_size",
                    "number_of_projects",
                    "number_of_products",
                    "number_of_admins",
                    "number_of_custom_flows",
                    "number_of_customers",
                ),
            },
        ),
    )


class AvailabilityChoiceAdmin(admin.ModelAdmin):
    list_display = ("name",)

    def get_queryset(self, request):
        qs = super(AvailabilityChoiceAdmin, self).get_queryset(request)
        return qs.exclude(
            name__in=[
                "Available",
                "Not Available",
                "Do not contact me",
                "Urgent matters only",
                "Custom",
            ]
        )


admin.site.register(Contributor, ContributorAdmin)
admin.site.register(Department, DepartmentAdmin)
admin.site.register(Role, RoleAdmin)
admin.site.register(MemberRole, MemberRoleAdmin)
admin.site.register(Service, ServiceAdmin)
admin.site.register(NetworkRole, NetworkRoleAdmin)
# admin.site.register(RoleService, RoleServiceAdmin)
# admin.site.register(PostCategory, PostCategoryAdmin)
admin.site.register(Domain, DomainAdmin)
admin.site.register(Checkin, CheckinAdmin)
admin.site.register(School, SchoolAdmin)
admin.site.register(Location, LocationAdmin)
admin.site.register(Club, ClubAdmin)
admin.site.register(SavedLocation, SavedLocationAdmin)
admin.site.register(LocationCategory, LocationCategoryAdmin)
admin.site.register(SubscriptionTemplate, SubscriptionTemplateAdmin)
admin.site.register(AvailabilityChoice, AvailabilityChoiceAdmin)