from django.db.models.signals import m2m_changed
from django.dispatch import receiver
from .models import Comment
from .tasks import process_mentions_task

@receiver(m2m_changed, sender=Comment.mentioned_users.through)
def handle_mentioned_users_change(sender, instance, action, **kwargs):
    print(f"Signal triggered: action={action}, instance={instance}, pk={instance.pk} , post_id={instance.post_id}")
    if action == "post_add":
        if not instance.mentioned_users.exists():
            return  
        if not hasattr(instance, "_mention_task_triggered"):
            instance._mention_task_triggered = True
            process_mentions_task.delay(str(instance.pk))