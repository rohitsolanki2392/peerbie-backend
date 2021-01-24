from django.contrib import admin

# Register your models here.
from payments.models import Transaction, UsersCurrentPlan, RewardTrigger, Reward, PointTotal, DailyPoints

admin.site.register([Transaction, UsersCurrentPlan, RewardTrigger,
                     Reward, PointTotal
                     ])


class DailyPointsAdmin(admin.ModelAdmin):
    fields = ['user', 'daily_points', 'date', 'starting_points']


admin.site.register(DailyPoints, DailyPointsAdmin)
