from django.urls import path
from issues.views.todos import ProjectToDoCountForDatesView
from issues.views.projects import (
    ProjectToDoListView,
    ProjectSectionListView,
    ProjectToDosOrderView,
    ProjectDuplicateView,
    ProjectSectionCountsView,
)

urlpatterns = [
    path(
        "<uuid:project_uid>/todo_count_dates/",
        ProjectToDoCountForDatesView.as_view(),
        name="project-todo-count",
    ),
    path(
        "<uuid:project_uid>/todo_order/",
        ProjectToDosOrderView.as_view(),
        name="project-todos-order",
    ),
    path(
        "<uuid:project_uid>/todos/", ProjectToDoListView.as_view(), name="project-todos"
    ),
    path(
        "<uuid:project_uid>/sections/",
        ProjectSectionListView.as_view(),
        name="project-sections",
    ),
    path(
        "<uuid:project_uid>/duplicate/",
        ProjectDuplicateView.as_view(),
        name="project-duplicate",
    ),
    path(
        "<uuid:project_uid>/sections/<uuid:section_uid>/tasks_count/",
        ProjectSectionCountsView.as_view(),
        name="project-sections-counts",
    ),
]
