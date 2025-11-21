from django.urls import path

from mcp_api.views.todo_api import UpdateTodoStatusView


urlpatterns = [
    path("update-todo/", UpdateTodoStatusView.as_view(), name="update_todo"),
]