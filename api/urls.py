"""Defines all the api urls."""

from django.contrib.auth import views as auth_views
from django.urls import include, path

from django_ratelimit.decorators import ratelimit

# from rest_framework_simplejwt.views import TokenRefreshView,

# from notifications.views.notifications import InAppNotificationsAllUsersListView

from generic.views.likes import LikeForCommentListView
from generic.views.invites import InviteDetailView
from utils.views.webhooks import AppRedirectView, GoogleDirectoryEventView
from networks.views.roles import RoleDetailView
from networks.views.members import (
    MembershipVerification,
    MembershipReVerification,
    MembershipDetailView,
)
from generic.views.welcomes import WelcomeForMemberListView

from generic.views.sections import (
    SectionsListView,
    SectionDetailView,
    SectionContentDetailView,
    SectionsOrderView,
    SectionAttachmentsReorderView,
)
from generic.views.comments import ViewForCommentListView, CommentChildrenListView

# from users.views.contacts import ContactsDetailView
from utils.views.zoom_helper import ZoomOauthView, ZoomTokenRefreshView, ZoomEventView
from folders.views.todolists import (
    ToDoListDetailView,
    SectionToDoListView,
    ToDoListMembersListView,
    ToDoListMembersTasksView,
)
from issues.views.todos import ToDoListView, SectionToDosListView
from users.views.users import (
    AuthTokenObtainPairView,
    AuthTokenRefreshView,
    PeerPasswordResetView,
    set_password_custom,
    PeerBiePasswordResetConfirmView,
    PeerBieEmailConfirmView,
)
from users.views.sso import SPoAuthView, GetSSOUrlView
from users.views.registrations import (
    PreSignUpView,
    RegistrationView,
    CheckUserView,
    PatnerStackSignUpView,
    EmailVerification,
)
from issues.views.projects import SectionProjectListView
from issues.views.todos import ToDoCountForDatesView, ToDoForTeamsListView
from users.views.zapier import (
    ZapierSubscriptionCreateView,
    ZapierSubscriptionDetailView,
)
from manageable_apps.views.templates import (
    CustomFlowTemplateDetialView,
    CustomFlowTemplateListView,
    CustomFlowTemplateGetDepartmentListView,
    CustomFlowTemplateGetIndustryListView,
)

from rest_framework_swagger.views import get_swagger_view
from manageable_apps.views.tableitems import TableItemsCreateView
from manageable_apps.views.apps import AppDetailViewForSharedForm, GetUploadTokenView


