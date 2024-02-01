from django.contrib import admin

# Register your models here.

from manageable_apps.models import AppTemplateDepartment, AppTemplateIndustry, TableItem, AppTemplate, CustomApp
from networks.filters import Created, Modified


class TableItemAdmin(admin.ModelAdmin):
    search_fields = ("app", "user__username")
    list_display = ("app", "user", "state_info", "created", "modified")
    raw_id_fields = ["app", "user", "network"]
    list_filter = ("app", "network__network_type", Modified, Created)
    # form = PostForm

    def state_info(self, obj):

        return obj.state["state"] if obj.state else ""


admin.site.register(AppTemplateDepartment)
admin.site.register(AppTemplateIndustry)
admin.site.register(TableItem, TableItemAdmin)
admin.site.register(AppTemplate)
admin.site.register(CustomApp)


