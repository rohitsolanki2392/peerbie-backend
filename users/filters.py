from django.contrib.admin import SimpleListFilter
from datetime import timedelta
from django.utils import timezone
from django.db.models import Q


class CustomUsedDateFilter(SimpleListFilter):

    title = "Used Date"
    parameter_name = "used"

    def lookups(self, request, model_admin):
        """
        Returns a list of tuples. The first element in each
        tuple is the coded value for the option that will
        appear in the URL query. The second element is the
        human-readable name for the option that will appear
        in the right sidebar.
        """
        lst = [
            ("Today", "Today"),
            ("Last 7 Days", "Last 7 Days"),
            ("Last 30 Days", "Last 30 Days"),
            ("Last 60 Days", "Last 60 Days"),
            ("Last 90 Days", "Last 90 Days"),
            ("This Year", "This Year"),
        ]

        return lst

    def queryset(self, request, queryset):
        """
        Returns the filtered queryset based on the value
        provided in the query string and retrievable via
        `self.value()`.
        """
        now = timezone.now()
        # When time zone support is enabled, convert "now" to the user's time
        # zone so Django's definition of "Today" matches what the user expects.
        if timezone.is_aware(now):
            now = timezone.localtime(now)

        today = now.replace(hour=0, minute=0, second=0, microsecond=0)

        tomorrow = today + timedelta(days=1)
        next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        sixty_days_ago = today - timedelta(days=60)
        ninety_days_ago = today - timedelta(days=90)

        if not self.value():
            return queryset
        if self.value() == "Today":
            return queryset.filter(used__gte=str(today), used__lt=str(tomorrow))
        elif self.value() == "Last 7 Days":
            return queryset.filter(
                used__gte=str(seven_days_ago), used__lt=str(tomorrow)
            )
        elif self.value() == "Last 30 Days":
            return queryset.filter(
                used__gte=str(thirty_days_ago), used__lt=str(tomorrow)
            )
        elif self.value() == "Last 60 Days":
            return queryset.filter(
                used__gte=str(sixty_days_ago), used__lt=str(tomorrow)
            )
        elif self.value() == "Last 90 Days":
            return queryset.filter(
                used__gte=str(ninety_days_ago), used__lt=str(tomorrow)
            )
        elif self.value() == "This Year":
            return queryset.filter(
                used__gte=today.replace(month=1, day=1), used__lt=str(next_year)
            )


class CustomCreatedDateFilter(SimpleListFilter):

    title = "Created Date"
    parameter_name = "created"

    def lookups(self, request, model_admin):
        lst = [
            ("Today", "Today"),
            ("Last 7 Days", "Last 7 Days"),
            ("Last 30 Days", "Last 30 Days"),
            ("Last 60 Days", "Last 60 Days"),
            ("Last 90 Days", "Last 90 Days"),
            ("This Year", "This Year"),
        ]

        return lst

    def queryset(self, request, queryset):
        now = timezone.now()
        # When time zone support is enabled, convert "now" to the user's time
        # zone so Django's definition of "Today" matches what the user expects.
        if timezone.is_aware(now):
            now = timezone.localtime(now)

        today = now.replace(hour=0, minute=0, second=0, microsecond=0)

        tomorrow = today + timedelta(days=1)
        next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        sixty_days_ago = today - timedelta(days=60)
        ninety_days_ago = today - timedelta(days=90)

        if not self.value():
            return queryset
        if self.value() == "Today":
            return queryset.filter(created__gte=str(today), created__lt=str(tomorrow))
        elif self.value() == "Last 7 Days":
            return queryset.filter(
                created__gte=str(seven_days_ago), created__lt=str(tomorrow)
            )
        elif self.value() == "Last 30 Days":
            return queryset.filter(
                created__gte=str(thirty_days_ago), created__lt=str(tomorrow)
            )
        elif self.value() == "Last 60 Days":
            return queryset.filter(
                created__gte=str(sixty_days_ago), created__lt=str(tomorrow)
            )
        elif self.value() == "Last 90 Days":
            return queryset.filter(
                created__gte=str(ninety_days_ago), created__lt=str(tomorrow)
            )
        elif self.value() == "This Year":
            return queryset.filter(
                created__gte=today.replace(month=1, day=1), created__lt=str(next_year)
            )