urlpatterns = [
    path("token/refresh/", AuthTokenRefreshView.as_view(), name="token_refresh"),
    path("token/", AuthTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("users/", include("users.urls")),
    # path('contributors/', include('contributors.urls.accounts')),
    path("uploads/", include("uploads.urls.uploads")),
    path("issues/", include("issues.urls.issues")),
    path("todos/", include("issues.urls.todos")),
    path("products/", include("issues.urls.products")),
    path("projects/", include("issues.urls.projects")),
    path("customers/", include("issues.urls.customers")),
    path("geo/", include("geo.urls")),
    path("_support/", include("utils.urls")),
    path("devices/", include("devices.urls")),
    path("networks/", include("networks.urls.networks")),
    # path('members/', include('networks.urls.members')),
    path("channels/", include("networks.urls.channels")),
    path("locations/", include("networks.urls.locations")),
    path("posts/", include("posts.urls")),
    path("folders/", include("folders.urls")),
    path("hashtags/", include("hashtags.urls")),
    path("invites/<uuid:invite_uid>/", InviteDetailView.as_view(), name="invites-detail"),
    path(
        "comments/<uuid:content_pk>/likes/",
        LikeForCommentListView.as_view(),
        name="comment-like-root",
    ),
    # path('messages/', InAppNotificationsAllUsersListView.as_view(), name='all-users-messages'),
    path("redirect/", AppRedirectView.as_view(), name="redirect-to-app"),
    path("roles/<str:slug>/", RoleDetailView.as_view(), name="role-details"),
    path(
        "membership_verification/",
        MembershipVerification.as_view(),
        name="membership-verification",
    ),
    path(
        "memberships/<uuid:membership_uid>/",
        MembershipReVerification.as_view(),
        name="membership-re-verification",
    ),
    path("email_verify/", EmailVerification.as_view(), name="email-verification"),
    # path('contacts/<uuid:contact_uid>/', ContactsDetailView.as_view(), name='contact-detail'),
    # Move to members urls
    path(
        "members/<uuid:member_uid>/",
        MembershipDetailView.as_view(),
        name="members-detail",
    ),
    path(
        "members/<uuid:content_pk>/welcome/",
        WelcomeForMemberListView.as_view(),
        name="member-welcome-root",
    ),
    path(
        "todolists/<uuid:todolist_uid>/",
        ToDoListDetailView.as_view(),
        name="todolist-detail",
    ),
    path(
        "todolists/<uuid:todolist_uid>/members/",
        ToDoListMembersListView.as_view(),
        name="todolist-member-list",
    ),
    path(
        "todolists/<uuid:todolist_uid>/member_activities/",
        ToDoListMembersTasksView.as_view(),
        name="todolist-member-activities",
    ),
    path(
        "todolists/<uuid:todolist_uid>/todos/",
        ToDoListView.as_view(),
        name="todolist-todos",
    ),
    path(
        "todolists/<uuid:todolist_uid>/todo_count_dates/",
        ToDoCountForDatesView.as_view(),
        name="network-todo-count",
    ),
    path("zoom-auth/", ZoomOauthView.as_view(), name="zoom_auth"),
    path("zoom-refresh/", ZoomTokenRefreshView.as_view(), name="zoom_refresh"),
    path("zoom-event/", ZoomEventView.as_view(), name="zoom_event"),
    path("zoom-event", ZoomEventView.as_view(), name="zoom_event"),
    path("gd-notifications/", GoogleDirectoryEventView.as_view(), name="gd_event"),
    # Registration
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="auth_logout"),
    path("accounts/login/", auth_views.LoginView.as_view(), name="auth_login"),
    path(
        "accounts/password/reset/",
        PeerPasswordResetView.as_view(),
        name="auth_password_reset",
    ),
    path(
        "accounts/password_reset/<uuid:token>",
        set_password_custom,
        name="custom_password_reset",
    ),
    path(
        "accounts/password_reset/<uuid:token>/",
        set_password_custom,
        name="custom_password_reset_with_slash",
    ),
    path(
        "accounts/password/change/",
        auth_views.PasswordChangeView.as_view(),
        name="auth_password_change",
    ),
    path(
        "accounts/password/change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="auth_password_change_done",
    ),
    path(
        "accounts/password/reset/confirm/<uidb64>/<token>/",
        PeerBiePasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "accounts/password/reset/complete/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),
    path(
        "accounts/password/reset/done/",
        auth_views.PasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),
    path(
        "accounts/email/confirm/<uidb64>/<token>/",
        PeerBieEmailConfirmView.as_view(),
        name="email_reverify",
    ),
    path(
        "accounts/presignup/",
        ratelimit(key="ip", rate="1/m")(PreSignUpView.as_view()),
        name="pre-sign-up",
    ),
    path("accounts/check_user/", CheckUserView.as_view(), name="check-user-exists"),
    path(
        "accounts/signup/",
        ratelimit(key="ip", rate="1/m")(RegistrationView.as_view()),
        name="registration-signup",
    ),
    path(
        "accounts/partnerstack/",
        PatnerStackSignUpView.as_view(),
        name="partnerstack-sign-up",
    ),
    path("payments/", include("payments.urls", namespace="payments")),  # payments url
    path("sections/", SectionsListView.as_view(), name="section-list"),
    path("sections/order/", SectionsOrderView.as_view(), name="section-order"),
    path(
        "sections/<uuid:section_uid>/",
        SectionDetailView.as_view(),
        name="section-detail",
    ),
    path(
        "sections/<uuid:section_uid>/projects/",
        SectionProjectListView.as_view(),
        name="section-project",
    ),
    path(
        "sections/<uuid:section_uid>/todos/",
        SectionToDosListView.as_view(),
        name="section-todos",
    ),
    path(
        "sections/<uuid:section_uid>/todolists/",
        SectionToDoListView.as_view(),
        name="section-todolists",
    ),
    path(
        "sections/<uuid:section_uid>/<str:content_type>/<uuid:content_uid>/",
        SectionContentDetailView.as_view(),
        name="section-content-detail",
    ),
    path(
        "sections/<uuid:section_uid>/reorder/",
        SectionAttachmentsReorderView.as_view(),
        name="section-reorder",
    ),
    path(
        "comments/<uuid:comment_uid>/views/",
        ViewForCommentListView.as_view(),
        name="comment-views",
    ),
    path(
        "comments/<uuid:comment_uid>/children/",
        CommentChildrenListView.as_view(),
        name="comment-child-view",
    ),
    path(
        "managers/<uuid:manager_uid>/team_todos/",
        ToDoForTeamsListView.as_view(),
        name="team-todos",
    ),
    # sso oauth
    path("oauth/", SPoAuthView.as_view(), name="user-oauth"),
    path("sso/network/", GetSSOUrlView.as_view(), name="get-sso-network"),
    # SCIM endpoints for user provisioning
    path("scim/v2/", include("scim.urls")),
    # Zap endpoints
    path(
        "create_zap_subscriptions/",
        ZapierSubscriptionCreateView.as_view(),
        name="zap-creation",
    ),
    path(
        "update_zap_subscriptions/<uuid:zap_subscription_uid>/",
        ZapierSubscriptionDetailView.as_view(),
        name="zap-update",
    ),
    path("v1/docs/", get_swagger_view(title="Peerbie API")),
    # Custom flows
    path(
        "shared-forms/<uuid:app_uid>/create/",
        TableItemsCreateView.as_view(),
        name="shared-form-table-item-create",
    ),
    path(
        "shared-forms/<uuid:app_uid>/",
        AppDetailViewForSharedForm.as_view(),
        name="shared-form-get-app",
    ),
    path(
        "shared-forms/<uuid:app_uid>/get-upload-token/",
        GetUploadTokenView.as_view(),
        name="shared-form-get-upload-token",
    ),
    path("templates/", CustomFlowTemplateListView.as_view(), name="custom-template-list"),
    path(
        "templates/<uuid:template_uid>/",
        CustomFlowTemplateDetialView.as_view(),
        name="custom-template-details",
    ),
    path(
        "templates/departments/",
        CustomFlowTemplateGetDepartmentListView.as_view(),
        name="custom-template-department-list",
    ),
    path(
        "templates/industries/",
        CustomFlowTemplateGetIndustryListView.as_view(),
        name="custom-template-industry-list",
    ),
    path("ai/", include("personal_ai.urls")),
    path("mcp/", include("mcp_api.urls")),
]
