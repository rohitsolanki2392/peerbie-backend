from django.urls import path

from users.views.images import ProfileImagesListView, ProfileImagesDetailView
from users.views.users import (
    UserDetailView,
    UserMuteView,
    UserVisibilityView,
    ChangePasswordView,
    UserContentMuteView,
    UserContentMuteDetailView,
    UserMuteDetailView,
    UnsubscribeView,
    AIAgentsListView
)
from generic.views.shares import ShareForUserListView, ShareDetailView

from notifications.views.notifications import InAppNotificationsListView

# from views.images import ProfileImagesListView, ProfileImagesDetailView,\
#     UserUploadsListView

from generic.views.comments import (
    CommentForUserListView,
    CommentDetailView,
    GenericForUserMultipleListView,
)
from generic.views.flags import FlagForUserListView, FlagDetailView
from generic.views.likes import LikeForUserListView, LikeDetailView
from generic.views.rsvps import RSVPForUserListView, RSVPDetailView
from generic.views.reminders import ReminderForUserListView, ReminderDetailView
from generic.views.welcomes import WelcomeForContactListView
from generic.views.invites import InvitesListView
from users.views.chats import SendMessageNotification

from networks.views.members import (
    UserMembershipListView,
    UserMembershipDetailView,
    UserMembershipsView,
)

# from questions.views.questions import QuestionForUserListView
from posts.views.posts import PostForUserListView
from users.views.users import (
    ContactsListView,
    CurrentUserView,
    UserSampleResponseView,
    SocialAppSignupView,
)
from users.views.tags import TagsListView, TagDetailView
from relationships.views.relationships import (
    RelationShipListView,
    RelationshipUpdateView,
)
from networks.views.channels import ChannelMemberUserListView, ChannelsListCountView
from networks.views.locations import (
    UserCheckinsView,
    SavedLocationDetailView,
    SavedLocationForUserListView,
)
from folders.views.folders import FolderForUserListView
from folders.views.todolists import (
    ToDoListForUserListView,
    ToDoListCountsForUserListView,
)
from issues.views.todos import ToDoForUserListView
from issues.views.issues import IssueForUserListView


