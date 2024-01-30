from django.urls import path

from ..views.todos import (
    ToDoDetailView,
    ToDoSubTasksView,
    ToDoSubTasksOrderView,
    ToDoDuplicateView,
    ToDoSubTasksReOrderView,
)

from generic.views.reminders import ReminderForToDoListView
from generic.views.comments import CommentForToDoListView
from generic.views.sections import ToDoSectionListView

urlpatterns = [
    path("<uuid:todo_uid>/", ToDoDetailView.as_view(), name="todo detail"),
    path(
        "<uuid:content_pk>/reminders/",
        ReminderForToDoListView.as_view(),
        name="todos-reminders-root",
    ),
    path(
        "<uuid:todo_uid>/sub_tasks/", ToDoSubTasksView.as_view(), name="todo-subtasks"
    ),
    path(
        "<uuid:todo_uid>/sections/", ToDoSectionListView.as_view(), name="todo-sections"
    ),
    path(
        "<uuid:content_pk>/comments/",
        CommentForToDoListView.as_view(),
        name="todo-comments",
    ),
    path(
        "<uuid:todo_uid>/sub_tasks_order/",
        ToDoSubTasksOrderView.as_view(),
        name="todo-subtasks-order",
    ),
    path(
        "<uuid:todo_uid>/sub_tasks_reorder/",
        ToDoSubTasksReOrderView.as_view(),
        name="todo-subtasks-reorder",
    ),
    path(
        "<uuid:todo_uid>/duplicate/", ToDoDuplicateView.as_view(), name="todo-duplicate"
    ),
]
