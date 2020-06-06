"""Defines all the api urls."""

from django.urls import include, path

from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from django.views.generic import TemplateView
# from notifications.views.notifications import InAppNotificationsAllUsersListView

from generic.views.likes import LikeForCommentListView
from generic.views.invites import InviteDetailView
from utils.views.webhooks import AppRedirectView
from networks.views.roles import RoleDetailView
from networks.views.networks import MembershipVerification, MembershipReVerification,\
    MembershipDetailView, NetworkLocations
from generic.views.welcomes import WelcomeForMemberListView
# from users.views.contacts import ContactsDetailView
from utils.views.docs import TermsConditionView, PrivacyPolicyView
from utils.views.zoom_helper import ZoomOauthView, ZoomTokenRefreshView, ZoomEventView
from folders.views.todolists import ToDoListDetailView
from issues.views.todos import ToDoListView, ToDoDetailView


urlpatterns = [
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),

    path('users/', include('users.urls')),
    # path('contributors/', include('contributors.urls.accounts')),
    path('uploads/', include('uploads.urls.uploads')),
    path('issues/', include('issues.urls.issues')),
    path('geo/', include('geo.urls')),
    path('_support/', include('utils.urls')),
    path('devices/', include('devices.urls')),
    path('networks/', include('networks.urls.networks')),
    # path('members/', include('networks.urls.members')),
    path('channels/', include('networks.urls.channels')),
    path('locations/', include('networks.urls.locations')),
    path('posts/', include('posts.urls')),
    path('folders/', include('folders.urls')),
    path('hashtags/', include('hashtags.urls')),

    path('invites/<uuid:invite_uid>/', InviteDetailView.as_view(), name='invites-detail'),
    path('comments/<uuid:content_pk>/likes/', LikeForCommentListView.as_view(), name='comment-like-root'),
    # path('messages/', InAppNotificationsAllUsersListView.as_view(), name='all-users-messages'),
    path('redirect/', AppRedirectView.as_view(), name='redirect-to-app'),
    path('terms_conditions/', TermsConditionView.as_view(), name='terms-condition'),
    path('privacy_policy/', PrivacyPolicyView.as_view(), name='privacy-policy'),
    path('roles/<str:slug>/', RoleDetailView.as_view(), name='role-details'),
    path('membership_verification/', MembershipVerification.as_view(), name='membership-verification'),
    path('memberships/<uuid:membership_uid>/', MembershipReVerification.as_view(), name='membership-re-verification'),

    # path('contacts/<uuid:contact_uid>/', ContactsDetailView.as_view(), name='contact-detail'),
    path('url_preview/', TemplateView.as_view(template_name="url_preview.html"), name='contact-detail'),

    # Move to members urls
    path('members/<uuid:member_uid>/', MembershipDetailView.as_view(), name='members-detail'),
    path('members/<uuid:content_pk>/welcome/', WelcomeForMemberListView.as_view(), name='member-welcome-root'),

    # move to networks
    path('networks/edit/<uuid:network_uid>/', NetworkLocations.as_view(), name='network-edit'),

    path('todolists/<uuid:todolist_uid>/', ToDoListDetailView.as_view(), name='todolist-detail'),
    path('todolists/<uuid:todolist_uid>/todos/', ToDoListView.as_view(), name='todolist-todos'),

    path('todos/<uuid:todo_uid>/', ToDoDetailView.as_view(), name='todo detail'),
    path('zoom-auth/', ZoomOauthView.as_view(), name='zoom_auth'),
    path('zoom-refresh/', ZoomTokenRefreshView.as_view(), name='zoom_refresh'),
    path('zoom-event/', ZoomEventView.as_view(), name='zoom_event'),
]
