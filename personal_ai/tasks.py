from celery import shared_task
from issues.models import ToDo
from personal_ai.task import task_estimate_view, generate_team_analysis

@shared_task
def trigger_ai_estimate_task(todo_uid):
    # Ai task estimate 
    try:
        print("Celery task started for:", todo_uid)
        task = ToDo.objects.get(uid=todo_uid)
        task_estimate_view(task)
    except ToDo.DoesNotExist:
        print("ToDo not found for UID:", todo_uid)

@shared_task
def generate_team_analysis_task(channel_uid):
    generate_team_analysis(channel_uid)