class JoinedDateFilter(SimpleListFilter):

    title = "Joined Date"
    parameter_name = "joined"

    def lookups(self, request, model_admin):
        lst = [
            ("Today", "Today"),
            ("Last 7 Days", "Last 7 Days"),
            ("Last 30 Days", "Last 30 Days"),
            ("Last 60 Days", "Last 60 Days"),
            ("Last 90 Days", "Last 90 Days"),
            ("This Year", "This Year"),
        ]

        return lst

    def queryset(self, request, queryset):
        now = timezone.now()
        # When time zone support is enabled, convert "now" to the user's time
        # zone so Django's definition of "Today" matches what the user expects.
        if timezone.is_aware(now):
            now = timezone.localtime(now)

        today = now.replace(hour=0, minute=0, second=0, microsecond=0)

        tomorrow = today + timedelta(days=1)
        next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        sixty_days_ago = today - timedelta(days=60)
        ninety_days_ago = today - timedelta(days=90)

        if not self.value():
            return queryset
        if self.value() == "Today":
            return queryset.filter(
                user__date_joined__gte=str(today), user__date_joined__lt=str(tomorrow)
            )
        elif self.value() == "Last 7 Days":
            return queryset.filter(
                user__date_joined__gte=str(seven_days_ago),
                user__date_joined__lt=str(tomorrow),
            )
        elif self.value() == "Last 30 Days":
            return queryset.filter(
                user__date_joined__gte=str(thirty_days_ago),
                user__date_joined__lt=str(tomorrow),
            )
        elif self.value() == "Last 60 Days":
            return queryset.filter(
                user__date_joined__gte=str(sixty_days_ago),
                user__date_joined__lt=str(tomorrow),
            )
        elif self.value() == "Last 90 Days":
            return queryset.filter(
                user__date_joined__gte=str(ninety_days_ago),
                user__date_joined__lt=str(tomorrow),
            )
        elif self.value() == "This Year":
            return queryset.filter(
                user__date_joined__gte=today.replace(month=1, day=1),
                user__date_joined__lt=str(next_year),
            )


class SignUpFilter(SimpleListFilter):

    title = "Signup Flow"
    parameter_name = "signup-flow"

    def lookups(self, request, model_admin):
        lst = [
            ("WEB", "WEB"),
            ("IPHONE", "IOS"),
            ("ANDROID", "ANDROID"),
            ("BULK", "BULK"),
            ("EXTERNAL", "EXTERNAL"),
            ("WEB-AND", "WEB-AND"),
            ("WEB-IPHONE", "WEB-IPHONE"),
            ("MOBILE-WEB", "MOBILE-WEB"),
            ("OTHERS", "OTHERS"),
        ]
        return lst

    def queryset(self, request, queryset):

        if not self.value():
            return queryset
        if self.value() in [
            "WEB",
            "IPHONE",
            "ANDROID",
            "EXTERNAL",
            "WEB-AND",
            "WEB-IPHONE",
            "MOBILE-WEB",
            "BULK",
        ]:
            return queryset.filter(user_platform=self.value())
        if self.value() == "OTHERS":
            return queryset.exclude(referred_by_id__isnull=False).filter(
                Q(user_platform__isnull=True) | Q(user_platform="")
            )


class RecentActivityFilter(SimpleListFilter):

    title = "Recent Activity"
    parameter_name = "recent-activity"

    def lookups(self, request, model_admin):
        lst = [
            ("t", "Today"),
            ("lw", "Last Week"),
            ("lm", "Last Month"),
            ("l3m", "Last 3 Months"),
            ("ly", "Last Year"),
        ]

        return lst

    def queryset(self, request, queryset):
        now = timezone.now()
        # When time zone support is enabled, convert "now" to the user's time
        # zone so Django's definition of "Today" matches what the user expects.
        if timezone.is_aware(now):
            now = timezone.localtime(now)

        today = now.replace(hour=0, minute=0, second=0, microsecond=0)

        tomorrow = today + timedelta(days=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        ninety_days_ago = today - timedelta(days=90)
        year_ago = today - timedelta(days=365)
        if not self.value():
            return queryset
        if self.value() == "t":
            return queryset.filter(
                last_login__gte=str(today), last_login__lt=str(tomorrow)
            )
        elif self.value() == "lw":
            return queryset.filter(
                last_login__gte=str(seven_days_ago), last_login__lt=str(tomorrow)
            )
        elif self.value() == "lm":
            return queryset.filter(
                last_login__gte=str(thirty_days_ago), last_login__lt=str(tomorrow)
            )
        elif self.value() == "l3m":
            return queryset.filter(
                last_login__gte=str(ninety_days_ago), last_login__lt=str(tomorrow)
            )
        elif self.value() == "ly":
            return queryset.filter(
                last_login__gte=str(year_ago), last_login__lt=str(tomorrow)
            )


class DealSourceFilter(SimpleListFilter):

    title = "Deal Source"
    parameter_name = "deal_source"

    def lookups(self, request, model_admin):
        lst = [("0", "Paid")]
        return lst

    def choices(self, cl):
        for lookup, title in self.lookup_choices:
            yield {
                "selected": self.value() == lookup,
                "query_string": cl.get_query_string(
                    {
                        self.parameter_name: lookup,
                    },
                    [],
                ),
                "display": title,
            }

    def queryset(self, request, queryset):

        # offer_ct_id = ContentType.objects.get_for_model(Offer).id
        if not self.value():
            return queryset
        if self.value() == "0":
            return queryset.filter(merchant__aggregate=False)
