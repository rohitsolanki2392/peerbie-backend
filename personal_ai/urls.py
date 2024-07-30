from django.urls import path
from .views import MemoryAPIView,MessageAPIView,AIMessageAPIView,UrlAPIView,SummarizeAPIView,Better_textAPIView,Write_postAPIView,Project_planAPIView,Task_planAPIView,CombinedProjectDataView,CombinedTeamDataView,CombinedEmployeeDataView,SuggestProjectTask
urlpatterns = [
    path('memory/', MemoryAPIView.as_view(), name='memory-api'),
    path('message/', MessageAPIView.as_view(), name='message-api'),
    path('ai_message/', AIMessageAPIView.as_view(), name='aimessage-api'),
    path('url_upload/', UrlAPIView.as_view(), name='url-api'),
    path('summarize_text/',SummarizeAPIView.as_view(),name = 'summarize-api'),
    path('better_text/',Better_textAPIView.as_view(),name='better-api'),
    path('write_post/',Write_postAPIView.as_view(),name='write_post-api')
   
]

    
