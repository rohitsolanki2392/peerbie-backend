from datetime import datetime

from django.contrib import admin, messages
from django.contrib.auth.models import User
from django.db import models
from django.conf import settings

# from offers.models import Offer
from django.db.models import F

from generic.models import Flag
from payments.models import NetworkCurrentPlan
from uploads.models import GalleryItem

# from events.models import Event
# from users.models import Profile

from users.filters import JoinedDateFilter, SignUpFilter
from django.contrib.admin import helpers
from django.contrib.auth import authenticate
from django.contrib.auth.forms import AuthenticationForm
from django import forms
from django.shortcuts import render
from django import template
from posts.models import Post
from networks.models import Network
from django.utils.translation import ugettext_lazy
from networks.views.networks import (
    staff_group_check,
    NetworkReferalReports,
    NetworkEngagementsReports,
    UserReports,
)
from django.urls import path

from django.utils.html import mark_safe


THUMBNAIL_SIZES = getattr(settings, "THUMBNAIL_SIZES", [112])


#
# Proxy objects
#
EMAIL_SLUG = [
    "weeklyEmail",
    "accountEmail",
    "news-update-email",
    "dailyEmail",
    "new-points-email",
    "exclusive-deal-follow-email",
    "exclusive-event-email",
]


class StaffAdminAuthenticationForm(AuthenticationForm):
    """
    Same as Django's AdminAuthenticationForm but allows to login
    any user who is not staff.
    """

    # this_is_the_login_form = forms.BooleanField(
    #     widget=forms.HiddenInput,
    #     initial=1,
    #     error_messages={
    #         'required': ugettext_lazy("Please log in again, because your session has expired.")})

    def clean(self):
        username = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")
        message = "Please sign in with a staff account."

        if username and password:
            self.user_cache = authenticate(username=username, password=password)
            if self.user_cache is None:
                if "@" in username:
                    # Mistakenly entered e-mail address instead of username?
                    # Look it up.
                    try:
                        user = User.objects.get(email=username)
                    except (User.DoesNotExist, User.MultipleObjectsReturned):
                        # Nothing to do here, moving along.
                        pass
                    else:
                        if user.check_password(password):
                            message = (
                                ugettext_lazy(
                                    "Your e-mail address is not your  username. Try '%s' instead."
                                )
                                % user.username
                            )
                raise forms.ValidationError(message)
            # Removed check for is_staff here!
            elif not self.user_cache.is_active:
                raise forms.ValidationError(message)
        # self.check_for_test_cookie()
        return self.cleaned_data


class StaffAdmin(admin.AdminSite):

    login_form = StaffAdminAuthenticationForm

    def has_permission(self, request):
        """
        Removed check for is_staff.
        """
        return staff_group_check(request.user)

    # def get_urls(self):
    #     # from django.urls import path
    #     urls = super(StaffAdmin).urls
    #     return urls


staff_admin = StaffAdmin("Staff Administration Panel")


class FlaggedContentManager(models.Manager):
    def get_query_set(self):
        return super(FlaggedContentManager, self).get_query_set()
        # .\filter(~models.Q(user=get_system_user()))


class FlaggedContent(Flag):
    class Meta:
        proxy = True
        verbose_name_plural = "flagged content"
        app_label = "users"

    objects = FlaggedContentManager()


class UncategorizedLocationManager(models.Manager):
    def get_query_set(self):
        return (
            super(UncategorizedLocationManager, self)
            .get_query_set()
            .filter(category__isnull=True)
        )


#
# Admins
#


class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user_username", "user_email", "name", "city", "user_pic")
    list_filter = ("gender", JoinedDateFilter, SignUpFilter)
    search_fields = ["user__email"]

    # fieldsets = [
    #     (None, {'fields':()}),
    #     ]

    def __init__(self, *args, **kwargs):
        super(UserProfileAdmin, self).__init__(*args, **kwargs)
        # self.list_display_links = (None, )

    def name(self, obj):
        return "%s %s" % (obj.user.first_name, obj.user.last_name)

    def user_username(self, obj):
        return obj.user.username

    user_username.short_description = "username"

    def user_email(self, obj):
        return obj.user.email

    user_email.short_description = "email"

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

    # def subscribed_to(self, obj):
    #     result = u'<ul>'
    #     for not_type in obj.notification_settings.all():
    #         result += u'<li>%s</li>' % not_type.name
    #     result += u'</ul>'
    #     return result
    # subscribed_to.allow_tags = True

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_module_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        from networks.views.networks import staff_group_check

        return staff_group_check(request.user)

    def get_actions(self, request):
        actions = super(UserProfileAdmin, self).get_actions(request)
        del actions["delete_selected"]
        return actions


