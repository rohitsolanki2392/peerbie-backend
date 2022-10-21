from django.urls import path
from manageable_apps.views.managements import ManagementListView, ManagementDetailView


urlpatterns = [
    path('', ManagementListView.as_view(), name='managements-root'),
    path('<uuid:management_uid>/', ManagementDetailView.as_view(), name='management-detail'),
    # path('<uuid:hashtag_id>/<str:contents>/', HashTagContentsView.as_view(), name='hashtag-contents'),
]
