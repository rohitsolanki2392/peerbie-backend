from django.core.management.base import BaseCommand
from django.utils import timezone
from pytz import timezone as pytz_timezone

from networks.models import Network, Member
from personal_ai.task import generate_workspace_summary

class Command(BaseCommand):
    help = "Send daily workspace summary at 7 PM based on workspace timezone"

    def handle(self, *args, **kwargs):
        now_utc = timezone.now()
        workspaces = Network.objects.filter(ai_enabled=True, ai_conf__isnull=False)
        print("^^^^^^^^^^^^^^^^^^^^44444444444444444^^^^^^^^^^^^^^^^^^^^^^^^^^",workspaces)

        for ws in workspaces:
            tzname = ws.timezone
            if not tzname or tzname == "0.00":
                tzname = "UTC"
            print("#333333333333333333333333333333333333333333333",tzname)
            try:
                local_time = now_utc.astimezone(pytz_timezone(tzname))
            except Exception:
                self.stdout.write(self.style.WARNING(f"[{ws.name}] Invalid timezone. Using UTC."))
                local_time = now_utc

        
            if local_time.hour != 19:
                continue

            if not Member.objects.filter(network=ws, workspace_summary=True).exists():
                self.stdout.write(self.style.WARNING(f"[{ws.name}] No members opted for workspace summary. Skipping..."))
                continue

            response = generate_workspace_summary(ws)

            if response.get("status") == 200:
                summary_text = response.get("Workspace_summary", "")
                for member in Member.objects.filter(network=ws,workspace_summary = True):
                    print(f"[{ws.name}] Summary for {member.user.email}: {summary_text}")
                self.stdout.write(self.style.SUCCESS(f"[{ws.name}] Summary printed for all members."))
            elif response.get("status") == 204:
                self.stdout.write(self.style.WARNING(f"[{ws.name}] No data found today in workspace."))
            else:
                self.stdout.write(self.style.ERROR(f"[{ws.name}] Summary generation failed."))
