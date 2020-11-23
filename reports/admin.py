from django.contrib import admin
from reports.models import TodoReport


class TodoReportAdmin(admin.ModelAdmin):
    list_display = ('day', 'user', 'channel', 'project')
    raw_id_fields = ('todo_list', 'project', 'user', 'channel')


admin.site.register(TodoReport, TodoReportAdmin)