class FlaggedContentAdmin(admin.ModelAdmin):
    list_display = ["content_title", "map_content_type", "created", "reason", "user"]
    actions = ["remove_flagged_content", "remove_flag"]
    list_filter = ["reason"]

    change_form_template = "staffadmin/change_form.html"

    def change_view(self, request, object_id, form_url="", extra_context=None):
        extra_context = extra_context or {}
        extra_context["image_url"] = self.get_image_url(object_id)
        return super(FlaggedContentAdmin, self).change_view(
            request, object_id, form_url, extra_context=extra_context
        )

    def content_title(self, obj):
        return str(obj.content)

    def map_content_type(self, obj):
        type_map = {
            "location": "shop",
        }
        type = obj.content_type.model

        return type_map[type] if type in type_map else type

    def has_module_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        from networks.views.networks import staff_group_check

        return staff_group_check(request.user)

    def get_image_url(self, object_id):
        obj = Flag.objects.get(uid=object_id)
        if isinstance(obj.content, GalleryItem):
            return obj.content.image.url
        return None

    get_image_url.allow_tags = True

    def get_actions(self, request):
        """Override to get rid of the default 'Delete selected objects' action"""
        actions = super(FlaggedContentAdmin, self).get_actions(request)
        del actions["delete_selected"]
        return actions

    def remove_flagged_content(self, request, queryset):
        """Deletes a flag and the object associated to it"""
        if request.POST.get("delete"):
            count = queryset.count()
            for flag in queryset:
                if flag.content:
                    if isinstance(flag.content, Post):
                        flag.content.state = Post.States.ARCHIVED.Value
                        flag.content.save()
                    else:
                        flag.content.delete()
                flag.delete()
            self.message_user(
                request,
                "Successfully deleted %(count)d flags and its content."
                % {"count": count},
            )
            return None

        context = {
            "queryset": queryset,
            "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
            "app_label": "users",
            "verbose_name_plural": "Flagged Content",
        }

        # Display the confirmation page
        return render(
            "admin/staff/delete_selected_confirmation_override.html",
            context,
            context_instance=template.RequestContext(request),
        )

    def remove_flag(self, request, queryset):
        """Remove just the flag."""
        queryset.delete()

    remove_flagged_content.short_description = "Remove flagged content"
    remove_flag.short_description = "Remove flag"


class StaffAdminViewOnly(admin.ModelAdmin):
    """View network reports."""

    list_display = ("name",)

    def has_module_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        return staff_group_check(request.user)

    def has_change_permission(self, request, obj=None):
        """Docstring for has_delete_permission."""
        return staff_group_check(request.user)

    def has_add_permission(self, request):
        """Docstring for has_add_permission."""
        return staff_group_check(request.user)

    def has_delete_permission(self, request, obj=None):
        """Docstring for has_delete_permission."""
        return staff_group_check(request.user)

    def has_edit_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        return staff_group_check(request.user)


class NetworkReportAdmin(StaffAdminViewOnly):
    def get_urls(self):
        """Override to include custom views."""
        from networks.views.networks import NetworksReportView

        urls = [path("", NetworksReportView.as_view(), name="networks-report")]
        return urls + super(NetworkReportAdmin, self).get_urls()


class Report(Network):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "networks report"
        app_label = "networks"


class UserStatusAdmin(StaffAdminViewOnly):
    def get_urls(self):
        """Override to include custom views."""
        # from django.conf.urls import url
        from networks.views.networks import UniversityInvitesReport

        urls = [path("", UniversityInvitesReport.as_view(), name="networks-report")]
        return urls + super(UserStatusAdmin, self).get_urls()


class UserInviteStatus(Network):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "User Engagement Status"
        app_label = "networks"


class NetworkReferalReportsAdmin(StaffAdminViewOnly):
    def get_urls(self):
        """Override to include custom views."""

        urls = [path("", NetworkReferalReports.as_view(), name="networks-referal")]
        return urls + super(NetworkReferalReportsAdmin, self).get_urls()


class NetworkReferalReportProxyModel(Network):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "Network Referals"
        app_label = "networks"


class NetworkEngagementsReportsAdmin(StaffAdminViewOnly):
    def get_urls(self):
        """Override to include custom views."""

        urls = [
            path("", NetworkEngagementsReports.as_view(), name="networks-engagement")
        ]
        return urls + super(NetworkEngagementsReportsAdmin, self).get_urls()


class NetworkEngagementsReportProxyModel(Network):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "Network Engagement"
        app_label = "networks"


class UserReportsAdmin(StaffAdminViewOnly):
    def get_urls(self):
        """Override to include custom views."""

        urls = [path("", UserReports.as_view(), name="user-report")]
        return urls + super(UserReportsAdmin, self).get_urls()


class UserReportProxyModel(Network):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "User Reports"
        verbose_name = "User Reports"
        app_label = "networks"


