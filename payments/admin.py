from django.contrib import admin

# Register your models here.
from payments.models import (Transaction, UsersCurrentPlan, RewardTrigger,
                             Reward, PointTotal, DailyPoints, WeeklyPoints)

admin.site.register([Transaction, UsersCurrentPlan, RewardTrigger])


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

admin.site.register(WeeklyPoints, WeeklyPointsAdmin)
