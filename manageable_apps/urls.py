from django.urls import path
from manageable_apps.views.managements import ManagementListView


urlpatterns = [
    path('', ManagementListView.as_view(), name='managements-root'),
    # path('<uuid:hashtag_id>/', HashTagDetailView.as_view(), name='hashtag-detail'),
    # path('<uuid:hashtag_id>/<str:contents>/', HashTagContentsView.as_view(), name='hashtag-contents'),
]
