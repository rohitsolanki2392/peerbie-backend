from django.contrib import admin

# Register your models here.
from geo.models import Country


class CountryAdmin(admin.ModelAdmin):
    search_fields = ["name", "code"]


admin.site.register(Country, CountryAdmin)
