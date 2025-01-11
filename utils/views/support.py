import inspect

from django.http import HttpResponse
from django.urls import reverse

# from django.db.models import Max
from django.utils.translation import ugettext as _
from api.exceptions import ErrorNotFound
from devices.models import AppVersion
from django.utils import translation

from rest_framework.response import Response
from rest_framework import status
from rest_framework import generics


# Utilities
def section(func):
    """Simple decorator to mark methods as sections"""
    setattr(func, "_is_section", True)
    return func


# The View
class SupportView(generics.GenericAPIView):
    allowed_methods = ["get"]

    def get_queryset(self):
        return []

    @property
    def sections(self):
        """Returns a list of methods whose names start with 'get_'"""
        f = lambda m: getattr(m, "_is_section", False)
        return [n for n, m in inspect.getmembers(self.__class__, f)]

    def get(self, request, section=None):
        """Welcome message and section list"""
        if section:
            # get the method by name and return the result
            getter = getattr(self, section, None)
            if not getter:
                raise ErrorNotFound

            result = getter()
        else:
            # generate a list of sections
            result = {}
            for section in self.sections:
                result[section] = reverse(
                    "support-section", args=(), kwargs={"section": section}
                )

        return Response(result, status=status.HTTP_200_OK)

    @section
    def welcome(self):
        """Goofy test message"""
        return "Welcome stranger!"

    @section
    def categories(self):
        """Returns a list of serialized categories"""
        from posts.models import Category, Post

        return {
            "offerCategories": [
                c.serialized_data
                for c in Category.objects.filter(type=Post.Types.OFFER.value).order_by(
                    "name"
                )
            ],
            "eventCategories": [
                c.serialized_data
                for c in Category.objects.filter(type=Post.Types.EVENT.value).order_by(
                    "name"
                )
            ],
            "postCategories": [
                c.serialized_data
                for c in Category.objects.filter(type=Post.Types.POST.value).order_by(
                    "name"
                )
            ],
            "conditions": [  # {"slug": u'none', "name": _('None')},
                {"slug": "new", "name": _("New")},
                {"slug": "used", "name": _("Used")},
                {"slug": "needs_fixing", "name": _("Needs Fixing")},
                {"slug": "open_box", "name": _("Open Box")},
                {"slug": "refurbished", "name": _("Refurbished")},
            ],
        }

    @section
    def flagReasons(self):
        """Exposes the reasons why an object can be flagged"""
        from generic.models import Flag

        result = {}
        for model, entries in Flag.get_reasons().items():
            result[model.lower()] = entries

        return result

    # @section
    # def offerFilters(self):
    #     """Exposes the filters the client can use on offers"""
    #     return {
    #         'merchant': 'Merchant Deals',
    #         'user': 'User Deals',
    #         'expiring': 'Expiring (1 day)',
    #         'newest': 'Newest (Today)',
    #     }

    @section
    def eventCategories(self):
        """Exposes all categories used to catalog events"""
        from posts.models import Post, Category

        return [
            c.serialized_data
            for c in Category.objects.filter(type=Post.Types.EVENT.value).order_by(
                "name"
            )
        ]

    @section
    def rsvpFilters(self):
        from generic.models import RSVP

        return RSVP.Attending.as_user_friendly_slugs()

    @section
    def latestVersion(self):
        """Returns the latest version for all apps.py"""

        result = {}

        for v in AppVersion.objects.all():
            app = AppVersion.App.to_slug(v.app)
            if "app" not in result:
                result[app] = v.version

        return result

    @section
    def networkTypes(self):
        """Exposes all Group Types used in Groups"""
        from django.conf import settings

        return [
            {"name": item[1].capitalize(), "index": item[0]}
            for item in [
                (settings.CONFIGURATIONS[i]["value"], i.title())
                for i in settings.CONFIGURATIONS.keys()
            ]
        ]

    @section
    def offerCategories(self):
        """Exposes all categories used to catalog events"""
        from posts.models import Post, Category

        return {
            "key": [
                c.serialized_data
                for c in Category.objects.filter(type=Post.Types.OFFER.value).order_by(
                    "name"
                )
            ]
        }

    @section
    def networkSettings(self):
        from django.conf import settings

        return settings.CONFIGURATIONS

    @section
    def roleDetails(self):
        import copy
        from network_settings.models import GROUP_ROLES

        result = copy.deepcopy(GROUP_ROLES)
        for i in result:
            for k in result[i]:
                result[i][k]["name"] = translation.gettext(result[i][k]["name"])
        return result

    @section
    def offerFilters(self):
        from posts.models import Post, Category

        return {
            "categories": [
                c.serialized_data
                for c in Category.objects.filter(type=Post.Types.OFFER.value).order_by(
                    "name"
                )
            ],
            "conditions": [
                {"slug": "none", "name": _("None")},
                {"slug": "new", "name": _("New")},
                {"slug": "used", "name": _("Used")},
                {"slug": "needs_fixing", "name": _("Needs Fixing")},
                {"slug": "open_box", "name": _("Open Box")},
                {"slug": "refurbished", "name": _("Refurbished")},
            ],
        }

    @section
    def SubscriptionTemplateStatus(self):
        from payments.models import Transaction
        from network_settings.models import SubscriptionTemplate

        return {
            "status": Transaction.MembershipStatus.as_user_friendly_slugs(),
            "renewalStatus": SubscriptionTemplate.RenewalFreequencies.as_user_friendly_slugs(),
            "trialPeriod": Transaction.TrialChoices.as_user_friendly_slugs(),
        }

    @section
    def IssueStatus(self):
        return {
            "IssueStatus": [
                ("open", _("OPEN")),
                ("in_progress", _("IN_PROGRESS")),
                ("fixed", _("FIXED")),
                ("closed", _("CLOSED")),
                ("pool", _("POOL")),
                ("released", _("RELEASED")),
            ]
        }

    @section
    def CustomerStates(self):
        return {
            "CustomerStates": [
                ("open", _("OPEN")),
                ("in_progress", _("IN_PROGRESS")),
                ("fixed", _("FIXED")),
                ("closed", _("CLOSED")),
                ("pool", _("POOL")),
                ("released", _("RELEASED")),
            ]
        }

    @section
    def MuteSettings(self):
        from notifications.models import UserNotification

        return {
            "notificationMethod": UserNotification.NotificationMethod.as_user_friendly_slugs(),
            "mutePeriod": UserNotification.MutePeriod.as_user_friendly_slugs(),
            "notificationType": UserNotification.NotificationType.as_user_friendly_slugs(),
        }

    @section
    def reminderOptions(self):
        # from generic.models import Reminder
        return {
            "reminderOptions": [
                ("in_twenty_minutes", _("In Twenty Minutes")),
                ("in_one_hour", _("In One Hour")),
                ("in_three_hours", _("In Three Hours")),
                ("tomorrow", _("Tomorrow")),
                ("next_week", _("Next Week")),
            ],
            "eventReminderOptions": [
                ("event_time", _("Event Time")),
                ("five_minutes_before", _("Five Minutes Before")),
                ("ten_minutes_before", _("Ten Minutes Before")),
                ("fifteen_minutes_before", _("Fifteen Minutes Before")),
                ("thirty_minutes_before", _("Thirty Minutes Before")),
                ("one_hour_before", _("One Hour Before")),
                ("two_hour_before", _("Two Hour Before")),
                ("one_day_before", _("One Day Before")),
                ("two_day_before", _("Two Day Before")),
                ("one_week_before", _("One Week Before")),
            ],
        }

    @section
    def Services(self):
        # from network_settings.models import Service
        return {"services": []}

    @section
    def ToDoStatus(self):
        return {
            "ToDoStatus": [
                ("open", _("OPEN")),
                ("in_progress", _("IN_PROGRESS")),
                ("paused", _("PAUSED")),
                ("closed", _("CLOSED")),
                ("done", _("DONE")),
                ("undone", _("UNDONE")),
            ]
        }

    @section
    def AllowedFields(self):
        return {
            "fields": [
                "BooleanField",
                "DateField",
                "DateTimeField",
                "FileField",
                "ChoiceField",
                "FloatField",
                "IntegerField",
                "TextField",
            ]
        }
    
def health_check(request):
    return HttpResponse("ok")