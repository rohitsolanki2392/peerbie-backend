from concurrent.futures import ThreadPoolExecutor
from django.core.management.base import BaseCommand
from django.core.management import call_command

commands = [
    "cache_posts", "fetch_bcekmece_events", "fetch_bcekmece_locations", "utils_cleanup_database", 
]

class Command(BaseCommand):
    """Command baseclass."""

    def handle(self, *args, **kwargs):
        with ThreadPoolExecutor(max_workers=len(commands)) as executor:
            executor.map(call_command, commands)
