from django.urls import path
from .views import (
    MemoryAPIView,
    MessageAPIView,
    AIMessageAPIView,
    UrlAPIView,
    SummarizeAPIView,
    BetterTextAPIView,
    WritePostAPIView,
    Project_planAPIView,
    Task_planAPIView,
    CombinedProjectDataView,
    CombinedTeamDataView,
    CombinedEmployeeDataView,
    SuggestProjectTask,
    SummarizeProjectDataView
)

urlpatterns = [
    path("memory/", MemoryAPIView.as_view(), name="memory-api"),
    path("message/", MessageAPIView.as_view(), name="message-api"),
    path("ai_message/", AIMessageAPIView.as_view(), name="aimessage-api"),
    path("url_upload/", UrlAPIView.as_view(), name="url-api"),
    path("summarize_text/", SummarizeAPIView.as_view(), name="summarize-api"),
    path("better_text/", BetterTextAPIView.as_view(), name="better-api"),
    path("write_post/", WritePostAPIView.as_view(), name="write_post-api"),
    path('project_plan/',Project_planAPIView.as_view(),name='project_plan-api'),
    path('task_plan/',Task_planAPIView.as_view(), name='task_plan-api'),
    path('projects/<project_uid>/project_analysis/',CombinedProjectDataView.as_view(), name='project_analysis-data'),
    path('channels/<channel_uid>/team_analysis/',CombinedTeamDataView.as_view(), name = 'team_analysis-data'),
    path('networks/<str:network_uid>/members/<str:member_uid>/member_analysis/',CombinedEmployeeDataView.as_view(), name = 'member_analysis-data'),
    path('project/<project_uid>/suggest_projecttask/',SuggestProjectTask.as_view(), name = 'Projecttask_suggest-data'),
    path('project/<project_uid>/summarize_project/',SummarizeProjectDataView.as_view(), name = 'Summarize_project')

]
