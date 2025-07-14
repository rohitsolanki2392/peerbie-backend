import logging
from django.contrib import admin
from django import forms
from django.shortcuts import render
from django.urls import reverse
from django.http import HttpResponseRedirect
from django.contrib import messages
from django.conf import settings
from django.utils.safestring import mark_safe
from django.utils.translation import ugettext as _

from django.core.mail import EmailMessage
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import User
from utils.forms.widgets.location import LocationFormField
from uploads.models import Upload
from .filters import JoinedDateFilter, LastSignInUserFilter, CountryFilter, Created
from networks.models import (
    Network,
    Member,
    Channel,
    ChannelMember,
    NetworkSSOConfig,
    Domain,
    SCIMApplication,
    DigitalTwin,
)
from network_settings.models import NetworkRole, Department, Role, Service
from networks.forms import NetworkCreateForm
from notifications.models import InAppNotificationType
from devices.models import OnDemandNotification
from devices.tasks import send_ondemand_notification
from posts.models import Post, PostAttachment, Category
from posts.forms import PostForm
from issues.models import ToDo
from folders.models import Folder
from geo.models import Timezone, Country, City
from utils.views.branchio import generate_branch_io_share_url
from utils.helpers import update_visible_users_with_member_creation

DEFAULT_FROM_EMAIL = getattr(settings, "DEFAULT_FROM_EMAIL")
logger = logging.getLogger("important")


class LocationForm(forms.ModelForm):
    point = LocationFormField()
    upload_logo = forms.FileField(required=False)
    upload_info_image = forms.FileField(required=False)

    upload_app_logo = forms.FileField(required=False)
    upload_splash_page = forms.FileField(required=False)

    sub_type = forms.ChoiceField(label="Sub Type", required=False)
    timezone = forms.ChoiceField(label="Timezone", required=False)
    reminder_settings = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "placeholder": """{
        "week_start": "Monday",
        "month_start": "1",
        "this_week": "Till Next Monday",
        "work_week": "Monday-Friday",
        "work_day_starts": "7 AM",
        "work_day_ends": "6 PM"
        }"""
            }
        ),
    )

    class Meta:
        fields = "__all__"
        model = Network

    # def clean_sub_type(self):
    #     slug = self.cleaned_data.get('subType', None) or self.cleaned_data.get('sub_type', None)
    #     if slug:
    #         return round(float(slug), 1)

    def __init__(self, *args, **kwargs):
        super(LocationForm, self).__init__(*args, **kwargs)
        self.fields["timezone"].choices = [
            (str(t.offset), t.name) for t in Timezone.objects.all()
        ]
        self.fields["timezone"].initial = str(self.instance.timezone)
        for i in settings.CONFIGURATIONS:
            if settings.CONFIGURATIONS[i]["value"] == self.instance.network_type:
                self.fields["sub_type"].choices = [
                    (settings.CONFIGURATIONS[i]["sub_type"][k]["value"], k)
                    for k in settings.CONFIGURATIONS[i]["sub_type"]
                ]
                self.fields["sub_type"].initial = str(self.instance.sub_type)

    def clean(self):
        """
        Override.
        """
        # Pre-load cleaned data from initial, then get the new values
        cleaned_data = super(LocationForm, self).clean()
        if cleaned_data.get("sub_type"):
            cleaned_data["sub_type"] = round(float(cleaned_data["sub_type"]))
        if cleaned_data.get("subType"):
            cleaned_data["subType"] = round(float(cleaned_data["subType"]))
        return cleaned_data


class NotificationForm(forms.ModelForm):

    _selected_action = forms.CharField(widget=forms.MultipleHiddenInput)

    body = forms.CharField(widget=forms.Textarea)

    class Meta:
        model = OnDemandNotification
        exclude = ("targetedDevices", "uid")

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)


class CreatePostForm(forms.Form):

    _selected_action = forms.CharField(widget=forms.MultipleHiddenInput)

    title = forms.CharField(required=False)
    body = forms.CharField(widget=forms.Textarea)
    url = forms.URLField(required=False)

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)


class NetworkRoleInline(admin.TabularInline):
    model = NetworkRole


