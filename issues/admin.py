from django.contrib import admin
from issues.models import Issue, Product, ToDo, Customer


class IssueAdmin(admin.ModelAdmin):
    list_display = ('title', 'product', 'project', 'get_user', 'created')
    search_fields = ('title', 'description', 'user__username', 'network__name')
    raw_id_fields = ('network',)

    def get_user(self, obj):
        return obj.user.get_full_name()


class ToDoAdmin(admin.ModelAdmin):
    list_display = ('title', 'product', 'project', 'get_user', 'created')
    search_fields = ('title', 'description', 'user__username', 'network__name')
    raw_id_fields = ('network',)
    list_filter = ('network', 'status',)

    def get_user(self, obj):
        return obj.user.get_full_name()


class CustomerAdmin(admin.ModelAdmin):
    raw_id_fields = ('network', 'user')

    fieldsets = (
        ('Basic', {
            'fields': ['user', 'assignee', 'title', 'description', 'type', 'network',
                       'channel', 'tags', 'mentioned_users', 'status', 'priority']}),
        ('Privacy', {
            'fields': ['content_privacy', 'custom_privacy', 'product', 'project']}),
    )


class ProductAdmin(admin.ModelAdmin):
    list_display = ('name',)


admin.site.register(Issue, IssueAdmin)
admin.site.register(Product, ProductAdmin)
admin.site.register(ToDo, ToDoAdmin)
admin.site.register(Customer, CustomerAdmin)
