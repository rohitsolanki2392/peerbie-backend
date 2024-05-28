from django.urls import path
from .views import MemoryAPIView,MessageAPIView,UrlAPIView
urlpatterns = [
    path('memory/', MemoryAPIView.as_view(), name='memory-api'),
    path('message/', MessageAPIView.as_view(), name='message-api'),
    path('url_upload/', UrlAPIView.as_view(), name='url-api')
]