class NetworkAdmin(admin.ModelAdmin):

    search_fields = ["name", "mission_statement", "name_tr", "name_en"]
    list_display = (
        "name_formatted",
        "admin",
        "state",
        "created",
        "verified",
        "network_type",
        "get_sub_type",
        "coverage",
        "add_locations",
        "create_external_token",
    )
    date_hierarchy = "created"
    form = LocationForm
    list_filter = [
        "state",
        "network_type",
        CountryFilter,
        "verified",
        "coverage",
        Created,
    ]
    readonly_fields = ["created", "networkcurrentplan","point"]
    raw_id_fields = [
        "admin",
        "app_logo",
        "splash_page",
        "contributor",
        "city",
        "geostate",
        "logo",
        "address",
        "country",
        "pinned_post",
    ]

    filter_horizontal = ("department", "reward_trigger")

    inlines = [
        NetworkRoleInline,
    ]

    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "admin",
                    "name",
                    "name_en",
                    "name_tr",
                    "created",
                    "state",
                    "verified",
                    "network_type",
                    "sub_type",
                    "network_type_other",
                    "logo",
                    "upload_logo",
                    "send_weekly_report",
                    "department",
                    "sub_category",
                    "reward_trigger",
                    "points_table_privacy",
                    "language",
                ]
            },
        ),
        (
            "Details",
            {
                "fields": [
                    "website",
                    "mission_statement",
                    "coverage",
                    "about",
                    "validation_value",
                    "service",
                    "networkcurrentplan",
                    # 'subscriptions',
                    "api_request_state",
                ]
            },
        ),
        (
            "Settings",
            {
                "fields": [
                    "sharability",
                    "welcome",
                    "referability",
                    "add_member",
                    "points_earning",
                    "welcome_duration",
                    "account",
                    "availability_choices",
                    "volunteer_network",
                    "status_change_notification",
                    "show_contents_from_period",
                ]
            },
        ),
        ("Address", {"fields": ["point", "address", "city", "geostate", "country"]}),
        (
            "Post",
            {
                "fields": [
                    "pinned_post",
                    "pinned_post_expiration",
                    "post_category_title",
                    "issue_products",
                    "post_category",
                ]
            },
        ),
        (
            "Locations",
            {
                "fields": [
                    "title",
                    "static_locations",
                    "list_locations",
                    "list_votes",
                    "locations",
                    "location_categories",
                ]
            },
        ),
        (
            "Managed App",
            {
                "fields": [
                    "contributor",
                    # "and_app_url",
                    # "ios_app_url",
                    # "ios_app_id",
                    # "and_app_id",
                    "app_logo",
                    "upload_app_logo",
                    "splash_page",
                    # "upload_splash_page",
                    # "and_package_name",
                    # "ios_package_name",
                    # "app_url",
                    "ai_conf",
                    "ai_enabled",
                ]
            },
        ),
        ("To Dos", {"fields": ["timezone", "reminder_settings", "week_days"]}),
    )

    def networkcurrentplan(self, obj):
        subs = obj.network_current_plan.all().first()
        url = reverse(
            "admin:payments_networkcurrentplan_change",
            args=(subs.uid if subs else None,),
        )
        return mark_safe("<a href='%s'>View network Subscription plan</a>" % url)

    networkcurrentplan.allow_tags = True

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "department":
            if len(request.path.split("/")) >= 4:
                network_uid = request.path.split("/")[4]
                network = Network.objects.filter(uid=network_uid).first()
                if network and network.network_type:
                    network_types = [network.get_network_type]
                    network_types.extend(
                        list(
                            settings.CONFIGURATIONS[network.get_network_type][
                                "sub_type"
                            ].keys()
                        )
                    )
                    kwargs["queryset"] = Department.objects.filter(
                        network_type__contained_by=network_types
                    )
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def render_change_form(self, request, context, *args, **kwargs):
        """Show only added locations in admin form."""
        network = kwargs.get("obj")
        if network:
            context["adminform"].form.fields[
                "locations"
            ].queryset = network.locations.all()
        return super(NetworkAdmin, self).render_change_form(
            request, context, *args, **kwargs
        )

    def get_urls(self):
        """Override to include custom views."""
        from django.conf.urls import url
        from networks.views.networks import (
            NetworksReportView,
            NetworkReferalReports,
            NetworkEngagementsReports,
            UserReports,
        )

        urls = [
            url(
                r"^create/$",
                self.admin_site.admin_view(self.create_network_view),
                name="network_create_template",
            ),
            url(r"^report/$", NetworksReportView.as_view(), name="networks-report"),
            url(r"^user-report/$", UserReports.as_view(), name="user-report-view"),
            url(
                r"^referals/$",
                NetworkReferalReports.as_view(),
                name="networks-referals-view",
            ),
            url(
                r"^engagements/$",
                NetworkEngagementsReports.as_view(),
                name="networks-engagements-view",
            ),
        ]
        return urls + super(NetworkAdmin, self).get_urls()

    def create_network_view(self, request):
        import json

        form = NetworkCreateForm()
        context = {"form": form}
        sub_types = {}
        for i in settings.CONFIGURATIONS:
            sub_types[str(i.title())] = [
                (settings.CONFIGURATIONS[i]["sub_type"][k]["value"], k)
                for k in settings.CONFIGURATIONS[i]["sub_type"]
            ]
        context["subTypeChoices"] = json.dumps(sub_types)

        if request.method == "POST":
            form = NetworkCreateForm(request.POST)
            context["form"] = form
            if form.is_valid():
                if form.cleaned_data.get("phone_number"):
                    phone_number = form.cleaned_data.get("phone_number")
                    if phone_number:
                        country_code = phone_number.split("-")[0]
                        country = Country.objects.filter(
                            country_code=country_code
                        ).first()
                        phone_number = phone_number.replace("-", "")
                        if User.objects.filter(username=phone_number).exists():
                            form.cleaned_data["admin"] = User.objects.get(
                                username=phone_number
                            ).id
                        else:
                            user = User.objects.create(username=phone_number)
                            form.cleaned_data["admin"] = user.id
                            profile = user.profile
                            if country:
                                profile.country = country
                                city = City.objects.filter(
                                    country=country, timezone__isnull=False
                                ).first()
                                if city:
                                    profile.timezone = city.timezone.name
                            profile.phone_number = phone_number
                            profile.save()
                else:
                    form.cleaned_data["admin"] = request.user.id

                network = form.save()
                network.network_type = int(network.network_type)
                network.save()
                network.share_url = generate_branch_io_share_url(network)
                network.save()
                form.save_m2m_relations(network)
                member = Member(
                    user=network.admin,
                    network=network,
                    state=Member.States.Active.value,
                )
                member.save()
                update_visible_users_with_member_creation.delay(
                    str(member.uid), channel_uid=None
                )
                folder = Folder.objects.get_or_create(
                    name=_("My Favorites"),
                    network=member.network,
                    user=member.user,
                    collaboration=False,
                    visible=False,
                )[0]
                folder.save()
                member.folder = folder
                todolist = Folder.objects.get_or_create(
                    name=_("My Todo List"),
                    network=member.network,
                    repeat_cycle=Folder.RepeatCycles.DAILY.value,
                    status_post=False,
                    user=member.user,
                    collaboration=False,
                    visible=False,
                    issue_collection=True,
                    collection_type=Folder.CollectionTypes.TODOLIST.value,
                )[0]
                todolist.save()
                # Post.create_todolist_post(todolist)
                todo_uids = [
                    "78dddd27-58d6-410e-824d-7add58aa1cf7",
                    "b92b9ac9-6911-44fd-a72b-cfe7a168b872",
                    "c3755416-f8b0-4c02-89ae-a1b5cf8aa93c",
                    "ac0032c6-81ef-495b-87a7-1d2e8608cc89",
                ]
                for todo in ToDo.objects.filter(uid__in=todo_uids):
                    todo.pk = None
                    todo.save()
                    todo.folder = todolist
                    todo.saved_from = "networks/admin/ln:276"
                    todo.save()
                member.todolist = todolist
                member.save()
                network.create_trial_subscription()
                network.delete_from_cache()
                # Success
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="network-activated"
                )
                network.create_inappnotifications(
                    inappnotification_type, user=network.admin
                )
                messages.add_message(request, messages.INFO, "network created")
                url = reverse("admin:networks_network_changelist")

                return HttpResponseRedirect(url)

        return render(request, "admin/create_network.html", context)

    def verify_network(self, request, queryset):
        for network in queryset:
            if not network.verified:
                network.verified = True
                network.network_type = int(network.network_type)
                network.state = network.States.Active.value
                network.save()
                form = NetworkCreateForm(
                    {
                        "admin": network.admin,
                        "networkType": network.network_type,
                        "name": network.name,
                        "state": 1,
                        "verify": "on",
                    }
                )
                form.save_m2m_relations(network)
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="network-activated"
                )
                network.create_inappnotifications(
                    inappnotification_type, user=network.admin
                )

                recipient = network.admin.email
                if recipient:
                    subject = "Network verifed"
                    message = (
                        'Your network named : "%s", has been verifed'
                        % network.formatted_name
                    )
                    email = EmailMessage(
                        subject, message, DEFAULT_FROM_EMAIL, [recipient]
                    )
                    email.send()

    verify_network.short_description = "Verify"

    def convert_network_to_non_profit(self, request, queryset):
        for network in queryset:
            if network.network_type == 5:
                network.sub_type = 5.2
                network.department.set([])
                network.roles.set([])
                network.post_category.set([])
                network.service.set([])
                network.save()
                for role in Role.objects.filter(slug__in=["employee", "volunteer"]):
                    network.roles.add(role)

                for post in Category.objects.filter(
                    slug__in=[
                        "general",
                        "events",
                        "announcements",
                        "questions" "meeting",
                        "status",
                    ]
                ):
                    network.post_category.add(post)

                for service in Service.objects.filter(
                    slug__in=[
                        "post",
                        "event",
                        "question",
                        "recommend",
                        "video-conference",
                        "add-task",
                    ]
                ):
                    network.service.add(service)

                network.department.set(
                    Department.objects.filter(network_type__icontains="NON_PROFIT")
                )
                network.points_earning = False
                network.sharability = True
                network.static_locations = False
                network.list_locations = True
                network.title = "Locations"
                network.save()

                for cr in network.networkrole_set.all():
                    for service in network.service.all():
                        cr.service.add(service)

    convert_network_to_non_profit.short_description = (
        "Convert network sub type to non profit."
    )

    def send_notification(self, request, queryset):
        form = None
        if request.method == "POST" and "send" in request.POST:
            form = NotificationForm(request.POST)
            if form.is_valid():
                ondemand_notification = form.save()
                ondemand_notification.save()
                for member in Member.objects.filter(
                    network_id__in=queryset.values_list("uid", flat=True)
                ):
                    send_ondemand_notification.delay(
                        str(member.user.id),
                        str(ondemand_notification.uid),
                        str(member.network_id),
                    )

                self.message_user(
                    request,
                    "Notifications has been sent to the \
                        selected devices were news update notification is enabled",
                )

                return HttpResponseRedirect(request.get_full_path())

        if not form:
            form = NotificationForm(
                initial={
                    "_selected_action": request.POST.getlist(admin.ACTION_CHECKBOX_NAME)
                }
            )
        return render(
            request,
            "admin/send_notification.html",
            {
                "queryset": queryset,
                "form": form,
                "title": "Send Notification to devices",
            },
        )

    send_notification.short_description = "Send Notification to members"

    def create_post(self, request, queryset):
        form = CreatePostForm(
            initial={
                "_selected_action": request.POST.getlist(admin.ACTION_CHECKBOX_NAME)
            }
        )
        context = {"form": form, "queryset": queryset, "title": "Create Post"}
        if request.method == "POST" and "go" in request.POST:
            data = request.POST.copy()
            url = data.get("url", None)
            if url:
                preview = PostForm.get_preview(PostForm(), url)
            for network in queryset:
                post = Post(
                    title=data.get("title"),
                    body=data.get("body"),
                    network=network,
                    category=Category.objects.get(slug="announcements"),
                    type=Post.Types.POST.value,
                    author=network.admin,
                    commentable=True,
                    shareable=True,
                    state=Post.States.ACTIVE.value,
                )
                post.save()
                if url:
                    attachment = PostAttachment(post=post)
                    attachment.url = url
                    attachment.type = PostAttachment.AttachmentTypes.URL.value
                    attachment.preview = preview
                    attachment.save()
                inappnotification_type = InAppNotificationType.objects.get(
                    slug="new-post"
                )
                post.create_inappnotifications(network.admin, inappnotification_type)

            self.message_user(request, "Posts has been created on selected networks")

            return HttpResponseRedirect(request.get_full_path())

        return render(request, "admin/create_post.html", context)

    create_post.short_description = "Create Post"

    def save_model(self, request, obj, form, change):
        if request.POST.get("sub_type"):
            obj.sub_type = round(float(request.POST.get("sub_type")), 1)
        else:
            obj.sub_type = float("0")
        if form.cleaned_data.get("upload_logo", False):
            payload = form.cleaned_data["upload_logo"]
            upload = Upload.create_from_file(payload, request.user)
            obj.logo = upload

        if form.cleaned_data.get("upload_app_logo", False):
            payload = form.cleaned_data["upload_app_logo"]
            upload = Upload.create_from_file(payload, request.user)
            obj.app_logo = upload

        if form.cleaned_data.get("upload_splash_page", False):
            payload = form.cleaned_data["upload_splash_page"]
            upload = Upload.create_from_file(payload, request.user)
            obj.splash_page = upload
        
        previous_ai_enabled = None
        if obj.pk:
            try:
                previous_ai_enabled = Network.objects.get(pk=obj.pk).ai_enabled
            except Network.DoesNotExist:
                pass

        # if form.cleaned_data.get('upload_info_image', False):
        #     payload = form.cleaned_data['upload_info_image']
        #     upload = Upload.create_from_file(payload, request.user)
        #     obj.info_image = upload
        obj.save()

        if previous_ai_enabled is not None and not previous_ai_enabled and obj.ai_enabled:
            from personal_ai.tasks import generate_team_analysis_task

            channels = Channel.objects.filter(network=obj, ai_team_analysis__isnull=True)
            for channel in channels:
                generate_team_analysis_task.delay(channel.uid)

    def add_locations(self, obj):
        return mark_safe("<a href='/networks/edit/%s/'>Add Locations</a>" % obj.uid)

    def create_external_token(self, obj):
        return mark_safe(
            "<a target='_blank' href='/networks/create_token/%s/'>Create Token</a>"
            % obj.uid
        )

    def name_formatted(self, obj):
        return obj.name or obj.name_tr

    add_locations.short_description = ""
    # add_locations.allow_tags = True

    actions = [
        verify_network,
        send_notification,
        create_post,
        convert_network_to_non_profit,
    ]


class MemberAdminForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super(MemberAdminForm, self).__init__(*args, **kwargs)
        if getattr(self.instance, "network", None):
            self.fields[
                "membership_level"
            ].queryset = self.instance.network.subscriptions.all()
            self.fields["manager"].queryset = Member.objects.filter(
                network=self.instance.network
            ).exclude(uid=self.instance.uid)

    class Meta:
        fields = "__all__"
        model = Member


class MemberAdmin(admin.ModelAdmin):

    form = MemberAdminForm

    search_fields = ["network__name", "user__username", "user__email"]
    list_display = [
        "network",
        "user_name",
        "role_name",
        "email",
        "referred_by",
        "state",
        "joined",
    ]
    list_filter = [
        "state",
        "network__network_type",
        JoinedDateFilter,
        LastSignInUserFilter,
    ]
    raw_id_fields = ["network", "user", "referred_by_content_type", "member_role", "twin"]
    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "network",
                    "user",
                    "state",
                    "expires",
                    "joined",
                    "referred_by_content_type",
                    "referred_by_id",
                    "referred_by_member",
                    "validated",
                    "formatted_role",
                    "bio_line",
                    "availability_status",
                    "type",
                    "manager",
                    "invite_status",
                    "workspace_summary"
                ]
            },
        ),
        (
            "Advanced",
            {
                "fields": [
                    "role_details",
                    "member_role",
                    "current_location",
                    "hometown_location",
                    "zapier",
                    "twin"
                ]
            },
        ),
        ("Membership Level", {"fields": ["membership_level"]}),
    )

    def email(self, obj):
        return obj.user.email

    def role_name(self, obj):
        return obj.role.name if obj.role else None

    def user_name(self, obj):
        return obj.user.profile.get_full_name

    def referred_by(self, obj):
        return_obj = None
        if obj.referred_by_id and obj.referred_by_id.replace(" ", ""):
            return_obj = obj.referred_object
        return return_obj

    def save_model(self, request, obj, form, change):
        if form.cleaned_data.get("referred_by_content_type", None):
            content_type = form.cleaned_data["referred_by_content_type"]
            if content_type.app_label == "auth" and content_type.model == "group":
                obj.referred_by_content_type = ContentType.objects.get(
                    app_label="auth", model="group"
                )
        obj.save()


