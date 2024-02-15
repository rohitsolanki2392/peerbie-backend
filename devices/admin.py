import json
from django.contrib import admin
from django import forms
from django.contrib import messages
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import render

from utils.forms.widgets.location import LocationFormField

from .models import (
    Device,
    Record,
    NotificationReceipt,
    AppVersion,
    OnDemandNotification,
)
from .filters import EmailFilter, LocationFilter  # ,UserTypeFilter
from .tasks import send_ondemand_notification
from networks.filters import Created


class RecordForm(forms.ModelForm):
    point = LocationFormField()

    class Meta:
        fields = "__all__"
        model = Record


class RecordAdmin(admin.ModelAdmin):
    # search_fields = ['device']
    list_display = ["created", "os_name", "udid"]
    raw_id_fields = ["device"]
    form = RecordForm

    def os_name(self, obj):
        return obj.device.get_os_display()

    os_name.short_description = "OS"

    def udid(self, obj):
        return obj.device.udid

    udid.short_description = "UDID"


class OnDemandNotificationAdmin(admin.ModelAdmin):

    list_display = ["title", "body", "targetedDevices", "created"]

    class Meta:
        model = OnDemandNotification


class NotificationForm(forms.ModelForm):

    _selected_action = forms.CharField(widget=forms.MultipleHiddenInput)

    body = forms.CharField(widget=forms.Textarea)

    class Meta:
        model = OnDemandNotification
        exclude = ("targetedDevices", "uid")

    class Media:
        js = ("admin/js/admin/RelatedObjectLookups.js",)


class DeviceAdmin(admin.ModelAdmin):
    list_display = [
        "udid",
        "os_name",
        "user",
        "city",
        "has_token",
        "network",
        "created",
        "modified",
    ]
    search_fields = (
        "udid",
        "email",
        "city__name",
        "city__state__name",
        "user__username",
        "user__profile__city__state__name",
        "user__profile__city__name",
    )
    raw_id_fields = ["user", "city", "network"]
    list_filter = ["os", LocationFilter, EmailFilter, Created]  # , UserTypeFilter,

    def os_name(self, obj):
        return obj.get_os_display()

    os_name.short_description = "OS"

    def username(self, obj):
        return obj.user.username if obj.user else ""

    username.short_description = "User"

    def has_token(self, obj):
        return True if obj.token else False

    has_token.boolean = True
    has_token.short_description = "Token present"

    def get_queryset(self, request):
        return Device.objects.get_queryset(fetch_all=True)

    def reset_notificationreceipts(self, request, queryset):
        "Removes all notification receipts for the specified devices"

        for device in queryset:
            NotificationReceipt.objects.filter(device=device).delete()
        messages.add_message(request, messages.INFO, "Notification receipts cleared")

    reset_notificationreceipts.description = "Reset notification receipts"

    def send_notification(self, request, devices):
        form = NotificationForm(initial={"_selected_action": "_selected_action"})
        if request.method == "POST" and "send" in request.POST:
            form = NotificationForm(request.POST)
            if form.is_valid():
                # name = form.cleaned_data['title']
                # body = form.cleaned_data['body']
                # url = form.cleaned_data['url']
                ondemand_notification = form.save()
                ondemand_notification.targetedDevices = len(devices)
                ondemand_notification.save()

                for device in devices:
                    send_ondemand_notification(
                        str(device.udid), str(ondemand_notification.uid), None
                    )
                self.message_user(
                    request,
                    "Notifications has been sent to the selected devices were news update notification is enabled",
                )

                return HttpResponseRedirect(request.get_full_path())

        # if not form:
        #     form = NotificationForm(initial={'_selected_action': request.POST.getlist(admin.ACTION_CHECKBOX_NAME)})
        devices = [device for device in devices]
        return render(
            request,
            "send_notification.html",
            {"devices": devices, "form": form, "title": "Send Notification to devices"},
        )

    send_notification.short_description = "Send Notification"

    actions = [reset_notificationreceipts, send_notification]


class AppVersionAdmin(admin.ModelAdmin):
    list_display = ["name", "version"]


def get_notification(request):
    id = request.GET["id"]
    notification = OnDemandNotification.objects.get(uid=id)
    data = {
        "title": notification.title,
        "body": notification.body,
        "url": notification.url,
    }
    return HttpResponse(json.dumps(data))


admin.site.register(Device, DeviceAdmin)
admin.site.register(Record, RecordAdmin)
admin.site.register(OnDemandNotification, OnDemandNotificationAdmin)
admin.site.register(AppVersion, AppVersionAdmin)
