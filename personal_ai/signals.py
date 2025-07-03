from django.db.models.signals import post_save
from django.db import transaction
from django.dispatch import receiver
from issues.models import ToDo
from personal_ai.tasks import trigger_ai_estimate_task,generate_team_analysis_task
from networks.models import Network, Channel   


@receiver(post_save, sender=ToDo)
def trigger_ai_estimate(sender, instance, created, **kwargs):
    if created:
        transaction.on_commit(lambda: trigger_ai_estimate_task.delay(str(instance.uid)))


# Trigger when a new channel is created
@receiver(post_save, sender=Channel)
def trigger_analysis_on_new_channel(sender, instance, created, **kwargs):
    if created:
        generate_team_analysis_task.delay(instance.uid)


# # Trigger when ai_enabled becomes True on any network
# @receiver(post_save, sender=Network)
# def trigger_analysis_on_ai_enable(sender, instance, **kwargs):
#     if instance.ai_enabled:
#         networks = Network.objects.filter(ai_enabled=True)
#         for network in networks:
#             channels = Channel.objects.filter(network=network, ai_team_analysis__isnull=True)
#             for channel in channels:
#                 generate_team_analysis_task.delay(channel.uid)