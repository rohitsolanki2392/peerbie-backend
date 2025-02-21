from django.core.management.base import BaseCommand
from networks.models import Network,Member
from personal_ai.task import sync_llm_data,sync_twin_data
from concurrent.futures import ThreadPoolExecutor
class Command(BaseCommand):
    help = "Syncs LLM data every hour"

    def handle(self, *args, **kwargs):
        networks = list(Network.objects.filter(ai_enabled=True))  
        members = list(Member.objects.filter(twin__isnull=False))  

        # Dynamic max_workers calculation
        network_workers = max(1, min(10, len(networks)))  
        member_workers = max(1, min(10, len(members)))

        with ThreadPoolExecutor(max_workers=network_workers) as executor:
            executor.map(self.process_network, networks)

        with ThreadPoolExecutor(max_workers=member_workers) as executor:
            executor.map(self.process_member, members)

    def process_network(self, network):
        result = sync_llm_data(network.uid)
        self.stdout.write(self.style.SUCCESS(f"Processed {network.uid}: {result}"))

    def process_member(self, member):
        result = sync_twin_data(member.uid)
        self.stdout.write(self.style.SUCCESS(f"Processed Member {member.uid}: {result}"))