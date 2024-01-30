from django.contrib import admin
from notifications.models import (
    UserNotification,
    InAppNotificationType,
    InAppNotifications,
    UserNetworkNotificationSetting,
    UserContentNotification,
)

from django.utils.safestring import mark_safe


class UserNotificationAdmin(admin.ModelAdmin):
    pass


class UserNetworkNotificationSettingAdmin(admin.ModelAdmin):
    pass


class UserContentNotificationAdmin(admin.ModelAdmin):
    pass


class InAppNotificationTypeAdmin(admin.ModelAdmin):
    search_fields = ("slug",)
    list_display = (
        "name",
        "slug",
    )
    prepopulated_fields = {"slug": ("name",)}


class CustomInAppNotificationsAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "username",
        "network",
        "type_slug",
        "created",
        "body_stripped",
        "content_type",
        "view_reports",
    )
    search_fields = ("title", "body", "user__username", "inappnotification_type__slug")
    raw_id_fields = ("image", "user", "network", "account", "channel")
    ordering = ("-created",)

    def type_slug(self, obj):
        return obj.inappnotification_type.slug

    def username(self, obj):
        return obj.user.profile.get_full_name

    def body_stripped(self, obj):
        return obj.body[:70]

    def view_reports(self, obj):
        return mark_safe(
            "<a target='_blank' href='/notifications/report/%s/'>Report View</a>"
            % obj.uid
        )

    view_reports.short_description = ""
    view_reports.allow_tags = True


admin.site.register(UserNotification, UserNotificationAdmin)
admin.site.register(InAppNotificationType, InAppNotificationTypeAdmin)
admin.site.register(UserNetworkNotificationSetting, UserNetworkNotificationSettingAdmin)
admin.site.register(UserContentNotification, UserContentNotificationAdmin)
admin.site.register(InAppNotifications, CustomInAppNotificationsAdmin)
