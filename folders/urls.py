from django.urls import path
from .views.folders import FolderListView, FolderDetailView, FolderContentsView

urlpatterns = [
    path("", FolderListView.as_view(), name="folders-root"),
    path("<uuid:folder_uid>/", FolderDetailView.as_view(), name="folder-detail"),
    path(
        "<uuid:folder_uid>/contents/",
        FolderContentsView.as_view(),
        name="folder-contents-list",
    ),
]
