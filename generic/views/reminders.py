# from datetime import datetime
import ast
from .generic import (
    GenericForUserListView,
    GenericDetailView,
    GenericForContentListView,
)

from ..models import Reminder

# from offers.models import Offer

# from notifications.models import InAppNotificationType

from django.utils.translation import ugettext as _
from api.exceptions import ErrorBadRequest

from rest_framework.response import Response
from rest_framework import status

from django.shortcuts import get_object_or_404
from ..serializers import ReminderSerializer
from issues.models import ToDo, Issue, Customer
from posts.models import Post


class ParseError(Exception):
    pass


class ReminderForUserListView(GenericForUserListView):
    __generic_class__ = Reminder
    serializer_class = ReminderSerializer

    def filter_hook(self, queryset):
        """Override to apply an arbitrary filter on the objects returned"""
        return queryset

    def create_hook(self, obj):
        "Log a like on an offer"

        reminder_option = self.data.get("reminder_option", None)
        event_reminder_option = self.data.get("event_reminder_option", None)
        # reminder_at = self.data.get('reminder', None)
        repeat = self.data.get("repeat", "")
        if repeat in ["True", "true", True, 1, "1"]:
            repeat = True
        elif repeat in ["False", "false", False, 0, "0"]:
            repeat = False
        original_pk = obj.pk
        Reminder.objects.filter(
            content_uid=obj.content_uid, content_type=obj.content_type
        ).delete()
        if reminder_option:
            try:
                reminder_option = ast.literal_eval(reminder_option)
            except:
                raise ErrorBadRequest("Invalid reminder_option")
            for item in reminder_option:
                try:
                    reminder_option_key = Reminder.ReminderPeriod.from_slug(item)
                except KeyError:
                    raise ErrorBadRequest(_("Invalid 'reminder_option"))
                obj.pk = None
                obj.reminder_option = reminder_option_key
                obj.repeat = repeat
                obj.end = False
                obj.reminder_at = reminder_option[item]
                obj.save()
                if isinstance(obj.content, ToDo) and obj.content.assignee:
                    if obj.content.assignee != obj.user:
                        obj.pk = None
                        obj.user = obj.content.assignee
                        obj.save()

        if event_reminder_option:
            try:
                event_reminder_option = ast.literal_eval(event_reminder_option)
            except:
                raise ErrorBadRequest("Invalid event_reminder_option")
            for item in event_reminder_option:
                try:
                    reminder_option_key = Reminder.EventReminderOptions.from_slug(item)
                except KeyError:
                    raise ErrorBadRequest(_("Invalid 'reminder_option"))
                obj.pk = None
                obj.event_reminder_option = reminder_option_key
                obj.repeat = repeat
                obj.end = False
                obj.reminder_at = event_reminder_option[item]
                obj.save()

                if isinstance(obj.content, ToDo) and obj.content.assignee:
                    if obj.content.assignee != obj.user:
                        obj.pk = None
                        obj.user = obj.content.assignee
                        obj.save()
        Reminder.objects.filter(pk=original_pk).delete()


class ReminderDetailView(GenericDetailView):
    __generic_class__ = Reminder
    serializer_class = ReminderSerializer

    def put(self, request, username, pk):
        reminder = get_object_or_404(Reminder, pk=pk)
        reminder_option = self.data.get("reminder_option", None)
        event_reminder_option = self.data.get("event_reminder_option", None)
        reminder_at = self.data.get("reminder", None)
        repeat = self.data.get("repeat", "")
        if reminder_option:
            reminder.reminder_option = Reminder.ReminderPeriod.from_slug(
                reminder_option
            )

        if event_reminder_option:
            reminder.event_reminder_option = Reminder.EventReminderOptions.from_slug(
                event_reminder_option
            )
        if repeat in ["True", "true", True, 1, "1"]:
            repeat = True
        elif repeat in ["False", "false", False, 0, "0"]:
            repeat = False
        reminder.repeat = repeat
        reminder.end = False
        reminder.reminder_at = reminder_at
        reminder.save()
        return Response(reminder.serialized_data, status=status.HTTP_201_CREATED)


class ReminderForPostListView(GenericForContentListView):
    __generic_class__ = Reminder
    __content_class__ = Post
    serializer_class = ReminderSerializer


class ReminderForToDoListView(GenericForContentListView):
    __generic_class__ = Reminder
    __content_class__ = ToDo
    serializer_class = ReminderSerializer


class ReminderForIssueListView(GenericForContentListView):
    __generic_class__ = Reminder
    __content_class__ = Issue
    serializer_class = ReminderSerializer


class ReminderForCustomerListView(GenericForContentListView):
    __generic_class__ = Reminder
    __content_class__ = Customer
    serializer_class = ReminderSerializer
