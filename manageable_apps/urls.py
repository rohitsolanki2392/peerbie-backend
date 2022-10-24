from django.urls import path
from manageable_apps.views.managements import ManagementListView, ManagementDetailView
from manageable_apps.views.apps import AppsListView, AppDetailView
from manageable_apps.views.tableitems import TableItemsListView, TableItemDetailView

urlpatterns = [
    path("", ManagementListView.as_view(), name="managements-root"),
    path(
        "<uuid:management_uid>/",
        ManagementDetailView.as_view(),
        name="management-detail",
    ),
    path("<uuid:management_uid>/apps/", AppsListView.as_view(), name="apps-list"),
    path("apps/<uuid:app_uid>/", AppDetailView.as_view(), name="networks-app-details"),
    path(
        "apps/<uuid:app_uid>/items/",
        TableItemsListView.as_view(),
        name="networks-app-details",
    ),
    path(
        "items/<uuid:item_uid>/",
        TableItemDetailView.as_view(),
        name="networks-app-details",
    ),
]
