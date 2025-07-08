from django.core.management.base import BaseCommand
from networks.models import Member
from personal_ai.task import auto_train_digital_twin_every

class Command(BaseCommand):
    help = "Fetches new Task and Project data for all members with digital twins " \
    "to auto-train their twins daily. run via a cron job once every day"

    def handle(self, *args, **kwargs):
        members_with_twin = Member.objects.filter(twin__isnull=False)
        for member in members_with_twin:
            result = auto_train_digital_twin_every(member)
            self.stdout.write(f"Member {member}: {result}")
