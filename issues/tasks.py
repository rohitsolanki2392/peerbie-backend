
from celery.task import task
from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.template.loader import get_template
from django.utils.translation import ugettext as _

# from issues.issues_template_data import create_sample_project_tasks_member, create_sample_project_tasks_admin
from django.utils import translation

from issues.issues_template_data import DefaultTodoHelper

@task
def create_assign_member_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=False).create_sample_project_tasks()


@task
def create_assign_admin_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=True).create_sample_project_tasks()

@task
def send_project_update(project_uid, update_data):
    """Send project updates"""

    from issues.models import Project
    project = Project.objects.get(uid=project_uid)
    user = project.user
    now = user.profile.localized_time()
    data = {
        "project": project,
        "date": user.profile.localized_time(),
        "user": project.user,
        "now": now,
        "update_data": update_data

    }
    to_email = [project.user.email]
    profile = project.user.profile
    if profile:
        if profile.language:
            lang = profile.language.code
            if not lang and profile.country.code == 'tr':
                lang = 'tr'
            if lang:
                translation.activate(lang)
    from_email = 'no-reply@peerbie.com'
    template_name = 'email/project_update.html'
    subject = _("%(project_name)s updates") % {"project_name": project.name}

    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=from_email)
    msg.content_subtype = 'html'
    msg.send()
    translation.deactivate()
