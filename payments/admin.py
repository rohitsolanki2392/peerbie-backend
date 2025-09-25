from datetime import datetime

from django.contrib import admin, messages

# Register your models here.
from django.contrib.admin.templatetags.admin_urls import add_preserved_filters
from django.db.models import F
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.http import urlquote
from django.utils.safestring import mark_safe

# from stripe import Coupon
from django.utils.translation import gettext as _

from payments.forms import CouponCodeAdminForm
from payments.models import (
    Transaction,
    NetworkCurrentPlan,
    RewardTrigger,
    Reward,
    PointTotal,
    DailyPoints,
    WeeklyPoints,
    CouponCode,
)

admin.site.register([Transaction, RewardTrigger])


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


class NetworkPlanAdmin(admin.ModelAdmin):
    list_display = [
        "network",
        "subscription_template",
        "cancelled",
        "get_network_type",
        "status",
    ]
    search_fields = ["network__name"]
    list_filter = ["renewable_date", "subscription_template", StatusFilter]
    readonly_fields = [
        "termination_request_date",
        "created",
        "network_name",
        "user",
        "paid_amount",
        "manage_invoices",
        "latest_invoice_pdf",
    ]
    fieldsets = (
        ("Basic", {"fields": ["created", "network_name", "user"]}),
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
                    "paid_amount",
                    "manage_invoices",
                    "latest_invoice_pdf",
                    "termination_request_date",
                    "termination_date",
                    "cancelled",
                    "stripe_subscription_id",
                ]
            },
        ),
    )

    def network_name(self, obj):
        url = reverse(
            "admin:networks_network_change",
            args=(obj.network.uid if obj.network else None,),
        )
        return mark_safe("<a href='%s'>%s</a>" % (url, obj.network.name))

    network_name.allow_tags = True

    def render_change_form(self, request, context, *args, **kwargs):
        """We need to update the context to show the button."""
        context.update(
            {
                "show_cancel_plan": True,
                "show_close": True,
            }
        )
        return super().render_change_form(request, context, *args, **kwargs)

    def latest_invoice_pdf(self, obj):
        invoice_url = obj.generate_invoice_url
        if invoice_url:
            return mark_safe(
                "<a href='%s' target='_blank'>View Latest invoice</a>" % invoice_url
            )
        return mark_safe("<a href='#' > No invoice generated yet</a>")

    def manage_invoices(self, obj):
        url = reverse("payments:subscriptions_invoice", kwargs={"uid": obj.uid})
        return mark_safe(
            "<a href='%s' class='btn btn-primary' target='_blank'>Manage/Pay Invoice</a>"
            % url
        )

    latest_invoice_pdf.allow_tags = True
    manage_invoices.allow_tags = True

    def get_network_type(self, obj):
        return obj.network.get_network_type_display()

    def by_status(self, obj):
        return obj.status

    def response_post_save_change(self, request, obj):
        """This method is called by `self.changeform_view()` when the form
        was submitted successfully and should return an HttpResponse.
        """
        # Check that you clicked the button `_save_and_copy`
        if "_cancel_plan" in request.POST:
            opts = self.model._meta
            preserved_filters = self.get_preserved_filters(request)
            try:
                response = obj.delete_stripe_subscription()
                msg_dict = {
                    "name": opts.verbose_name,
                    "obj": format_html(
                        '<a href="{}">{}</a>', urlquote(request.path), obj
                    ),
                }
                msg = format_html(
                    _("The {name} “{obj}” was cancelled successfully."), **msg_dict
                )
                messages.info(request, response)
                self.message_user(request, msg, messages.SUCCESS)
            except Exception as e:
                messages.error(request, str(e))
            redirect_url = request.path
            redirect_url = add_preserved_filters(
                {"preserved_filters": preserved_filters, "opts": opts}, redirect_url
            )
            return HttpResponseRedirect(redirect_url)
        return super().response_post_save_change(request, obj)

    def save_model(self, request, obj, form, change):
        from network_settings.models import SubscriptionTemplate

        if obj.is_appsumo:
            messages.info(
                request,
                "This is a appsumo applied network changes wont be reflected in stripe",
            )
        elif "subscription_template" in form.changed_data:
            parsed_subscription = obj.get_parsed_subscription()
            # parsed_subscription = obj.get_plan_if_multiple(subscription)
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
        elif "termination_date" in form.changed_data:
            response = obj.extend_trial(obj.termination_date)
            messages.info(request, response)
        elif "renewable_date" in form.changed_data:
            response = obj.extend_trial(obj.renewable_date)
            messages.info(request, response)
        elif "number_of_seats" in form.changed_data:
            response = obj.update_subscription(obj.number_of_seats, None)
            messages.info(request, response)
        super().save_model(request, obj, form, change)

    def queryset(self, request):
        return self.model.objects.exclude(
            subscription_type=NetworkCurrentPlan.SubscriptionTypes.INDIVIDUAL.value
        )


class RewardsAdmin(admin.ModelAdmin):
    list_display = [
        "created",
        "user",
        "reward_type",
        "reward_value",
        "reward_trigger",
        "network",
    ]
    fields = [
        "user",
        "reward_type",
        "reward_value",
        "reward_trigger",
        "network",
        "description",
        "content_uid",
        "content_type",
        "granted_by",
    ]
    readonly_fields = ("content_uid", "content_type")


class TotalPointsAdmin(admin.ModelAdmin):
    fields = ["user", "total", "network"]


class DailyPointsAdmin(admin.ModelAdmin):
    fields = ["user", "daily_points", "date", "starting_points"]


class WeeklyPointsAdmin(admin.ModelAdmin):
    fields = ["user", "weekly_points", "date", "starting_points"]


class UserPlanAdmin(admin.ModelAdmin):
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

    def get_network_type(self, obj):
        return obj.network.get_network_type_display()

    def by_status(self, obj):
        return obj.status

    def save_model(self, request, obj, form, change):
        from network_settings.models import SubscriptionTemplate

        if "subscription_template" in form.changed_data:
            subscription = obj.get_subscription()
            parsed_subscription = obj.get_plan_if_multiple(subscription)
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
            )

            messages.info(request, response)
        if "termination_date" in form.changed_data:
            response = obj.extend_trial(obj.termination_date)
            messages.info(request, response)
        if "renewable_date" in form.changed_data:
            response = obj.extend_trial(obj.renewable_date)
            messages.info(request, response)

        super().save_model(request, obj, form, change)


class CouponAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "network_type", "country", "active", "expiry"]
    autocomplete_fields = ["network", "country"]
    form = CouponCodeAdminForm
    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "name",
                    "code",
                    "stripe_coupon_code",
                    "network",
                    "network_type",
                    "country",
                    "expiry",
                    "active",
                    "is_global",
                ]
            },
        ),
        (
            "Advanced Details",
            {
                "fields": [
                    "coupon_type",
                    "coupon_category",
                    "subscription_template",
                    "payment_required",
                    "seats",
                    "renewal_freequency",
                ]
            },
        ),
    )


admin.site.register(Reward, RewardsAdmin)
admin.site.register(PointTotal, TotalPointsAdmin)
admin.site.register(DailyPoints, DailyPointsAdmin)
admin.site.register(NetworkCurrentPlan, NetworkPlanAdmin)
# admin.site.register(UsersCurrentPlan, UserPlanAdmin)
admin.site.register(WeeklyPoints, WeeklyPointsAdmin)
admin.site.register(CouponCode, CouponAdmin)