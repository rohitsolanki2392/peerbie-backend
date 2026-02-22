from django.urls import path, include
from ..views.networks import (
    AssignDigitalTwin,
    NetworkListView,
    NetworkDetailView,
    GalleryForNetworkListView,
    PostCategoryListViewBase,
    NetworksSearchListView,
    NetworksReportView,
    UnAssignDigitalTwin,
    get_network_report,
    get_user_network_engagement_report,
    NetworkReferalReports,
    NetworkEngagementsReports,
    UserReports,
    get_networks_for_type,
    get_network_referrals,
    get_engagements_for_network,
    get_user_details,
    get_user_membership_engagement_details,
    SubscriptionTemplateListViewBase,
    NetworkMutesView,
    NetworkMuteDetailView,
    UsersForNetworkView,
    ActiveMembersListView,
    MemberRewardsView,
    UserStartDayTasks,
    UserItemsCountForDatesListView,
    TeamMemberListView,
    UserCalenderCountsListView,
    AwardRewardToTeamMemberView,
    NetworkPointsTableView,
    NetworkCategoryDetailView,
    UserDailyMessageListView,
    NetworkInvite,
    NetworkConnectionsView,
    AssignLucy,
    UnAssignLucy,
)
from ..views.members import (
    MembershipListView,
    MembershipDetailView,
    MembershipPrivacyListView,
    ActivityLogListView,
    MemberPointListView,
    ZapMembersListView,
    AddAgentMemberView,
    AIAgentsMemberListView,
    NetworkMemberSummaryView,
)

# from offers.views.offers import OfferForNetworkListView
from notifications.views.notifications import InAppNotificationsForNetworkListView

# from events.views.events import EventsForNetworkListView

# from questions.views.questions import QuestionForNetworkListView
from posts.views.posts import (
    PostForNetworkView,
    UserPostCalenderView,
    ZapPostListView,
    ZapEventsListView,
)
from generic.views.flags import FlagForNetworkListView
from generic.views.welcomes import WelcomeForNetworkListView
from ..views.channels import ChannelListView, BaseChannelListView
from ..views.locations import LocationForNetworkView, LocationCategoryForNetworkView

from folders.views.folders import (
    IssueCollectionsListView,
    IssueCollectionsContentsView,
    FoldersListCountView,
)
from issues.views.products import (
    ProductsListView,
    ProductDetailView,
    ProductListCountView,
    ProductsBaseListView,
)
from issues.views.projects import (
    ProjectDetailView,
    ProjectsListView,
    ProjectsListCountView,
    ProjectsBaseListView,
    ZapProjectListView
)
from folders.views.todolists import (
    ToDoListListView,
    ToDoListForUserListCountView,
    ToDoListBaseListView,
)
from reports.views.todoreports import (
    ToDoReportView,
    TimeSheetReportView,
    IssueReportView,
)
from reports.views.point_reports import PointLadderReportView
from issues.views.customers import (
    CustomerListView,
    CustomerStautsListView,
    CustomersGroupedByStatusListView,
    ZapCustomersListView,
)
from payments.views.rewards import RewardTriggerDetailView, RewardTriggerListViewBase
from users.views.sso import ImportUserView
from issues.views.todos import ToDoCountsForStartDay, ZapToDosListView, ToDosDateFilterView
from issues.views.issues import ZapIssuesListView

from ..views.sso import (
    DomainViewSet,
    NetworkSSOConfigViewSet,
    NetworkIdentityProviderViewSet,
    SCIMTokenView,
    SCIMTokenRefreshView,
    SCIMInviteSettingView,
)
from rest_framework.routers import DefaultRouter
from network_settings.views import (
    DepartmentListView,
    NetworkServiceView,
    NetworkRoleView,
    NetworkDepartmentDetailView,
    NetworkServiceListView,
)

from utils.views.albato import GetAlbatoTokenView  # AddAlbatoUserView, RefreshAlbatoUserTokenView


app_name = "networks"

router = DefaultRouter()
router.register("domains", DomainViewSet, basename="network-domain")
router.register("sso-configs", NetworkSSOConfigViewSet, basename="network-sso-config")
router.register(
    r"identity-provider",
    NetworkIdentityProviderViewSet,
    basename="network-identity-provider",
)


