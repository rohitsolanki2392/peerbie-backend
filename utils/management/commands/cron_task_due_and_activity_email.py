from concurrent.futures import ThreadPoolExecutor
from django.core.management.base import BaseCommand
from django.core.management import call_command

commands = [
    "update_task_due_date", "send_activity_email", "fetch_new_twin_data"
]

class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        with ThreadPoolExecutor(max_workers=len(commands)) as executor:
            executor.map(call_command, commands)
