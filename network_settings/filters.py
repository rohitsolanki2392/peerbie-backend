from django.contrib.admin import SimpleListFilter


class CustomTypeFilter(SimpleListFilter):

    title = 'Network Type'
    parameter_name = 'network_type'

    def lookups(self, request, model_admin):
        """
        Returns a list of tuples. The first element in each
        tuple is the coded value for the option that will
        appear in the URL query. The second element is the
        human-readable name for the option that will appear
        in the right sidebar.
        """
        lst = [('university', 'University'),
               ('COMMUNITY', '--Community'),
               ('ONLINE', '--Online'),
               ('COLLEGE', '--College'),
               ('enterprise', 'Enterprise'),
               ('CORPORATE', '--Corporate'),
               ('GOVERNMENT', '--Government'),
               ('NON_PROFIT', '--Non Profit'),
               ('EDUCATION', '--Education'),
               ('SMALL_BUSINESS', '--Small Business'),
               ('ALUMNI', '--Alumni'),
               ('CUSTOMER_GROUP', '--Customer Group'),
               ('MUNCIPALITY', '--Muncipality'),
               ('RETAIL', '--Retail'),
               ('public', 'Public'),
               ('neighborhood', 'Neighborhood'),
               ('clubs', '--Clubs'),
               ('WAREHOUSE', '--Warehouse'),
               ('HEALTH', '--Health'),
               ('DEVELOPMENT', '--Development'),
               ('SPORT_MEMBERSHIP', '--Sport Membership'),
               ('school', 'School'),
               ('HIGH_SCHOOL', '--High School'),
               ('MIDDLE_SCHOOL', '--Middle School'),
               ('ELEMENTARY_SCHOOL', '--Elementary School'),
               ('PRE_SCHOOL', '--Pre School'),
               ('DAY_CARE', '--Day Care'),
               ('community', 'community'),
               ('EXPATS', '--Expats'),
               ('IMMIGRANTS', '--Immigrants'),
               ('FAN_CLUBS', '--Fan Clubs'),
               ('friends_family', 'Friends and Family'),
               ('elections', 'Elections')]

        return lst

    def queryset(self, request, queryset):
        """
        Returns the filtered queryset based on the value
        provided in the query string and retrievable via
        `self.value()`.
        """

        if not self.value():
            return queryset
        if self.value():
            return queryset.filter(network_type__icontains=self.value())
