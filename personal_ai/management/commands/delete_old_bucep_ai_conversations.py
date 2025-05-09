from django.core.management.base import BaseCommand
from datetime import timedelta
from django.utils import timezone
from personal_ai.models import BucepAIConversation 

class Command(BaseCommand):
    help = "Delete Ai conversations older than 7 days"

    def handle(self, *args, **kwargs):
        cutoff = timezone.now() - timedelta(days=7)
        BucepAIConversation.objects.filter(created_at__lt=cutoff).delete()