urlpatterns = [
    # path('', UserListView.as_view(), name='users-root'),
    path("unsubscribe/", UnsubscribeView.as_view(), name="unsubscribe-emails"),
    path("current-user/", CurrentUserView.as_view(), name="current-user-detail"),
    path(
        "user-memberships/",
        UserMembershipsView.as_view(),
        name="current-user-memberships",
    ),
    path("<uuid:username>/", UserDetailView.as_view(), name="users-detail"),
    path("<uuid:username>/mute/", UserMuteView.as_view(), name="users-mute"),
    path(
        "<uuid:username>/visibility/",
        UserVisibilityView.as_view(),
        name="user-visibility",
    ),
    path(
        "<uuid:username>/shares/",
        ShareForUserListView.as_view(),
        name="user-shares-root",
    ),
    path(
        "<uuid:username>/shares/<uuid:pk>/",
        ShareDetailView.as_view(),
        name="user-shares-detail",
    ),
    path(
        "<uuid:username>/comments/",
        CommentForUserListView.as_view(),
        name="user-comments",
    ),
    path(
        "<uuid:username>/comments/<uuid:pk>/",
        CommentDetailView.as_view(),
        name="user-comments-detail",
    ),
    path("<uuid:username>/flags/", FlagForUserListView.as_view(), name="user-flags"),
    path(
        "<uuid:username>/flags/<uuid:pk>/",
        FlagDetailView.as_view(),
        name="user-flags-detail",
    ),
    path(
        "<uuid:username>/likes/", LikeForUserListView.as_view(), name="user-likes-root"
    ),
    path(
        "<uuid:username>/likes/<uuid:pk>/",
        LikeDetailView.as_view(),
        name="user-likes-detail",
    ),
    path(
        "<uuid:content_key>/images/",
        ProfileImagesListView.as_view(),
        name="user-images-root",
    ),
    path(
        "<uuid:content_key>/images/<int:pk>/",
        ProfileImagesDetailView.as_view(),
        name="user-images-detail",
    ),
    path(
        "<uuid:username>/rsvps/", RSVPForUserListView.as_view(), name="user-rsvps-root"
    ),
    path(
        "<uuid:username>/rsvps/<uuid:pk>/",
        RSVPDetailView.as_view(),
        name="user-rsvps-detail",
    ),
    # path('<str:username>/gallery/', UserUploadsListView.as_view(), name='user-uploads'),
    path(
        "<uuid:username>/messages/",
        InAppNotificationsListView.as_view(),
        name="user-messages-root",
    ),
    # path('<str:username>/messages/<uuid:pk>/', InAppNotificationsDetailView.as_view(), name='user-messages-detail'),
    path(
        "<uuid:username>/memberships/",
        UserMembershipListView.as_view(),
        name="user-networks-root",
    ),
    path(
        "<uuid:username>/memberships/<uuid:member_uid>/",
        UserMembershipDetailView.as_view(),
        name="user-membership-details",
    ),
    path("<uuid:username>/posts/", PostForUserListView.as_view(), name="user-posts"),
    path(
        "<uuid:username>/layernotification/",
        SendMessageNotification.as_view(),
        name="user-notification",
    ),
    path(
        "<uuid:username>/memberships/<uuid:member_uid>/channels/",
        ChannelMemberUserListView.as_view(),
        name="user-channel-memberships",
    ),
    path(
        "<uuid:username>/memberships/<uuid:member_uid>/channels_count/",
        ChannelsListCountView.as_view(),
        name="user-channel-counts",
    ),
    path(
        "<uuid:username>/relationships/<uuid:relationship_id>/",
        RelationshipUpdateView.as_view(),
        name="user-relationships-detail",
    ),
    path(
        "<uuid:username>/relationships/<str:status_slug>/",
        RelationShipListView.as_view(),
        name="user-relationships",
    ),
    path(
        "<uuid:username>/contacts/",
        ContactsListView.as_view(),
        name="user-contact-import",
    ),
    path(
        "<uuid:username>/welcome/",
        WelcomeForContactListView.as_view(),
        name="user-welcome-root",
    ),
    path(
        "<uuid:username>/mutecontents/",
        UserContentMuteView.as_view(),
        name="user-muted-contents",
    ),
    path("<uuid:username>/tags/", TagsListView.as_view(), name="user-tags-list"),
    path(
        "<uuid:username>/tags/<uuid:uid>/",
        TagDetailView.as_view(),
        name="user-tags-list",
    ),
    path(
        "<uuid:username>/invitations/",
        InvitesListView.as_view(),
        name="user-invites-list",
    ),
    path(
        "<uuid:username>/checkins/",
        UserCheckinsView.as_view(),
        name="user-checkin-list",
    ),
    path(
        "<uuid:username>/password/change/",
        ChangePasswordView.as_view(),
        name="user-password-change",
    ),
    path(
        "<uuid:username>/savedlocations/",
        SavedLocationForUserListView.as_view(),
        name="user-saved-location",
    ),
    path(
        "<uuid:username>/savedlocations/<uuid:pk>/",
        SavedLocationDetailView.as_view(),
        name="user-saved-location-detail",
    ),
    path(
        "<uuid:username>/folders/", FolderForUserListView.as_view(), name="user-folders"
    ),
    path(
        "<uuid:username>/todolists/",
        ToDoListForUserListView.as_view(),
        name="user-todolist",
    ),
    path(
        "<uuid:username>/todolists_counts/",
        ToDoListCountsForUserListView.as_view(),
        name="user-todolist-counts",
    ),
    path(
        "<uuid:username>/mutecontents/<uuid:mute_uid>/",
        UserContentMuteDetailView.as_view(),
        name="user-content-mute-detail",
    ),
    path(
        "<uuid:username>/mute/<uuid:mute_uid>/",
        UserMuteDetailView.as_view(),
        name="user-mute-detail",
    ),
    path(
        "<uuid:username>/reminders/",
        ReminderForUserListView.as_view(),
        name="user-bookmarks-root",
    ),
    path(
        "<uuid:username>/reminders/<uuid:pk>/",
        ReminderDetailView.as_view(),
        name="user-bookmarks-detail",
    ),
    path("<uuid:username>/todos/", ToDoForUserListView.as_view(), name="user-todos"),
    path("<int:username>/todos/", ToDoForUserListView.as_view(), name="user-todos-1"),
    path(
        "<uuid:username>/multiple_comments/",
        GenericForUserMultipleListView.as_view(),
        name="user-multiple-comments",
    ),
    path("<uuid:username>/issues/", IssueForUserListView.as_view(), name="user-issues"),
    path(
        "<uuid:username>/<uuid:network_uid>/<slug:slug>/",
        UserSampleResponseView.as_view(),
        name="user-tags-list",
    ),
    path(
        "register-by-token/<str:backend>/",
        SocialAppSignupView.as_view(),
        name="register-by-token",
    ),
    path("get-agents/", AIAgentsListView.as_view(), name="get-agents"),
]
