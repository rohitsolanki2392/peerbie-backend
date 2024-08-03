from django.urls import path
from .views import (
    MemoryAPIView,
    MessageAPIView,
    AIMessageAPIView,
    UrlAPIView,
    SummarizeAPIView,
    BetterTextAPIView,
    WritePostAPIView,
    #     ProjectPlanAPIView,
    #     TaskPlanAPIView,
    #     CombinedProjectDataView,
    #     CombinedTeamDataView,
    #     CombinedEmployeeDataView,
    #     SuggestProjectTask,
)

urlpatterns = [
    path("memory/", MemoryAPIView.as_view(), name="memory-api"),
    path("message/", MessageAPIView.as_view(), name="message-api"),
    path("ai_message/", AIMessageAPIView.as_view(), name="aimessage-api"),
    path("url_upload/", UrlAPIView.as_view(), name="url-api"),
    path("summarize_text/", SummarizeAPIView.as_view(), name="summarize-api"),
    path("better_text/", BetterTextAPIView.as_view(), name="better-api"),
    path("write_post/", WritePostAPIView.as_view(), name="write_post-api"),
]
