from django.urls import path
from utils.views.support import SupportView

urlpatterns = [
    path('', SupportView.as_view(), name='support-root'),
    path('<str:section>/', SupportView.as_view(), name='support-section'),
]
