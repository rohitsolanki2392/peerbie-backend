from django.contrib import admin
from reports.models import TodoReport


class TodoReportAdmin(admin.ModelAdmin):
    list_display = (
        "day",
        "user",
        "todo_list",
        "channel",
        "project",
        "assignment_count",
        "completion_count",
        "avg_time_delay",
        "avg_duration",
        "avg_dev_time",
    )
    raw_id_fields = ("todo_list", "project", "user", "channel")

    search_fields = (
        "user",
        "todo_list__name",
        "channel__name",
        "project__name",
        "user__username",
        "user__first_name",
    )

    list_filter = ("day",)


admin.site.register(TodoReport, TodoReportAdmin)