class ChannelAdmin(admin.ModelAdmin):

    search_fields = ["network__name", "moderator__username", "moderator__email", "name"]
    list_display = ["name", "network", "moderator", "email", "access", "created"]
    list_filter = ["access"]
    raw_id_fields = ["network", "moderator", "logo"]
    list_filter = ("created", "network__network_type")
    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "network",
                    "moderator",
                    "access",
                    "logo",
                    "name",
                    "description",
                    "content_privacy",
                    "custom_privacy",
                    "ai_team_analysis",
                    "ai_team_analysis_date"
                ]
            },
        ),
    )

    def email(self, obj):
        return obj.moderator.email


class ChannelMemberAdmin(admin.ModelAdmin):

    search_fields = ["channel__name", "member__user__username", "member__user__email"]
    list_display = ["channel", "user", "state", "email", "created"]
    raw_id_fields = ["channel", "member"]
    list_filter = ("state", "channel__access", "channel__network__network_type")
    fieldsets = (("Basic", {"fields": ["channel", "member", "state", "type"]}),)

    def email(self, obj):
        return obj.member.user.email

    def user(self, obj):
        return obj.member.user


class DomainAdmin(admin.ModelAdmin):
    raw_id_fields = ["created_by", "network"]


class NetworkSSOConfigAdmin(admin.ModelAdmin):
    raw_id_fields = ["created_by", "network"]


