from django.urls import path
from manageable_apps.views.reports import CFCustomReportDetailView, CFCustomReportListCreateView, CFCustomReportView
from manageable_apps.views.apps import (
    AppsListView,
    AppDetailView,
    AppStatusView,
    AppStatesView,
    AppActionsView,
    PinAppView,
    AiSourceView,
)
from manageable_apps.views.tableitems import (
    TableItemsAssigneeListView,
    TableItemsFilterListView,
    TableItemsListView,
    TableItemDetailView,
    TableItemNextActionView,
    TableItemsAssigneeReportView,
)
from generic.views.comments import CommentForTableItemListView
from manageable_apps.views.templates import CustomFlowTemplateCreateView

urlpatterns = [
    # path("", ManagementListView.as_view(), name="managements-root"),
    # path(
    #     "<uuid:management_uid>/",
    #     ManagementDetailView.as_view(),
    #     name="management-detail",
    # ),
    path("", AppsListView.as_view(), name="apps-list"),
    path("<uuid:app_uid>/", AppDetailView.as_view(), name="networks-app-details"),
    path(
        "<uuid:app_uid>/create-template/",
        CustomFlowTemplateCreateView.as_view(),
        name="app-template-create",
    ),
    path("<uuid:app_uid>/items/", TableItemsListView.as_view(), name="networks-app-items"),
    path(
        "<uuid:app_uid>/items/assignees/",
        TableItemsAssigneeListView.as_view(),
        name="networks-app-items-assignees",
    ),
    path(
        "<uuid:app_uid>/items/filters/",
        TableItemsFilterListView.as_view(),
        name="networks-app-items-filters",
    ),
    path(
        "<uuid:app_uid>/change_state/",
        AppStatusView.as_view(),
        name="networks-app-status",
    ),
    path("<uuid:app_uid>/states/", AppStatesView.as_view(), name="networks-app-states"),
    path("<uuid:app_uid>/actions/", AppActionsView.as_view(), name="networks-app-actions"),
    path(
        "<uuid:app_uid>/items/<uuid:item_uid>/",
        TableItemDetailView.as_view(),
        name="networks-app-item-details",
    ),
    path(
        "<uuid:app_uid>/items/<uuid:item_uid>/get-next-action/",
        TableItemNextActionView.as_view(),
        name="next-action",
    ),
    path(
        "items/<uuid:content_pk>/comments/",
        CommentForTableItemListView.as_view(),
        name="item-comments",
    ),
    path(
        "<uuid:app_uid>/items/assignee-report/",
        TableItemsAssigneeReportView.as_view(),
        name="networks-app-items-assignee-report",
    ),
    path(
        "<uuid:app_uid>/reports/",
        CFCustomReportListCreateView.as_view(),
        name="networks-app-custom-reports",
    ),
    path(
        "<uuid:app_uid>/reports/<uuid:report_uid>/",
        CFCustomReportDetailView.as_view(),
        name="networks-app-custom-report-detail",
    ),
    path(
        "<uuid:app_uid>/reports/<uuid:report_uid>/data/",
        CFCustomReportView.as_view(),
        name="networks-app-custom-report-data",
    ),
    path(
        "<uuid:app_uid>/reports/preview/",
        CFCustomReportView.as_view(),
        name="networks-app-custom-report-data",
    ),
    path("<uuid:app_uid>/pin/", PinAppView.as_view(), name="pin-app"),
    path("<uuid:app_uid>/<uuid:state_uid>/ai-sources/", AiSourceView.as_view(), name="ai-sources"),
]
