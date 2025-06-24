from django.db.models.signals import post_save
from django.db import transaction
from django.dispatch import receiver
from issues.models import ToDo
from personal_ai.tasks import trigger_ai_estimate_task

@receiver(post_save, sender=ToDo)
def trigger_ai_estimate(sender, instance, created, **kwargs):
    if created:
        transaction.on_commit(lambda: trigger_ai_estimate_task.delay(str(instance.uid)))
