from django.contrib.admin import SimpleListFilter

# from contributors.models import Account


# class UserTypeFilter(SimpleListFilter):

#     title = 'User Type'
#     parameter_name = 'user-type'

#     def lookups(self, request, model_admin):
#         lst = [('merchant', 'merchant'), ('user', 'user')]

#         return lst

#     def queryset(self, request, queryset):
#         if not self.value():
#             return queryset
#         if self.value() == 'merchant':
#             account_users = Account.objects.values_list('admin__id', flat=True)
#             return queryset.filter(user__id__in=account_users)
#         if self.value() == 'user':
#             account_users = Account.objects.values_list('admin__id', flat=True)
#             return queryset.exclude(user__id__in=account_users)


class EmailFilter(SimpleListFilter):

    title = "Email"
    parameter_name = "email"

    def lookups(self, request, model_admin):
        lst = [("yes", "YES"), ("no", "NO")]

        return lst

    def queryset(self, request, queryset):

        if not self.value():
            return queryset

        if self.value() == "yes":
            return queryset.filter(email__isnull=False).exclude(email="")
        if self.value() == "no":
            return queryset.filter(email="")


class LocationFilter(SimpleListFilter):

    title = "Location"
    parameter_name = "location"

    def lookups(self, request, model_admin):
        lst = [("ex", "Exists"), ("m", "Missing")]

        return lst

    def queryset(self, request, queryset):

        if not self.value():
            return queryset

        if self.value() == "ex":
            return queryset.filter(city__isnull=False)
        if self.value() == "m":
            return queryset.filter(city__isnull=True)
