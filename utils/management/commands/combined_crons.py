from concurrent.futures import ThreadPoolExecutor
from django.core.management.base import BaseCommand
from django.core.management import call_command

commands = [
    "send_reminders", "created_todolist_posts", "create_repeated_todos", 
    "create_or_update_todo_report", "process_visited_logs",
    # "update_product_indicator"
]

class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        with ThreadPoolExecutor(max_workers=len(commands)) as executor:
            executor.map(call_command, commands)
