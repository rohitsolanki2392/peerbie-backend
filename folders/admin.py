from django.contrib import admin
from folders.models import Folder, ToDoList


class FolderAdmin(admin.ModelAdmin):
    search_fields = (
        "name",
        "user__username",
        "user__first_name",
        "user__last_name",
        "network__name",
    )
    list_display = ("name", "user", "network")
    raw_id_fields = ("user", "network", "channel")
    list_filter = ("network__network_type",)

    def user_name(self, obj):
        return obj.user.username if obj.user else "--"


admin.site.register(Folder, FolderAdmin)
admin.site.register(ToDoList, FolderAdmin)