class SCIMApplicationAdmin(admin.ModelAdmin):
    raw_id_fields = ["network", "user"]



class DigitalTwinAdmin(admin.ModelAdmin):
    search_fields = ["network__name", "name"]
    list_display = (
        "name",
        "network",
        "assigned_to",
        "status",
        "created",
        "modified",
    )
    date_hierarchy = "created"
    list_filter = [
        "status",
        Created,
    ]
    readonly_fields = ["created"]
    raw_id_fields = [
        "network",
    ]
    # filter_horizontal = ("department", "reward_trigger")
    # inlines = [
    #     NetworkRoleInline,
    # ]
    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "network",
                    "name",
                    "ai_conf",
                    "status",
                    "created",
                ]
            },
        ),
    )
    def assigned_to(self, obj):
        return_obj = None
        if obj.member_set.exists():
            return_obj = obj.member_set.first()
            return mark_safe(
                "<a target='_blank' href='/admin/networks/member/%s/change/'>%s</a>"
                % (return_obj.uid,return_obj)
            )
        return return_obj
    

admin.site.register(Network, NetworkAdmin)
admin.site.register(Member, MemberAdmin)
admin.site.register(Channel, ChannelAdmin)
admin.site.register(ChannelMember, ChannelMemberAdmin)
admin.site.register(NetworkSSOConfig, NetworkSSOConfigAdmin)
admin.site.register(Domain, DomainAdmin)
admin.site.register(SCIMApplication, SCIMApplicationAdmin)
admin.site.register(DigitalTwin, DigitalTwinAdmin)
