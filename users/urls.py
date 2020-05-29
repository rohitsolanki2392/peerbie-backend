from django.urls import path

from users.views.users import UserListView, UserDetailView, UserMuteView, UserVisibilityView,\
    ChangePasswordView, UserContentMuteView, UserContentMuteDetailView, UserMuteDetailView
from generic.views.shares import ShareForUserListView, ShareDetailView

from notifications.views.notifications import InAppNotificationsListView, InAppNotificationsDetailView
from views.images import ProfileImagesListView, ProfileImagesDetailView,\
    UserUploadsListView

from generic.views.comments import CommentForUserListView, CommentDetailView
from generic.views.flags import FlagForUserListView, FlagDetailView
from generic.views.likes import LikeForUserListView, LikeDetailView
from generic.views.rsvps import RSVPForUserListView, RSVPDetailView
from generic.views.reminders import ReminderForUserListView, ReminderDetailView
from generic.views.welcomes import WelcomeForContactListView
from generic.views.invites import InvitesListView
from users.views.chats import SendMessageNotification

from circles.views.circles import UserMembershipListView, UserMembershipDetailView

# from questions.views.questions import QuestionForUserListView
from posts.views.posts import PostForUserListView
from users.views.contacts import ContactsListView
from users.views.tags import TagsListView, TagDetailView
from relationships.views.relationships import RelationShipListView, RelationshipUpdateView
from circles.views.subcircles import ChannelMemberUserListView
from circles.views.locations import UserCheckinsView, SavedLocationDetailView, SavedLocationForUserListView
from folders.views.folders import FolderForUserListView
from folders.views.todolist import ToDoListForUserListView
from issues.views.todos import ToDoForUserListView


urlpatterns = [
    path('', UserListView.as_view(), name='users-root'),
    path('<int:username>/', UserDetailView.as_view(), name='users-detail'),
    path('<int:username>/mute/', UserMuteView.as_view(), name='users-mute'),
    path('<int:username>/visibility/', UserVisibilityView.as_view(), name='user-visibility'),
    path('<int:username>/shares/', ShareForUserListView.as_view(), name='user-shares-root'),
    path('<int:username>/shares/<uuid:pk>/', ShareDetailView.as_view(), name='user-shares-detail'),
    path('<int:username>/comments/', CommentForUserListView.as_view(), name='user-comments'),
    path('<int:username>/comments/<uuid:pk>/', CommentDetailView.as_view(), name='user-comments-detail'),
    path('<int:username>/flags/', FlagForUserListView.as_view(), name='user-flags'),
    path('<int:username>/flags/<uuid:pk>/', FlagDetailView.as_view(), name='user-flags-detail'),
    path('<int:username>/likes/', LikeForUserListView.as_view(), name='user-likes-root'),
    path('<int:username>/likes/<uuid:pk>/', LikeDetailView.as_view(), name='user-likes-detail'),
    path('<str:content_key>/images/', ProfileImagesListView.as_view(), name='user-images-root'),
    path('<str:content_key>/images/<int:pk>/', ProfileImagesDetailView.as_view(), name='user-images-detail'),
    path('<int:username>/rsvps/', RSVPForUserListView.as_view(), name='user-rsvps-root'),
    path('<int:username>/rsvps/<uuid:pk>/', RSVPDetailView.as_view(), name='user-rsvps-detail'),
    path('<int:username>/gallery/', UserUploadsListView.as_view(), name='user-uploads'),
    path('<int:username>/messages/', InAppNotificationsListView.as_view(), name='user-messages-root'),
    path('<int:username>/messages/<uuid:pk>/', InAppNotificationsDetailView.as_view(), name='user-messages-detail'),
    path('<int:username>/memberships/', UserMembershipListView.as_view(), name='user-circles-root'),
    path('<int:username>/memberships/<uuid:member_uid>/',
         UserMembershipDetailView.as_view(), name='user-membership-details'),
    path('<int:username>/posts/', PostForUserListView.as_view(), name='user-posts'),
    path('<int:username>/layernotification/', SendMessageNotification.as_view(), name='user-notification'),
    path('<int:username>/memberships/<uuid:member_uid>/channels/',
         ChannelMemberUserListView.as_view(), name='user-channel-memberships'),
    path('<int:username>/relationships/<int:relationship_id>/',
         RelationshipUpdateView.as_view(), name='user-relationships-detail'),
    path('<int:username>/relationships/<str:status_slug>/',
         RelationShipListView.as_view(), name='user-relationships'),
    path('<int:username>/contacts/', ContactsListView.as_view(), name='user-contact-import'),
    path('<int:username>/welcome/', WelcomeForContactListView.as_view(), name='user-welcome-root'),
    path('<int:username>/mutecontents/', UserContentMuteView.as_view(), name='user-muted-contents'),
    path('<int:username>/tags/', TagsListView.as_view(), name='user-tags-list'),
    path('<int:username>/tags/<uuid:uid>/', TagDetailView.as_view(), name='user-tags-list'),
    path('<int:username>/invitations/', InvitesListView.as_view(), name='user-invites-list'),
    path('<int:username>/checkins/', UserCheckinsView.as_view(), name='user-checkin-list'),
    path('<int:username>//password/change/', ChangePasswordView.as_view(), name='user-password-change'),
    path('<int:username>/savedlocations/', SavedLocationForUserListView.as_view(), name='user-saved-location'),
    path('<int:username>/savedlocations/<uuid:pk>/', SavedLocationDetailView.as_view(),
         name='user-saved-location-detail'),
    path('<int:username>/folders/', FolderForUserListView.as_view(), name='user-folders'),
    path('<int:username>/todolists/', ToDoListForUserListView.as_view(), name='user-todolist'),
    path('<int:username>/mutecontents/<uuid:mute_uid>/',
         UserContentMuteDetailView.as_view(), name='user-content-mute-detail'),
    path('<int:username>/mute/<uuid:mute_uid>/', UserMuteDetailView.as_view(), name='user-mute-detail'),
    path('<int:username>/reminders/', ReminderForUserListView.as_view(), name='user-bookmarks-root'),
    path('<int:username>/reminders/<uuid:pk>/', ReminderDetailView.as_view(), name='user-bookmarks-detail'),
    path('<int:username>/reminders/', ToDoForUserListView.as_view(), name='user-todos'),

]
