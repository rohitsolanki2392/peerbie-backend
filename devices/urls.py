from django.urls import path
from devices.views import DeviceBadgeCountView

urlpatterns = [
    path('badge_count/', DeviceBadgeCountView.as_view(), name='devices-badge-count'),

]
