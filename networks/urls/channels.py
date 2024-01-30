from django.urls import path
from ..views.channels import (
    ChannelDetailView,
    ChannelMemberListView,
    ChannelMemberDetailView,
    MembersInChannelsListView,
)

urlpatterns = [
    path("<uuid:channel_uid>/", ChannelDetailView.as_view(), name="channels-detail"),
    path(
        "<uuid:channel_uid>/members/",
        ChannelMemberListView.as_view(),
        name="channel-members-list",
    ),
    path(
        "<uuid:channel_uid>/members/<uuid:member_uid>/",
        ChannelMemberDetailView.as_view(),
        name="channel-members-list",
    ),
    path(
        "<uuid:channel_uid>/network_members/",
        MembersInChannelsListView.as_view(),
        name="channel-members-list",
    ),
]
