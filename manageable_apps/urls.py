from django.urls import path
from manageable_apps.views.managements import ManagementListView, ManagementDetailView
from manageable_apps.views.apps import AppsListView

urlpatterns = [
    path('', ManagementListView.as_view(), name='managements-root'),
    path('<uuid:management_uid>/', ManagementDetailView.as_view(), name='management-detail'),
    path('<uuid:management_uid>/apps/', AppsListView.as_view(), name='apps-list'),

]
