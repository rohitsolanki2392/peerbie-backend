import requests

from datetime import datetime, timedelta

from issues.serializers import ToDoSerializer
import peerbie.celery as peerbie_celery
from django.conf import settings
# from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.template.loader import get_template
from django.utils.translation import ugettext as _
from django.db import models

# from issues.issues_template_data import create_sample_project_tasks_member, create_sample_project_tasks_admin
from django.utils import translation

from issues.issues_template_data import DefaultTodoHelper
from issues.models import ToDo, Attachment
from networks.models import Member
from posts.models import Post
from notifications.models import InAppNotificationType
from users.models import ActivityLog


@peerbie_celery.app.task
def create_assign_member_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=False).create_sample_project_tasks()


@peerbie_celery.app.task
def create_assign_admin_tasks(member_uid):
    """Trigger from async."""
    DefaultTodoHelper(member_uid, is_admin=True).create_sample_project_tasks()


@peerbie_celery.app.task
def send_project_update(project_uid, update_data):
    """Send project updates"""

    from issues.models import Project

    project = Project.objects.get(uid=project_uid)
    now = datetime.now()
    if project.email_last_sent and project.email_last_sent > (now - timedelta(hours=1)):
        print("already sent")
        return False
    project.email_last_sent = now
    project.save()
    user = project.user
    now = user.profile.localized_time()
    data = {
        "project": project,
        "date": user.profile.localized_time(),
        "user": project.user,
        "now": now,
        "update_data": update_data,
    }
    to_email = [project.user.email]
    profile = project.user.profile
    if profile:
        if profile.language:
            lang = profile.language.code
            if not lang and profile.country.code == "tr":
                lang = "tr"
            if lang:
                translation.activate(lang)
    template_name = "email/project_update.html"
    subject = _("%(project_name)s updates") % {"project_name": project.name}

    message = get_template(template_name).render(data)
    msg = EmailMessage(subject, message, to=to_email, from_email=settings.DEFAULT_FROM_EMAIL)
    msg.content_subtype = "html"
    msg.send()
    translation.deactivate()


@peerbie_celery.app.task
def update_todo_relations(todo_uid, image_saved, attachment_type, member_uid):
    todo = ToDo.all_objects.get(uid=todo_uid)
    member = Member.objects.get(uid=member_uid)
    todolist = todo.folder
    if todolist and todolist.post:
        todolist.open_count = todolist.todos.filter(
            status=ToDo.Status.OPEN.value
        ).count()
        todolist.save()
        todolist.delete_from_cache()
        # todo.folder.delete_from_cache()
        post = todolist.post
        post.summarized["todolist"] = post.get_todolist
        post.update_related_counts
        post.save()
        post.delete_from_cache()
    if todo.project:
        project = todo.project
        project.reset_counts
        project.save()
        project.delete_from_cache()
        for post in Post.objects.filter(network=todo.network, project=todo.project):
            # post.update_related_counts
            # post.save()
            post.delete_from_cache()
    if not image_saved and not attachment_type:
        Attachment.objects.filter(todo=todo).delete()

    if todolist and todolist.visible and todo.status == ToDo.Status.CLOSED.value:
        inappnotification_type = InAppNotificationType.objects.get(slug="todo")
        todolist.delete_from_cache()
        todo.create_inappnotifications(member.user, inappnotification_type)
    todo.delete_from_cache()
    if todo.status != ToDo.Status.OPEN.value:
        ActivityLog.create(
            member,
            [str(todo.uid)],
            type_slug=ToDo.Status.to_slug(todo.status),
            text="Task status changed to %s" % todo.status_label,
        )

@peerbie_celery.app.task
def call_ai_agent_api(todo_uid):
    """Call the agent API using requests module pass the instance description and in header pass x-api-key"""

    API_KEY = settings.AUTH_AGENT_API_KEY
    todo = ToDo.objects.get(uid=todo_uid)
    profile = todo.assignee.profile

    ai_agent_config = profile.ai_agent_config
    if not ai_agent_config:
        print(f"No AI agent config found for Agent {profile.user}")
        return
    
    # Load additional fields from config
    fields = ai_agent_config.fields.split(',')
    serializer = ToDoSerializer(instance=todo)
    payload = serializer.data
    try:
        for field_str in fields:
            field_names = field_str.split('__')
            obj = todo
            value = None
            for field_name in field_names:
                if hasattr(obj, field_name):
                    obj = getattr(obj, field_name)
            if not isinstance(obj, models.Model):
                value = obj
            if value is not None:
                payload[field_str] = value
    except AttributeError:
        print(f"Invalid field path: {field_str}")
        return

    payload.update({
        "instagram_access_token": todo.network.get_instagram_access_token(),
        "instagram_page_id": todo.network.get_instagram_user_id(),
    })

    api_url = ai_agent_config.api_url
    api_key = ai_agent_config.api_key

    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
    }

    response = requests.post(
        api_url,
        json=payload,
        headers=headers,
    )

    if response.status_code == 200:
        print(f"Agent API called successfully for ToDo {todo.uid}")
    else:
        print(f"Agent API response error: {response.text}")
