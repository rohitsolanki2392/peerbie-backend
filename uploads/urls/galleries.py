from django.urls import path

from ..views.galleries import GalleryItemListView, GalleryItemDetailView
from generic.views.likes import LikeForGalleryItemListView
from generic.views.flags import FlagForGalleryItemListView
from generic.views.comments import CommentForGalleryItemListView

urlpatterns = [
    path("", GalleryItemListView.as_view(), name="gallery-root"),
    path(
        "<uuid:content_pk>/likes/",
        LikeForGalleryItemListView.as_view(),
        name="gallery-likes-root",
    ),
    path(
        "<uuid:content_pk>/flags/",
        FlagForGalleryItemListView.as_view(),
        name="gallery-flags-root",
    ),
    path(
        "<uuid:content_pk>/comments/",
        CommentForGalleryItemListView.as_view(),
        name="gallery-comments-root",
    ),
    path("<uuid:uid>/", GalleryItemDetailView.as_view(), name="gallery-detail"),
]
