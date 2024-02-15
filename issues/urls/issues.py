from django.urls import path

from ..views.issues import IssueListView, IssueDetailView, IssueSubTasksView

from generic.views.likes import LikeForIssueListView
from generic.views.comments import CommentForIssueListView
from generic.views.flags import FlagForIssueListView
from generic.views.reminders import ReminderForIssueListView

urlpatterns = [
    path("", IssueListView.as_view(), name="issues-root"),
    path("<uuid:issue_uid>/", IssueDetailView.as_view(), name="issue-detail"),
    path(
        "<uuid:content_pk>/likes/",
        LikeForIssueListView.as_view(),
        name="issues-likes-root",
    ),
    path(
        "<uuid:content_pk>/comments/",
        CommentForIssueListView.as_view(),
        name="issues-comments-root",
    ),
    path(
        "<uuid:content_pk>/flags/",
        FlagForIssueListView.as_view(),
        name="issues-flags-root",
    ),
    path(
        "<uuid:content_pk>/reminders/",
        ReminderForIssueListView.as_view(),
        name="issues-reminders-root",
    ),
    path(
        "<uuid:issue_uid>/sub_tasks/",
        IssueSubTasksView.as_view(),
        name="issue-sub-tasks",
    ),
]
