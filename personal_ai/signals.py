from django.db.models.signals import post_save, pre_save, post_delete
from django.db import transaction
from django.dispatch import receiver
from issues.models import ToDo, Project
from personal_ai.tasks import trigger_ai_estimate_task,generate_team_analysis_task,auto_train_digital_twin_task, trigger_member_hourly_rate
from networks.models import Network, Channel, Member
from decimal import Decimal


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

@receiver(pre_save, sender=Member)
def run_auto_train_when_twin_changes(sender, instance, **kwargs):
    try:
        existing_member = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return

    if existing_member.twin != instance.twin and instance.twin:
        print(f"Twin assigned/changed for member {instance.uid}, triggering training.")
        auto_train_digital_twin_task.delay(str(instance.uid))


@receiver(post_save, sender=Member)
def trigger_ai_hourly_rate(sender, instance, created, **kwargs):
    if created and (instance.hourly_cost is None):
        trigger_member_hourly_rate.delay(instance.uid)  


def get_hourly_cost(instance: ToDo) -> Decimal:
    member = None
    if instance.assignee:
        member = Member.objects.filter(user=instance.assignee,network=instance.network).first()

    if not member and instance.user:
        member = Member.objects.filter(user=instance.user,network=instance.network).first()

    if member and member.hourly_cost:
        return Decimal(member.hourly_cost)
    return Decimal("40.00")

@receiver(post_save, sender=ToDo)
def update_project_on_task_save(sender, instance, created, **kwargs):

    project_id = instance.project_id
    if not project_id:
        return
    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return 

    update_fields = {}
    estimated_budget = project.estimated_budget or Decimal("0.00")
    current_spending = project.current_spending or Decimal("0.00")
    ai_estimate_time_total = project.ai_estimate_time or Decimal("0.00")

    if not instance.elapsed_time:  
        if instance.ai_estimate_time and instance.estimate:
            return

        if instance.ai_estimate_time and not instance.estimate:
            hourly_cost = get_hourly_cost(instance)
            new_estimated = estimated_budget + (Decimal(instance.ai_estimate_time) * hourly_cost)
            update_fields["estimated_budget"] = new_estimated

            ai_estimate_time_total += Decimal(instance.ai_estimate_time)
            update_fields["ai_estimate_time"] = ai_estimate_time_total

        elif instance.estimate and not instance.ai_estimate_time:
            hourly_cost = get_hourly_cost(instance)
            new_estimated = estimated_budget + (Decimal(instance.estimate) * hourly_cost)
            update_fields["estimated_budget"] = new_estimated

            ai_estimate_time_total += Decimal(instance.estimate)
            update_fields["ai_estimate_time"] = ai_estimate_time_total

    if instance.elapsed_time:
        hourly_cost = get_hourly_cost(instance)
        new_spending = current_spending + (Decimal(instance.elapsed_time) * hourly_cost)
        update_fields["current_spending"] = new_spending

    if update_fields:
        Project.objects.filter(uid=project.uid).update(**update_fields)


@receiver(post_delete, sender=ToDo)
def update_project_on_task_delete(sender, instance, **kwargs):
    project_id = instance.project_id
    if not project_id:
        return

    try:
        project = Project.objects.get(pk=project_id)
    except Project.DoesNotExist:
        return 

    estimated_budget = project.estimated_budget or Decimal("0.00")
    current_spending = project.current_spending or Decimal("0.00")
    ai_estimate_time_total = project.ai_estimate_time or Decimal("0.00")
    hourly_cost = get_hourly_cost(instance)

    if instance.ai_estimate_time:  
        estimate_value = Decimal(instance.ai_estimate_time)
        estimated_budget -= estimate_value * hourly_cost
        ai_estimate_time_total -= estimate_value

    elif instance.estimate:  
        estimate_value = Decimal(instance.estimate)
        estimated_budget -= estimate_value * hourly_cost
        ai_estimate_time_total -= estimate_value

    if instance.elapsed_time:
        current_spending -= Decimal(instance.elapsed_time) * hourly_cost

    project.estimated_budget = estimated_budget
    project.current_spending = current_spending
    project.ai_estimate_time = ai_estimate_time_total
    project.save(update_fields=["estimated_budget", "current_spending", "ai_estimate_time"])
