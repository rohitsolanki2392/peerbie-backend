from django.urls import path
from .views.hashtags import HashTagListView, HashTagDetailView, HashTagContentsView


urlpatterns = [
    path("", HashTagListView.as_view(), name="hashtag-root"),
    path("<uuid:hashtag_id>/", HashTagDetailView.as_view(), name="hashtag-detail"),
    path(
        "<uuid:hashtag_id>/<str:contents>/",
        HashTagContentsView.as_view(),
        name="hashtag-contents",
    ),
]