urlpatterns = [
    path("", NetworkListView.as_view(), name="networks-root"),
    path("search/", NetworksSearchListView.as_view(), name="networks-search"),
    path("report/", NetworksReportView.as_view(), name="networks-report"),
    path("user-report/", UserReports.as_view(), name="user-report-view"),
    path("referals/", NetworkReferalReports.as_view(), name="networks-referals-view"),
    path(
        "engagements/",
        NetworkEngagementsReports.as_view(),
        name="networks-engagements-view",
    ),
    path("get_invites_for_network/", get_network_referrals, name="get-networks-referals"),
    path(
        "get_engagements_for_network/",
        get_engagements_for_network,
        name="get-networks-engagements",
    ),
    path(
        "get_member_engagement_details/",
        get_user_membership_engagement_details,
        name="get-member-engagements",
    ),
    path("get_user_details/", get_user_details, name="get_user_details"),
    path("filter_networks/", get_networks_for_type, name="networks-filter"),
    path("get_network_report/", get_network_report, name="get_network_report"),
    path(
        "get_user_network_engagement_report/",
        get_user_network_engagement_report,
        name="get_user_network_engagement_report",
    ),
    path("<uuid:network_uid>/", NetworkDetailView.as_view(), name="networks-detail"),
    path("<uuid:network_uid>/members/", MembershipListView.as_view(), name="list-members"),
    path(
        "<uuid:network_uid>/members/<uuid:member_uid>/",
        MembershipDetailView.as_view(),
        name="networks-members",
    ),
    # path('<uuid:network_uid>/offers/', OfferForNetworkListView.as_view(), name='offers-networks'),
    # path('<uuid:network_uid>/events/', EventsForNetworkListView.as_view(), name='events-networks'),
    path(
        "<uuid:network_uid>/channels/",
        ChannelListView.as_view(),
        name="networks-channels",
    ),
    # messages
    path(
        "<uuid:network_uid>/messages/",
        InAppNotificationsForNetworkListView.as_view(),
        name="network-messages-root",
    ),
    # questions
    # path('<uuid:network_uid>/questions/',
    #     QuestionForNetworkListView.as_view(), name='networks-question-root'),
    # Posts
    path("<uuid:network_uid>/posts/", PostForNetworkView.as_view(), name="network-posts"),
    # Locations
    path(
        "<uuid:network_uid>/locations/",
        LocationForNetworkView.as_view(),
        name="network-locations",
    ),
    path(
        "<uuid:network_uid>/locationcategories/",
        LocationCategoryForNetworkView.as_view(),
        name="network-locations",
    ),
    # flags
    path(
        "<uuid:content_pk>/flags/",
        FlagForNetworkListView.as_view(),
        name="network-flags",
    ),
    # images
    path(
        "<uuid:uid>/gallery/",
        GalleryForNetworkListView.as_view(),
        name="network-gallery-root",
    ),
    path(
        "<uuid:network_uid>/departments/",
        DepartmentListView.as_view(),
        name="networks-departments",
    ),
    path(
        "<uuid:network_uid>/departments/<uuid:department_uid>/",
        NetworkDepartmentDetailView.as_view(),
        name="networks-department-detail",
    ),
    path(
        "<uuid:network_uid>/postcategories/",
        PostCategoryListViewBase.as_view(),
        name="networks-postcategories",
    ),
    path(
        "<uuid:network_uid>/postcategories/<slug:slug>/",
        NetworkCategoryDetailView.as_view(),
        name="networks-postcategories-details",
    ),
    path(
        "<uuid:content_pk>/welcome/",
        WelcomeForNetworkListView.as_view(),
        name="network-welcome-root",
    ),
    path("<uuid:network_uid>/users/", UsersForNetworkView.as_view(), name="network-users"),
    path(
        "<uuid:network_uid>/issue_collections/",
        IssueCollectionsListView.as_view(),
        name="network-issues",
    ),
    path(
        "<uuid:network_uid>/issue_collections/<uuid:folder_uid>/",
        IssueCollectionsContentsView.as_view(),
        name="network-issue-details",
    ),
    path(
        "<uuid:network_uid>/subscriptions/",
        SubscriptionTemplateListViewBase.as_view(),
        name="networks-membership-levels",
    ),
    path("<uuid:network_uid>/mutes/", NetworkMutesView.as_view(), name="network-mute"),
    path(
        "<uuid:network_uid>/mutes/<uuid:mute_uid>/",
        NetworkMuteDetailView.as_view(),
        name="network-mute-details",
    ),
    path(
        "<uuid:network_uid>/products/",
        ProductsListView.as_view(),
        name="network-products",
    ),
    path(
        "<uuid:network_uid>/products-list/",
        ProductsBaseListView.as_view(),
        name="network-products-base",
    ),
    path(
        "<uuid:network_uid>/product_counts/",
        ProductListCountView.as_view(),
        name="network-products-count",
    ),
    # path('<uuid:network_uid>/archived_products/', ArchivedProductsListView.as_view(),
    #      name='network-archived-products'),
    path(
        "<uuid:network_uid>/products/<uuid:product_uid>/",
        ProductDetailView.as_view(),
        name="network-products-details",
    ),
    path(
        "<uuid:network_uid>/todolists/",
        ToDoListListView.as_view(),
        name="network-todolists",
    ),
    path(
        "<uuid:network_uid>/todolists-lists/",
        ToDoListBaseListView.as_view(),
        name="network-todolists",
    ),
    path(
        "<uuid:network_uid>/todolists_counts/",
        ToDoListForUserListCountView.as_view(),
        name="network-todolists-counts",
    ),
    path(
        "<uuid:network_uid>/folders_counts/",
        FoldersListCountView.as_view(),
        name="network-folders-counts",
    ),
    # path('<uuid:network_uid>/archived_folders/', ArchivedFoldersListView.as_view(),
    #      name='network-archived-folders'),
    path(
        "<uuid:network_uid>/projects/",
        ProjectsListView.as_view(),
        name="network-projects",
    ),
    path(
        "<uuid:network_uid>/projects-lists/",
        ProjectsBaseListView.as_view(),
        name="network-projects-lists",
    ),
    path(
        "<uuid:network_uid>/project_counts/",
        ProjectsListCountView.as_view(),
        name="network-projects-count",
    ),
    path(
        "<uuid:network_uid>/projects/<uuid:project_uid>/",
        ProjectDetailView.as_view(),
        name="network-projects-details",
    ),
    path(
        "<uuid:network_uid>/active_members/",
        ActiveMembersListView.as_view(),
        name="network-active-members",
    ),
    path(
        "<uuid:network_uid>/todo-reports/",
        ToDoReportView.as_view(),
        name="network-todo-reports",
    ),
    path(
        "<uuid:network_uid>/timesheet-reports/",
        TimeSheetReportView.as_view(),
        name="network-timesheet-reports",
    ),
    path(
        "<uuid:network_uid>/issue-reports/",
        IssueReportView.as_view(),
        name="network-issue-reports",
    ),
    path(
        "<uuid:network_uid>/point-reports/",
        PointLadderReportView.as_view(),
        name="network-point-reports",
    ),
    path(
        "<uuid:network_uid>/rewards/",
        MemberRewardsView.as_view(),
        name="network-rewards",
    ),
    path(
        "<uuid:network_uid>/points_table/",
        NetworkPointsTableView.as_view(),
        name="network-rewards",
    ),
    path(
        "<uuid:network_uid>/rewards/bonus/",
        AwardRewardToTeamMemberView.as_view(),
        name="network-rewards-bonus",
    ),
    path(
        "<uuid:network_uid>/customers/",
        CustomerListView.as_view(),
        name="network-customers",
    ),
    path(
        "<uuid:network_uid>/grouped_status/",
        CustomerStautsListView.as_view(),
        name="network-customer-status",
    ),
    path(
        "<uuid:network_uid>/grouped_by_filters/<str:status>/",
        CustomersGroupedByStatusListView.as_view(),
        name="network-customer-deals",
    ),
    path(
        "<uuid:network_uid>/user_start_day_tasks/",
        UserStartDayTasks.as_view(),
        name="network-start-day",
    ),
    path(
        "<uuid:network_uid>/user_items_count/",
        UserItemsCountForDatesListView.as_view(),
        name="network-item-count",
    ),
    path(
        "<uuid:network_uid>/user_events/",
        UserPostCalenderView.as_view(),
        name="network-user-events",
    ),
    path(
        "<uuid:network_uid>/reward_triggers/",
        RewardTriggerListViewBase.as_view(),
        name="network-reward-triggers",
    ),
    path(
        "<uuid:network_uid>/reward_triggers/<uuid:reward_uid>/",
        RewardTriggerDetailView.as_view(),
        name="network-reward-triggers",
    ),
    path(
        "<uuid:network_uid>/services/",
        NetworkServiceListView.as_view(),
        name="network-services-list",
    ),
    path(
        "<uuid:network_uid>/services/<slug:slug>/",
        NetworkServiceView.as_view(),
        name="network-services",
    ),
    path(
        "<uuid:network_uid>/roles/<slug:slug>/",
        NetworkRoleView.as_view(),
        name="network-roles",
    ),
    path(
        "<uuid:network_uid>/manager/team-members/",
        TeamMemberListView.as_view(),
        name="network-team-members",
    ),
    path(
        "<uuid:network_uid>/members/<slug:privacy_key>/",
        MembershipPrivacyListView.as_view(),
        name="list-privacy-members",
    ),
    path(
        "<uuid:network_uid>/<uuid:username>/items_count/",
        UserCalenderCountsListView.as_view(),
        name="network-user-calenderitem-count",
    ),
    path(
        "<uuid:network_uid>/import-users/",
        ImportUserView.as_view(),
        name="network-import-users",
    ),
    path("<uuid:network_uid>/", include((router.urls, "sso"))),
    path(
        "<uuid:network_uid>/scim/generate-token/",
        SCIMTokenView.as_view(),
        name="network-token",
    ),
    path(
        "<uuid:network_uid>/scim/refresh-token/",
        SCIMTokenRefreshView.as_view(),
        name="network-token",
    ),
    path(
        "<uuid:network_uid>/scim/update-invite/",
        SCIMInviteSettingView.as_view(),
        name="network-token",
    ),
    path(
        "<uuid:network_uid>/<uuid:username>/daily_messages/",
        UserDailyMessageListView.as_view(),
        name="network-user-daily-messages",
    ),
    path(
        "members/<uuid:member_uid>/activity_logs/",
        ActivityLogListView.as_view(),
        name="member-logs",
    ),
    path(
        "members/<uuid:member_uid>/points/",
        MemberPointListView.as_view(),
        name="member-points",
    ),
    path(
        "<uuid:network_uid>/channels-list/",
        BaseChannelListView.as_view(),
        name="networks-channels-list",
    ),
    path(
        "<uuid:network_uid>/user_todo_counts/",
        ToDoCountsForStartDay.as_view(),
        name="networks-start-day-todo-counts",
    ),
    path(
        "<uuid:network_uid>/zap-posts/",
        ZapPostListView.as_view(),
        name="networks-zap-posts",
    ),
    path(
        "<uuid:network_uid>/zap-events/",
        ZapEventsListView.as_view(),
        name="networks-zap-events",
    ),
    path(
        "<uuid:network_uid>/zap-todos/",
        ZapToDosListView.as_view(),
        name="networks-zap-todos",
    ),
    path(
        "<uuid:network_uid>/zap-customers/",
        ZapCustomersListView.as_view(),
        name="networks-zap-customers",
    ),
    path(
        "<uuid:network_uid>/zap-members/",
        ZapMembersListView.as_view(),
        name="networks-zap-members",
    ),
    path(
        "<uuid:network_uid>/zap-issues/",
        ZapIssuesListView.as_view(),
        name="networks-zap-issues",
    ),
    path(
        "<uuid:network_uid>/zap-projects/",
        ZapProjectListView.as_view(),
        name="networks-zap-projects",
    ),
    path("<uuid:network_uid>/apps/", include("manageable_apps.urls")),
    path(
        "<uuid:network_uid>/invite/",
        NetworkInvite.as_view(),
        name="network-invite-list",
    ),
    # path(
    #     "<uuid:network_uid>/add-user-to-albato/",
    #     AddAlbatoUserView.as_view(),
    #     name="add-user-to-albato",
    # ),
    path(
        "<uuid:network_uid>/todocounts/",
        ToDosDateFilterView.as_view(),
        name="todo-counts-for-date",
    ),
    path(
        "<uuid:network_uid>/get-albato-token/",
        GetAlbatoTokenView.as_view(),
        name="get-albato-token",
    ),
    path(
        "<uuid:network_uid>/members/<member_uid>/assign-twin/",
        AssignDigitalTwin.as_view(),
        name="assign-twin",
    ),
    path(
        "<uuid:network_uid>/members/<member_uid>/unassign-twin/",
        UnAssignDigitalTwin.as_view(),
        name="unassign-twin",
    ),
    path(
        "<uuid:network_uid>/add-agent/",
        AddAgentMemberView.as_view(),
        name="network-add-agent",
    ),
    path(
        "<uuid:network_uid>/ai-agents/",
        AIAgentsMemberListView.as_view(),
        name="network-ai-agents",
    ),
    path(
        "<uuid:network_uid>/connections/",
        NetworkConnectionsView.as_view(),
        name="network-connections",
    ),
    path(
        "<uuid:network_uid>/users/summary/",
        NetworkMemberSummaryView.as_view(),
        name="network-user-summary",
    ),
    path(
        "<uuid:network_uid>/members/<member_uid>/assign-lucy/",
        AssignLucy.as_view(),
        name="assign-lucy",
    ),
    path(
        "<uuid:network_uid>/members/<member_uid>/unassign-lucy/",
        UnAssignLucy.as_view(),
        name="unassign-lucy",
    ),
]