from django.contrib import admin

# Register your models here.

from manageable_apps.models import AppTemplateDepartment, AppTemplateIndustry, TableItem, AppTemplate, CustomApp
from networks.filters import Created, Modified


class TableItemAdmin(admin.ModelAdmin):
    search_fields = ("app", "user__username")
    list_display = ("app", "user", "state_info", "created", "modified")
    raw_id_fields = ["app", "user", "network"]
    list_filter = (Modified, Created)

    def state_info(self, obj):

        return obj.state["state"] if obj.state else ""


class CustomAppAdmin(admin.ModelAdmin):
    search_fields = ("title", "description", "network__name")
    list_display = ("title", "network","status")
    raw_id_fields = ["user", "network", "icon"]
    list_filter = (Modified, Created)

    def status(self, obj):
        return obj.status.get_status_display


class AppTemplateAdmin(admin.ModelAdmin):
    search_fields = ("title", "description")
    list_display = ("title", "network", "public")
    raw_id_fields = [
        "user", "network", "workflow_view_img", "list_view_img", 
        "board_view_img", "icon"
    ]
    list_filter = ("network__name", "public", Modified, Created)



admin.site.register(AppTemplateDepartment)
admin.site.register(AppTemplateIndustry)
admin.site.register(TableItem, TableItemAdmin)
admin.site.register(CustomApp, CustomAppAdmin)
admin.site.register(AppTemplate, AppTemplateAdmin)
