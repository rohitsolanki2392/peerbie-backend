# All todo related APIs that required for MCP Server


from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from api.views import BaseView
from issues.models import ToDo
from networks.models import Network


class UpdateTodoStatusView(BaseView):
    """
    Update todo status
    url: mcp/update-todo/

    """

    allowed_methods = ["post"]

    def post(self, request):
        data = self.data.copy()
        todo = get_object_or_404(ToDo, pk=data["todo_uid"])
        todo.status = data["status"]
        todo.save()

        return Response({"success": True}, status=status.HTTP_200_OK)
