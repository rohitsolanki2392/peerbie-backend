
from celery.task import task

from issues.issues_template_data import create_sample_project_tasks_member, create_sample_project_tasks_admin


@task
def create_assign_member_tasks(member_uid):
    """Trigger from async."""
    create_sample_project_tasks_member(member_uid)


@task
def create_assign_admin_tasks(member_uid):
    """Trigger from async."""
    create_sample_project_tasks_admin(member_uid)
