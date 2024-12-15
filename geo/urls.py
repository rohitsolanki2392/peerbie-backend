from django.urls import path

from geo.views import (
    CityListView,
    CityDetailView,
    CountryListView,
    CountryDetailView,
    CountrySupportedLangaugesView,
    CountryNeighbourhood,
    StateNeighbourhood,
    CityNeighbourhood,
    CityCreateView,
    remove_neighbourhood,
    add_neighbourhood,
    NeighbourhoodListView,
    fetch_cities_openstreet,
    TimezoneListView,
    LanguageListView
)

urlpatterns = [
    path("cities/", CityListView.as_view(), name="geo-cities-root"),
    path("cities/<uuid:city_uid>/", CityDetailView.as_view(), name="geo-cities-detail"),
    path(
        "cities/<uuid:city_uid>/neighbourhoods/",
        NeighbourhoodListView.as_view(),
        name="geo-cities-neighbourhood",
    ),
    path("countries/", CountryListView.as_view(), name="geo-countries-root"),
    path(
        "countries/<str:code>/",
        CountryDetailView.as_view(),
        name="geo-countries-detail",
    ),
    path(
        "countries/<str:code>/supported_languages/",
        CountrySupportedLangaugesView.as_view(),
        name="geo-countries-locale",
    ),
    path("neighbourhood/remove/", remove_neighbourhood, name="neighbourhood-remove"),
    path("neighbourhood/add/", add_neighbourhood, name="neighbourhood-add"),
    path(
        "neighbourhood/fetch_cities/",
        fetch_cities_openstreet,
        name="fetch_cities_openstreet",
    ),
    path(
        "neighbourhood/countries/<uuid:country_uid>/",
        CountryNeighbourhood.as_view(),
        name="country-neighbourhood",
    ),
    path(
        "neighbourhood/countries/<uuid:country_uid>/states/<uuid:state_uid>/",
        StateNeighbourhood.as_view(),
        name="state-neighbourhood",
    ),
    path(
        "neighbourhood/countries/<uuid:country_uid>/states/<uuid:state_uid>/cities/add/",
        CityCreateView.as_view(),
        name="add-city",
    ),
    path(
        "neighbourhood/countries/<uuid:country_uid>/states/<uuid:state_uid>/cities/<uuid:city_uid>/neighbourhoods/",
        CityNeighbourhood.as_view(),
        name="city-neighbourhood",
    ),
    path(
        "neighbourhood/countries/<uuid:country_uid>/states/<uuid:state_uid>/cities/<uuid:city_uid>/neighbourhoods/add/",
        CityCreateView.as_view(),
        name="add-city-neighbourhood",
    ),
    path("timezones/", TimezoneListView.as_view(), name="geo-timezones"),
    path("languages/", LanguageListView.as_view(), name="language-list"),
]
