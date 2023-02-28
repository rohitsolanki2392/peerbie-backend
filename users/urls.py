from django.urls import path

from users.views.images import ProfileImagesListView, ProfileImagesDetailView
from users.views.users import UserListView, UserDetailView, UserMuteView, \
    UserVisibilityView, ChangePasswordView, UserContentMuteView, \
    UserContentMuteDetailView, UserMuteDetailView, UnsubscribeView
from generic.views.shares import ShareForUserListView, ShareDetailView

from notifications.views.notifications import InAppNotificationsListView
# from views.images import ProfileImagesListView, ProfileImagesDetailView,\
#     UserUploadsListView

from generic.views.comments import CommentForUserListView, CommentDetailView, \
    GenericForUserMultipleListView
from generic.views.flags import FlagForUserListView, FlagDetailView
from generic.views.likes import LikeForUserListView, LikeDetailView
from generic.views.rsvps import RSVPForUserListView, RSVPDetailView
from generic.views.reminders import ReminderForUserListView, ReminderDetailView
from generic.views.welcomes import WelcomeForContactListView
from generic.views.invites import InvitesListView
from users.views.chats import SendMessageNotification

from networks.views.members import UserMembershipListView, UserMembershipDetailView, UserMembershipsView

# from questions.views.questions import QuestionForUserListView
from posts.views.posts import PostForUserListView
from users.views.users import ContactsListView, CurrentUserView, UserSampleResponseView, SocialAppSignupView
from users.views.tags import TagsListView, TagDetailView
from relationships.views.relationships import RelationShipListView, RelationshipUpdateView
from networks.views.channels import ChannelMemberUserListView, ChannelsListCountView
from networks.views.locations import UserCheckinsView, SavedLocationDetailView, SavedLocationForUserListView
from folders.views.folders import FolderForUserListView
from folders.views.todolists import ToDoListForUserListView, ToDoListCountsForUserListView
from issues.views.todos import ToDoForUserListView
from issues.views.issues import IssueForUserListView


urlpatterns = [
    path('', UserListView.as_view(), name='users-root'),
    path('unsubscribe/', UnsubscribeView.as_view(), name='unsubscribe-emails'),
    path('current-user/', CurrentUserView.as_view(), name='current-user-detail'),
    path('user-memberships/', UserMembershipsView.as_view(), name='current-user-memberships'),
    path('<str:username>/', UserDetailView.as_view(), name='users-detail'),
    path('<str:username>/mute/', UserMuteView.as_view(), name='users-mute'),
    path('<str:username>/visibility/', UserVisibilityView.as_view(), name='user-visibility'),
    path('<str:username>/shares/', ShareForUserListView.as_view(), name='user-shares-root'),
    path('<str:username>/shares/<uuid:pk>/', ShareDetailView.as_view(), name='user-shares-detail'),
    path('<str:username>/comments/', CommentForUserListView.as_view(), name='user-comments'),
    path('<str:username>/comments/<uuid:pk>/', CommentDetailView.as_view(), name='user-comments-detail'),
    path('<str:username>/flags/', FlagForUserListView.as_view(), name='user-flags'),
    path('<str:username>/flags/<uuid:pk>/', FlagDetailView.as_view(), name='user-flags-detail'),
    path('<str:username>/likes/', LikeForUserListView.as_view(), name='user-likes-root'),
    path('<str:username>/likes/<uuid:pk>/', LikeDetailView.as_view(), name='user-likes-detail'),
    path('<str:content_key>/images/', ProfileImagesListView.as_view(), name='user-images-root'),
    path('<str:content_key>/images/<int:pk>/', ProfileImagesDetailView.as_view(), name='user-images-detail'),
    path('<str:username>/rsvps/', RSVPForUserListView.as_view(), name='user-rsvps-root'),
    path('<str:username>/rsvps/<uuid:pk>/', RSVPDetailView.as_view(), name='user-rsvps-detail'),
    # path('<str:username>/gallery/', UserUploadsListView.as_view(), name='user-uploads'),
    path('<str:username>/messages/', InAppNotificationsListView.as_view(), name='user-messages-root'),
    # path('<str:username>/messages/<uuid:pk>/', InAppNotificationsDetailView.as_view(), name='user-messages-detail'),
    path('<str:username>/memberships/', UserMembershipListView.as_view(), name='user-networks-root'),
    path('<str:username>/memberships/<uuid:member_uid>/',
         UserMembershipDetailView.as_view(), name='user-membership-details'),
    path('<str:username>/posts/', PostForUserListView.as_view(), name='user-posts'),
    path('<str:username>/layernotification/', SendMessageNotification.as_view(), name='user-notification'),
    path('<str:username>/memberships/<uuid:member_uid>/channels/',
         ChannelMemberUserListView.as_view(), name='user-channel-memberships'),
    path('<str:username>/memberships/<uuid:member_uid>/channels_count/',
         ChannelsListCountView.as_view(), name='user-channel-counts'),
    path('<str:username>/relationships/<uuid:relationship_id>/',
         RelationshipUpdateView.as_view(), name='user-relationships-detail'),
    path('<str:username>/relationships/<str:status_slug>/',
         RelationShipListView.as_view(), name='user-relationships'),
    path('<str:username>/contacts/', ContactsListView.as_view(), name='user-contact-import'),
    path('<str:username>/welcome/', WelcomeForContactListView.as_view(), name='user-welcome-root'),
    path('<str:username>/mutecontents/', UserContentMuteView.as_view(), name='user-muted-contents'),
    path('<str:username>/tags/', TagsListView.as_view(), name='user-tags-list'),
    path('<str:username>/tags/<uuid:uid>/', TagDetailView.as_view(), name='user-tags-list'),
    path('<str:username>/invitations/', InvitesListView.as_view(), name='user-invites-list'),
    path('<str:username>/checkins/', UserCheckinsView.as_view(), name='user-checkin-list'),
    path('<str:username>/password/change/', ChangePasswordView.as_view(), name='user-password-change'),
    path('<str:username>/savedlocations/', SavedLocationForUserListView.as_view(), name='user-saved-location'),
    path('<str:username>/savedlocations/<uuid:pk>/', SavedLocationDetailView.as_view(),
         name='user-saved-location-detail'),
    path('<str:username>/folders/', FolderForUserListView.as_view(), name='user-folders'),
    path('<str:username>/todolists/', ToDoListForUserListView.as_view(), name='user-todolist'),
    path('<str:username>/todolists_counts/', ToDoListCountsForUserListView.as_view(),
         name='user-todolist-counts'),
    path('<str:username>/mutecontents/<uuid:mute_uid>/',
         UserContentMuteDetailView.as_view(), name='user-content-mute-detail'),
    path('<str:username>/mute/<uuid:mute_uid>/', UserMuteDetailView.as_view(), name='user-mute-detail'),
    path('<str:username>/reminders/', ReminderForUserListView.as_view(), name='user-bookmarks-root'),
    path('<str:username>/reminders/<uuid:pk>/', ReminderDetailView.as_view(), name='user-bookmarks-detail'),
    path('<str:username>/todos/', ToDoForUserListView.as_view(), name='user-todos'),
    path('<str:username>/multiple_comments/', GenericForUserMultipleListView.as_view(), name='user-multiple-comments'),
    path('<str:username>/issues/', IssueForUserListView.as_view(), name='user-issues'),
    path('<str:username>/<uuid:network_uid>/<slug:slug>/', UserSampleResponseView.as_view(), name='user-tags-list'),
    path('register-by-token/<str:backend>/', SocialAppSignupView.as_view(), name='register-by-token'),
]
