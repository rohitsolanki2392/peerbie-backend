from django.urls import path
from manageable_apps.views.managements import ManagementListView, ManagementDetailView
from manageable_apps.views.apps import AppsListView, AppDetailView, AppTemplateView, AppStatusView, \
    AppStatesView, AppActionsView
from manageable_apps.views.tableitems import TableItemsListView, TableItemDetailView, TableItemNextActionView
from generic.views.comments import CommentForTableItemListView

urlpatterns = [
    # path("", ManagementListView.as_view(), name="managements-root"),
    # path(
    #     "<uuid:management_uid>/",
    #     ManagementDetailView.as_view(),
    #     name="management-detail",
    # ),
    path("", AppsListView.as_view(), name="apps-list"),
    path("<uuid:app_uid>/", AppDetailView.as_view(), name="networks-app-details"),
    path("<uuid:app_uid>/create_template/", AppTemplateView.as_view(), name="app-template-list"),
    path("<uuid:app_uid>/items/", TableItemsListView.as_view(), name="networks-app-details"),
    path("<uuid:app_uid>/change_state/", AppStatusView.as_view(), name="networks-app-status"),
    path("<uuid:app_uid>/states/", AppStatesView.as_view(), name="networks-app-states"),
    path("<uuid:app_uid>/actions/", AppActionsView.as_view(), name="networks-app-actions"),
    path("items/<uuid:item_uid>/", TableItemDetailView.as_view(), name="networks-app-item-details"),
    path("items/<uuid:item_uid>/get-next-action/", TableItemNextActionView.as_view(), name="next-action"),
    path('items/<uuid:content_pk>/comments/', CommentForTableItemListView.as_view(), name='item-comments'),
]