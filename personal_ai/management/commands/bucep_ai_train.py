from django.core.management.base import BaseCommand
from personal_ai.task import process_and_sync_bucep_data 

class Command(BaseCommand):

    """
    Sync KEOS data into Personal AI memory in chunks.

    Use this command to send all KEOS API responses to the AI service every week.
    """

    help = "Weekly sync of KEOS API data to send AI memory. Use cron to run every 7 days."

    def handle(self, *args, **kwargs):
        process_and_sync_bucep_data()
        self.stdout.write("Municipal Service data sent successfully")
