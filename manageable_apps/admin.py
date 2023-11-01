from django.contrib import admin

# Register your models here.

from manageable_apps.models import AppTemplateDepartment, AppTemplateIndustry



admin.site.register(AppTemplateDepartment)
admin.site.register(AppTemplateIndustry)

