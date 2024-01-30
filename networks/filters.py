from django.contrib.admin import SimpleListFilter
from datetime import datetime, timedelta
from django.utils import timezone
from geo.models import Country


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
        # if today.month == 12:
        #     next_month = today.replace(year=today.year + 1, month=1, day=1)
        # else:
        #     next_month = today.replace(month=today.month + 1, day=1)
        next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        sixty_days_ago = today - timedelta(days=60)
        ninety_days_ago = today - timedelta(days=90)

        if not self.value():
            return queryset
        if self.value() == "Today":
            return queryset.filter(joined__gte=str(today), joined__lt=str(tomorrow))
        elif self.value() == "Last 7 Days":
            return queryset.filter(
                joined__gte=str(seven_days_ago), joined__lt=str(tomorrow)
            )
        elif self.value() == "Last 30 Days":
            return queryset.filter(
                joined__gte=str(thirty_days_ago), joined__lt=str(tomorrow)
            )
        elif self.value() == "Last 60 Days":
            return queryset.filter(
                joined__gte=str(sixty_days_ago), joined__lt=str(tomorrow)
            )
        elif self.value() == "Last 90 Days":
            return queryset.filter(
                joined__gte=str(ninety_days_ago), joined__lt=str(tomorrow)
            )
        elif self.value() == "This Year":
            return queryset.filter(
                joined__gte=today.replace(month=1, day=1), joined__lt=str(next_year)
            )


class LastSignInUserFilter(SimpleListFilter):

    title = "Last Sign In"
    parameter_name = "last-sign-in"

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
        # if today.month == 12:
        #     next_month = today.replace(year=today.year + 1, month=1, day=1)
        # else:
        #     next_month = today.replace(month=today.month + 1, day=1)
        # next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        ninety_days_ago = today - timedelta(days=90)
        year_ago = today - timedelta(days=365)

        if not self.value():
            return queryset
        if self.value() == "t":
            return queryset.filter(
                posts_last_seen__gte=str(today), posts_last_seen__lt=str(tomorrow)
            )
        elif self.value() == "lw":
            return queryset.filter(
                posts_last_seen__gte=str(seven_days_ago),
                posts_last_seen__lt=str(tomorrow),
            )
        elif self.value() == "lm":
            return queryset.filter(
                posts_last_seen__gte=str(thirty_days_ago),
                posts_last_seen__lt=str(tomorrow),
            )
        elif self.value() == "l3m":
            return queryset.filter(
                posts_last_seen__gte=str(ninety_days_ago),
                posts_last_seen__lt=str(tomorrow),
            )
        elif self.value() == "ly":
            return queryset.filter(
                posts_last_seen__gte=str(year_ago), posts_last_seen__lt=str(tomorrow)
            )


class LastSignInAccountUserFilter(SimpleListFilter):

    title = "Last Sign In"
    parameter_name = "last-sign-in"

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
        # if today.month == 12:
        #     next_month = today.replace(year=today.year + 1, month=1, day=1)
        # else:
        #     next_month = today.replace(month=today.month + 1, day=1)
        # next_year = today.replace(year=today.year + 1, month=1, day=1)

        seven_days_ago = today - timedelta(days=7)
        thirty_days_ago = today - timedelta(days=30)
        ninety_days_ago = today - timedelta(days=90)
        year_ago = today - timedelta(days=365)
        if not self.value():
            return queryset
        if self.value() == "t":
            return queryset.filter(
                account__admin__last_login__gte=str(today),
                account__admin__last_login__lt=str(tomorrow),
            )
        elif self.value() == "lw":
            return queryset.filter(
                account__admin__last_login__gte=str(seven_days_ago),
                account__admin__last_login__lt=str(tomorrow),
            )
        elif self.value() == "lm":
            return queryset.filter(
                account__admin__last_login__gte=str(thirty_days_ago),
                account__admin__last_login__lt=str(tomorrow),
            )
        elif self.value() == "l3m":
            return queryset.filter(
                account__admin__last_login__gte=str(ninety_days_ago),
                account__admin__last_login__lt=str(tomorrow),
            )
        elif self.value() == "ly":
            return queryset.filter(
                account__admin__last_login__gte=str(year_ago),
                account__admin__last_login__lt=str(tomorrow),
            )


class PayTypeAccountUserFilter(SimpleListFilter):
    title = "Pay Type"
    parameter_name = "pay_type"

    def lookups(self, request, model_admin):
        lst = [("0", "Paid"), ("1", "Aggregate"), ("2", "Group")]

        return lst

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        if self.value() == "0":
            return queryset.filter(account__aggregate=False)
        if self.value() == "1":
            return queryset.filter(account__aggregate=True)
        if self.value() == "2":
            return queryset.filter(account__admin__circle_admin__isnull=False)


class CountryFilter(SimpleListFilter):
    title = "Country"
    parameter_name = "country"

    def lookups(self, request, model_admin):
        return [
            (str(country.uid), country.name)
            for country in Country.objects.filter(
                networks_country__isnull=False
            ).distinct()
        ]

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        else:
            return queryset.filter(country_id=self.value())


from django.contrib.admin import SimpleListFilter
from datetime import datetime, timedelta, date


class Created(SimpleListFilter):
    title = "Created"
    parameter_name = "created"

    def lookups(self, request, model_admin):
        lst = [
            ("0", "Today"),
            ("1", "Past 7 days"),
            ("2", "Last 1 Month"),
            ("3", "This Year"),
        ]
        return lst

    def queryset(self, request, queryset):
        now = datetime.utcnow()

        if not self.value():
            return queryset

        if self.value() == "0":
            return queryset.filter(created__gte=now.date())

        if self.value() == "1":
            return queryset.filter(created__range=[now - timedelta(days=7), now])

        if self.value() == "2":
            return queryset.filter(created__gte=now - timedelta(days=30))

        if self.value() == "3":
            return queryset.filter(
                created__gte=date(date.today().year, 1, 1),
                created__lt=date((date.today().year) + 1, 1, 1),
            )


class Modified(SimpleListFilter):
    title = "Modified"
    parameter_name = "modified"

    def lookups(self, request, model_admin):
        lst = [
            ("0", "Today"),
            ("1", "Past 7 days"),
            ("2", "Last 1 Month"),
            ("3", "This Year"),
        ]
        return lst

    def queryset(self, request, queryset):
        now = datetime.utcnow()

        if not self.value():
            return queryset

        if self.value() == "0":
            return queryset.filter(modified__gte=now.date())

        if self.value() == "1":
            return queryset.filter(modified__range=[now - timedelta(days=7), now])

        if self.value() == "2":
            return queryset.filter(modified__gte=now - timedelta(days=30))

        if self.value() == "3":
            return queryset.filter(
                modified__gte=date(date.today().year, 1, 1),
                modified__lt=date((date.today().year) + 1, 1, 1),
            )
