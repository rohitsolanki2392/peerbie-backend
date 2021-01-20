from django.contrib import admin

# Register your models here.
from payments.models import Transaction, UsersCurrentPlan, RewardTrigger

admin.site.register([Transaction, UsersCurrentPlan, RewardTrigger])
