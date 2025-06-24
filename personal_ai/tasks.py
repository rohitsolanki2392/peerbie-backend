from celery import shared_task
from issues.models import ToDo
from personal_ai.task import task_estimate_view  # Apna AI estimate ka logic

@shared_task
def trigger_ai_estimate_task(todo_uid):
    try:
        print("Celery task started for:", todo_uid)
        task = ToDo.objects.get(uid=todo_uid)
        task_estimate_view(task)
    except ToDo.DoesNotExist:
        print("ToDo not found for UID:", todo_uid)
