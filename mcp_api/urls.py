from django.urls import path

from mcp_api.views.todo_api import UpdateTodoStatusView
from mcp_api.views.workflow_api import UpdateWorkflowStatusView


urlpatterns = [
    path("update-todo/", UpdateTodoStatusView.as_view(), name="update_todo"),
    path("update-workflow-status/", UpdateWorkflowStatusView.as_view(), name="update_workflow_status"),
]