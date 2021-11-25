from django.contrib import admin
from issues.models import Issue, Product, ToDo, Customer


class IssueAdmin(admin.ModelAdmin):
    list_display = ('title', 'product', 'project', 'get_user', 'created')
    search_fields = ('title', 'description', 'user__username', 'network__name')
    raw_id_fields = ('network',)

    def get_user(self, obj):
        return obj.user.get_full_name()


class ToDoAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'get_user', 'created')
    search_fields = ('title', 'description', 'user__username', 'network__name')
    raw_id_fields = ('network',)
    list_filter = ('network', 'status',)

    def get_user(self, obj):
        return obj.user.get_full_name()

    class Meta:
        model = ToDo
        exclude = ('tags',)


class CustomerAdmin(admin.ModelAdmin):
    raw_id_fields = ('network', 'user')

    fieldsets = (
        ('Basic', {
            'fields': ['user', 'assignee', 'title', 'description', 'network',
                       'channel', 'status', 'priority']}),
        ('Privacy', {
            'fields': ['content_privacy', 'custom_privacy', 'product', 'project']}),
        ('Others', {
            'fields': ['tags', 'mentioned_users', 'elapsed_time', 'development_time',
                       'open_date', 'in_progress_date', 'fix_date', 'closed_date', 'share_url',
                       'one_off', 'due_time', 'estimated_time', 'deal_size', 'currency',
                       'sales_channel', 'deal_type', 'customer_type', 'address']
        })
    )


class ProductAdmin(admin.ModelAdmin):
    list_display = ('name',)


admin.site.register(Issue, IssueAdmin)
admin.site.register(Product, ProductAdmin)
admin.site.register(ToDo, ToDoAdmin)
admin.site.register(Customer, CustomerAdmin)
