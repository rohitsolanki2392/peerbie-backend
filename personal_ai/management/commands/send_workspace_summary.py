from django.core.management.base import BaseCommand
from django.utils import timezone
from pytz import timezone as pytz_timezone,all_timezones
from networks.models import Network, Member
from personal_ai.task import generate_workspace_summary

class Command(BaseCommand):
    help = "Send daily workspace summary at 7 PM based on workspace timezone"

    def handle(self, *args, **kwargs):
        now_utc = timezone.now()
        workspaces = Network.objects.filter(ai_enabled=True, ai_conf__isnull=False)

        for ws in workspaces:
            tzname = (ws.timezone or "UTC").strip()

            if tzname == "0.00" or tzname not in all_timezones:
                self.stdout.write(self.style.WARNING(
                    f"[{ws.name}] Invalid or missing timezone '{tzname}'. Using UTC."
                ))
                tzname = "UTC"
            try:
                local_time = now_utc.astimezone(pytz_timezone(tzname))
            except Exception as e:
                self.stdout.write(self.style.WARNING(f"[{ws.name}] Invalid timezone ({tzname}): {e}. Using UTC."))
                local_time = now_utc

            if local_time.hour != 19: 
                continue

            opted_members = Member.objects.filter(network=ws, workspace_summary=True)
            if not opted_members.exists():
                self.stdout.write(self.style.WARNING(f"[{ws.name}] No members opted for workspace summary. Skipping..."))
                continue

            response = generate_workspace_summary(ws)
            if not response:
                self.stdout.write(self.style.ERROR(f"[{ws.name}] No response received."))
                continue

            if response.get("status") == 200:
                summary_text = response.get("Workspace_summary", "")
                members = Member.objects.filter(network=ws, workspace_summary=True)
                for member in members:

                    print(f"[{ws.name}] Summary for {member.user.email}: {summary_text}") # Use this Summary_text for the Email sending Anoop

                    self.stdout.write(self.style.SUCCESS(
                        f"[{ws.name}] Summary printed for {member.user.email or '[No Email]'}"
                    ))
                self.stdout.write(self.style.SUCCESS(f"[{ws.name}] Summary printed for all members."))
            elif response.get("status") == 204:
                self.stdout.write(self.style.WARNING(f"[{ws.name}] No data found today in workspace."))
            else:
                self.stdout.write(self.style.ERROR(f"[{ws.name}] Summary generation failed."))
