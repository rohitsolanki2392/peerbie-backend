from django.core.management.base import BaseCommand
from networks.models import Network,Member
from personal_ai.task import sync_llm_data,sync_twin_data
class Command(BaseCommand):
    help = "Syncs LLM data every hour"
    def handle(self, *args, **kwargs):
        networks = Network.objects.filter(ai_enabled=True)
        for network in networks:
            result = sync_llm_data(network.uid)
            self.stdout.write(self.style.SUCCESS(f"Processed {network.uid}: {result}"))
        
        members = Member.objects.filter(twin__isnull=False)
        for member in members:
            result = sync_twin_data(member.uid)
            self.stdout.write(self.style.SUCCESS(f"Processed Member {member.uid}: {result}"))