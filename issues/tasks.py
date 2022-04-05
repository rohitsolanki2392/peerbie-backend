
from celery.task import task

# from issues.issues_template_data import create_sample_project_tasks_member, create_sample_project_tasks_admin

from issues.issues_template_data import DefaultTodoHelper

@task
def create_assign_member_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=False).create_sample_project_tasks()


@task
def create_assign_admin_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=True).create_sample_project_tasks()
