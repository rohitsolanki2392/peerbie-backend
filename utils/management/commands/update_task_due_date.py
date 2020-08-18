"""Module includes management command that calculates datacompleteness."""
from django.core.management.base import BaseCommand
from datetime import datetime
from issues.models import ToDo, Issue


class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        for todo in ToDo.objects.filter(status=Issue.Status.OPEN.value):
            if todo.repeat_cycle == Issue.RepeatCycles.ONE_OFF.value:
                due_days = datetime.now() - todo.one_off if todo.one_off else todo.created
            else:
                due_days = datetime.now() - todo.created
            if todo.repeat_cycle == Issue.RepeatCycles.WEEKLY.value:
                due = due_days.days // 7
            elif todo.repeat_cycle == Issue.RepeatCycles.MONTHLY.value:
                due = due_days.days // 30
            else:
                due = due_days.days
            todo.due_time = str(due)
            todo.save()
