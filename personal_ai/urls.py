from django.urls import path
from .views import (
    MemoryAPIView,
    UploadFileMemory,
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
    SummarizeProjectDataView,
    Createcommentai,
    SaveConversationView,
    LastConversationsView,
    UnsaveConversationView,
    GetConversationByIdView,
    AskChatGpt,
    AskGoogle,
    ImportProjectCreateView,
    EndDaySummary,
    CreateApplicationAPIView,
    PeerbieAIAssistantAPIView,
    MyTwinAssistantAPIView

)

urlpatterns = [
    path("members/<str:member_uid>/memory_store/", MemoryAPIView.as_view(), name="memory-api"),
    path("members/<str:member_uid>/twin_ai_message/", MessageAPIView.as_view(), name="message-api"),
    path("ai_message/", AIMessageAPIView.as_view(), name="aimessage-api"),
    path("members/<str:member_uid>/url_upload/", UrlAPIView.as_view(), name="url-api"),
    path("summarize_text/", SummarizeAPIView.as_view(), name="summarize-api"),
    path("better_text/", BetterTextAPIView.as_view(), name="better-api"),
    path("write_post/", WritePostAPIView.as_view(), name="write_post-api"),
    path("project_plan/", Project_planAPIView.as_view(), name="project_plan-api"),
    path("task_plan/", Task_planAPIView.as_view(), name="task_plan-api"),
    path("projects/<project_uid>/project_analysis/", CombinedProjectDataView.as_view(), name="project_analysis-data"),
    path("channels/<channel_uid>/team_analysis/", CombinedTeamDataView.as_view(), name="team_analysis-data"),
    path(
        "networks/<str:network_uid>/members/<str:member_uid>/member_analysis/",
        CombinedEmployeeDataView.as_view(),
        name="member_analysis-data",
    ),
    path("project/<project_uid>/suggest_projecttask/", SuggestProjectTask.as_view(), name="Projecttask_suggest-data"),
    path("project/<project_uid>/summarize_project/", SummarizeProjectDataView.as_view(), name="Summarize_project"),
    path("posts/<post_uid>/create_comment/", Createcommentai.as_view(), name="Create_comment"),
    path("save_conversation/", SaveConversationView.as_view(), name="save-conversation"),
    path("username/<str:username>/last_conversations/", LastConversationsView.as_view(), name="last-conversations"),
    path("conversation/<str:conversation_id>/", GetConversationByIdView.as_view(), name="get-conversation"),
    path('unsave_conversation/<str:conversation_id>/', UnsaveConversationView.as_view(), name='unsave-conversation'),


    path("members/<str:member_uid>/askchatgpt/", AskChatGpt.as_view(), name="askchatgpt-api"),
    path("members/<str:member_uid>/askgoogle/", AskGoogle.as_view(), name="askgoogle-api"),
    path("members/<str:member_uid>/upload_file/", UploadFileMemory.as_view(), name="upload-file"),
    path("network/<network_uid>/import_project_plan/", ImportProjectCreateView.as_view(), name ="Project-plan"),
    path("users/<username_uid>/end_day_summary/",EndDaySummary.as_view(),name="end-day",),
    path("networks/<network_uid>/ai_app/",CreateApplicationAPIView.as_view(),name = "Ai_App"),
    path("users/<username_uid>/peerbie_ai_assistant/",PeerbieAIAssistantAPIView.as_view(), name = "Peerbie_AI_Assistant"),
    path("members/<str:member_uid>/mytwin_assistant/",MyTwinAssistantAPIView.as_view(), name="mytwinassistant")

]