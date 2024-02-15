from django.urls import path
from posts.views.posts import (
    PostListView,
    PostDetailView,
    GalleryForPostListView,
    PostSubTasksView,
    ViewForPostListView,
)
from generic.views.comments import CommentForPostListView
from generic.views.likes import LikeForPostListView
from posts.views.choices import ChoiceForPostListView, ChoiceForPostDetailView
from posts.views.votes import VoteForPostListView
from generic.views.rsvps import RSVPForPostListView
from generic.views.reminders import ReminderForPostListView

urlpatterns = [
    path("", PostListView.as_view(), name="posts-root"),
    path("<uuid:post_uid>/", PostDetailView.as_view(), name="post-detail"),
    path(
        "<uuid:content_pk>/comments/",
        CommentForPostListView.as_view(),
        name="post-comment-list",
    ),
    path(
        "<uuid:content_pk>/likes/", LikeForPostListView.as_view(), name="post-like-list"
    ),
    path(
        "<uuid:content_pk>/gallery/",
        GalleryForPostListView.as_view(),
        name="post-gallery-list",
    ),
    path(
        "<uuid:post_uid>/choices/",
        ChoiceForPostListView.as_view(),
        name="post-choice-list",
    ),
    path(
        "<uuid:post_uid>/choices/<uuid:choice_uid>/",
        ChoiceForPostDetailView.as_view(),
        name="post-choice-detail",
    ),
    path(
        "<uuid:post_uid>/votes/", VoteForPostListView.as_view(), name="post-votes-list"
    ),
    path(
        "<uuid:content_pk>/rsvps/",
        RSVPForPostListView.as_view(),
        name="post-rsvps-list",
    ),
    path(
        "<uuid:content_pk>/reminders/",
        ReminderForPostListView.as_view(),
        name="post-reminders-list",
    ),
    path(
        "<uuid:post_uid>/sub_tasks/", PostSubTasksView.as_view(), name="post-sub-tasks"
    ),
    path("<uuid:post_uid>/views/", ViewForPostListView.as_view(), name="post-views"),
]
