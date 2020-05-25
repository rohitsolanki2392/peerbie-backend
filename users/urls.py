from django.urls import path

from users.views.users import UserListView, UserDetailView, UserMuteView, UserVisibilityView
''' , UserProfileEditView, UserMuteView,\
    EducationListView, EducationDetailView,\
    WorkListView, WorkDetailView, UserAddressListView, UserAddressDetailView,\
    ClubListView, ClubDetailView, FamilyListView, FamilyDetailView, ChangePasswordView,\
    , UserContentMuteView, UserContentMuteDetailView,\
    UserMuteDetailView
from notifications.views.notifications import InAppNotificationsListView, InAppNotificationsDetailView
from views.images import ProfileImagesListView, ProfileImagesDetailView,\
    UserUploadsListView


# from offers.views.offers import OfferForUserListView        # , ExclusiveOfferForUserListView
# from events.views.events import EventForUserListView
from payments.views.paymentmethods import PaymentMethodsForUserListView,\
    PaymentMethodsDefaultForUserView, PaymentMethodsDetailView
from payments.views.creditcards import CreditCardsForUserListView, CreditCardsForUserDetailView
# from payments.views.credits import RewardForUserListView

from generic.views.comments import CommentForUserListView, CommentDetailView
from generic.views.flags import FlagForUserListView, FlagDetailView
from generic.views.shares import ShareForUserListView, ShareDetailView
from generic.views.follows import FollowForUserListView, FollowDetailView
from generic.views.likes import LikeForUserListView, LikeDetailView
from generic.views.dislikes import DislikeForUserListView, DislikeDetailView
from generic.views.bookmarks import BookmarkForUserListView, BookmarkDetailView
# from generic.views.purchases import PurchaseDetailView
from generic.views.rsvps import RSVPForUserListView, RSVPDetailView
from generic.views.reminders import ReminderForUserListView, ReminderDetailView
from generic.views.welcomes import WelcomeForContactListView
from generic.views.invites import InvitesListView

from circles.views.circles import UserMembershipListView, UserMembershipDetailView

# from questions.views.questions import QuestionForUserListView
from posts.views.posts import PostForUserListView
from users.views.chats import ChatView, SendLayerNotification
from users.views.contacts import ContactsListView
from users.views.tags import TagsListView, TagDetailView
from relationships.views.relationships import RelationShipListView, RelationshipUpdateView
from circles.views.subcircles import SubCircleMemberUserListView
from circles.views.locations import UserCheckinsView, SavedLocationDetailView, SavedLocationForUserListView
from folders.views.folders import FolderForUserListView
'''

urlpatterns = [
    path('', UserListView.as_view(), name='users-root'),
    path('<int:username>/', UserDetailView.as_view(), name='users-detail'),
    path('<int:username>/mute/', UserMuteView.as_view(), name='users-mute'),
    path('<int:username>/visibility/', UserVisibilityView.as_view(), name='user-visibility'),
]
