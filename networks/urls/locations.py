from django.urls import path
from ..views.locations import (
    LocationListView,
    LocationDetailView,
    ChekinForLocationView,
    SavedLocationListView,
)
from generic.views.flags import FlagForLocationListView
from generic.views.follows import FollowForLocationListView

urlpatterns = [
    path("", LocationListView.as_view(), name="locations-list"),
    path("<uuid:location_uid>/", LocationDetailView.as_view(), name="location-detail"),
    path(
        "<uuid:location_uid>/checkins/",
        ChekinForLocationView.as_view(),
        name="list-checkins",
    ),
    path(
        "<uuid:location_uid>/flags/",
        FlagForLocationListView.as_view(),
        name="location-flags",
    ),
    path(
        "<uuid:location_uid>/follows/",
        FollowForLocationListView.as_view(),
        name="location-follows",
    ),
    path(
        "<uuid:location_uid>/save/",
        SavedLocationListView.as_view(),
        name="location-save",
    ),
]