class StatusFilter(admin.SimpleListFilter):
    title = "subscription_status"
    parameter_name = "subscription_status"

    def lookups(self, request, model_admin):
        return (
            ("Paid", "Paid"),
            ("Cancelled", "Cancelled"),
            ("On Trial", "On Trial"),
            ("Expired", "Expired"),
        )

    def queryset(self, request, queryset):
        value = self.value()
        today = datetime.now()
        # return 'Expired'
        if value == "Paid":
            return queryset.filter(termination_date__isnull=True)
        elif value == "On Trial":
            return queryset.filter(
                trial_end__gte=today, termination_request_date__isnull=True
            )
        elif value == "Cancelled":
            return queryset.filter(cancelled=True).exclude(
                termination_request_date__lte=F("start_date")
            )
        elif value == "Expired":
            return queryset.filter(termination_date__lte=today)
        return queryset


class NetworkPlanStaffAdmin(admin.ModelAdmin):
    list_display = [
        "network",
        "subscription_template",
        "cancelled",
        "get_network_type",
        "status",
    ]
    search_fields = ["network__name"]
    list_filter = ["renewable_date", "subscription_template", StatusFilter]
    readonly_fields = ["termination_request_date", "created", "network", "user"]
    fieldsets = (
        ("Basic", {"fields": ["created", "network", "user"]}),
        (
            "Subscription Details",
            {
                "fields": [
                    "subscription_template",
                    "start_date",
                    "renewable_date",
                    # 'trial_end'
                    "subscription_created_date",
                    "number_of_seats",
                    "termination_request_date",
                    "termination_date",
                    "cancelled",
                    "stripe_subscription_id",
                ]
            },
        ),
    )

    login_form = StaffAdminAuthenticationForm

    def has_module_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        return staff_group_check(request.user)

    def has_change_permission(self, request, obj=None):
        """Docstring for has_delete_permission."""
        return staff_group_check(request.user)

    def has_add_permission(self, request):
        """Docstring for has_add_permission."""
        return staff_group_check(request.user)

    def has_delete_permission(self, request, obj=None):
        """Docstring for has_delete_permission."""
        return staff_group_check(request.user)

    def has_edit_permission(self, request, obj=None):
        """Docstring for has_edit_permission."""
        return staff_group_check(request.user)

    def has_permission(self, request):
        """
        Removed check for is_staff.
        """
        return staff_group_check(request.user)

    def get_network_type(self, obj):
        return obj.network.get_network_type_display()

    def by_status(self, obj):
        return obj.status

    def save_model(self, request, obj, form, change):
        from network_settings.models import SubscriptionTemplate

        if "subscription_template" in form.changed_data:
            # subscription = obj.get_subscription()
            # parsed_subscription = obj.get_plan_if_multiple(subscription)
            parsed_subscription = obj.get_parsed_subscription()
            subscription_period = (
                SubscriptionTemplate.RenewalFreequencies.MONTHLY.to_slug(
                    SubscriptionTemplate.RenewalFreequencies.MONTHLY.value
                )
            )
            if parsed_subscription.get("interval") == "year":
                subscription_period = (
                    SubscriptionTemplate.RenewalFreequencies.YEARLY.to_slug(
                        SubscriptionTemplate.RenewalFreequencies.YEARLY.value
                    )
                )
            response = obj.change_subscription_plan(
                subscription_template=obj.subscription_template,
                subscription_period=subscription_period,
                payment_id=None,
                is_trial=True,
            )

            messages.info(request, response)
        if "termination_date" in form.changed_data:
            response = obj.extend_trial(obj.termination_date)
            messages.info(request, response)
        if "renewable_date" in form.changed_data:
            response = obj.extend_trial(obj.renewable_date)
            messages.info(request, response)

        super().save_model(request, obj, form, change)

    def queryset(self, request):
        return self.model.objects.exclude(
            subscription_type=NetworkCurrentPlan.SubscriptionTypes.INDIVIDUAL.value
        )


class NetworkCurentPlan(NetworkCurrentPlan):
    """This is a proxy model.

    This is meant to add a section named networks report for the staff admin.
    """

    class Meta:
        """Docstring for meta."""

        # managed = False
        proxy = True
        verbose_name_plural = "network current plan"
        app_label = "network plan"


staff_admin.register(Report, NetworkReportAdmin)
# staff_admin.register(UserInviteStatus, UserStatusAdmin)
staff_admin.register(NetworkReferalReportProxyModel, NetworkReferalReportsAdmin)
staff_admin.register(UserReportProxyModel, UserReportsAdmin)
staff_admin.register(NetworkEngagementsReportProxyModel, NetworkEngagementsReportsAdmin)
staff_admin.register(NetworkCurrentPlan, NetworkPlanStaffAdmin)
# staff_admin.register(Profile, UserProfileAdmin)
# staff_admin.register(FlaggedContent, FlaggedContentAdmin)
