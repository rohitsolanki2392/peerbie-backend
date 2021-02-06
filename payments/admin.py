from django.contrib import admin, messages

# Register your models here.
from payments.models import (Transaction, UsersCurrentPlan, RewardTrigger,
                             Reward, PointTotal, DailyPoints, WeeklyPoints)

admin.site.register([Transaction, RewardTrigger])


class UsersCurrentPlanAdmin(admin.ModelAdmin):
    list_display = ['network', 'user', 'subscription_template', 'cancelled', 'get_network_type', 'status']
    search_fields = ['network__name']
    list_filter = ['renewable_date', 'user']
    readonly_fields = ['termination_request_date', 'created', 'network', 'user']
    fieldsets = (
        ('Basic', {
            'fields': ['created', 'network', 'user']
        }),
        ('Subscription Details', {
            'fields': ['subscription_template', 'start_date', 'renewable_date',
                       # 'trial_end'
                       'subscription_created_date', 'number_of_seats',
                       'termination_request_date', 'termination_date', 'cancelled', 'stripe_subscription_id']})
    )

    def get_network_type(self, obj):
        return obj.network.get_network_type_display()

    def save_model(self, request, obj, form, change):
        from network_settings.models import SubscriptionTemplate
        if 'subscription_template' in form.changed_data:
            subscription = obj.get_subscription()
            subscription_period = SubscriptionTemplate.RenewalFreequencies.MONTHLY.to_slug(
                    SubscriptionTemplate.RenewalFreequencies.MONTHLY.value)
            if subscription.get('plan', {}).get('interval') == 'year':
                subscription_period = SubscriptionTemplate.RenewalFreequencies.YEARLY.to_slug(
                    SubscriptionTemplate.RenewalFreequencies.YEARLY.value)
            response = obj.change_subscription_plan(
                subscription_template=obj.subscription_template,
                subscription_period=subscription_period, payment_id=None)

            messages.info(request, response)
        if 'termination_date' in form.changed_data:
            response = obj.extend_trial(obj.termination_date)
            messages.info(request, response)
        if 'renewable_date' in form.changed_data:
            response = obj.extend_trial(obj.renewable_date)
            messages.info(request, response)

        super().save_model(request, obj, form, change)


class RewardsAdmin(admin.ModelAdmin):
    list_display = ['created', 'user', 'reward_type', 'reward_value',
                    'reward_trigger', 'network']
    fields = ['user', 'reward_type', 'reward_value', 'reward_trigger', 'network',
              'content_uid', 'content_type']
    readonly_fields = ('content_uid', 'content_type')


class TotalPointsAdmin(admin.ModelAdmin):
    fields = ['user', 'total', 'network']


class DailyPointsAdmin(admin.ModelAdmin):
    fields = ['user', 'daily_points', 'date', 'starting_points']


class WeeklyPointsAdmin(admin.ModelAdmin):
    fields = ['user', 'weekly_points', 'date', 'starting_points']


admin.site.register(Reward, RewardsAdmin)
admin.site.register(PointTotal, TotalPointsAdmin)
admin.site.register(DailyPoints, DailyPointsAdmin)
admin.site.register(UsersCurrentPlan, UsersCurrentPlanAdmin)

admin.site.register(WeeklyPoints, WeeklyPointsAdmin)
