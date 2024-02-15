"""Module includes management command that calculates datacompleteness."""
from django.core.management.base import BaseCommand
from datetime import datetime, timedelta
from generic.models import Reminder
from notifications.models import InAppNotificationType


class Command(BaseCommand):
    """Command baseclass."""

    # 0 5 1 * * At 05:00 on day-of-month 1..
    # 0 5 * * 0 At 00:00 on At 05:00 on Sunday.
    # 0 5 * * * At 05:00.
    """
        0 5 * * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 0
        0 5 * * 1 /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 1
        0 5 1 * * /home/peerbie/.venv/backend/bin/python2.7 /home/peerbie/backend/manage.py  send_circle_report 2
    """

    # def add_arguments(self, parser):
    #     parser.add_argument('option', type=int)

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        reminders = Reminder.objects.filter(
            end=False,
            reminder_at__range=(datetime.now(), datetime.now() + timedelta(minutes=1)),
        ).select_related("user", "content_type")
        inappnotification_type = InAppNotificationType.objects.filter(
            slug="new-reminder"
        ).first()
        for reminder in reminders:
            if inappnotification_type:
                duplicate_list = Reminder.objects.filter(
                    user=reminder.user,
                    content_type=reminder.content_type,
                    content_uid=reminder.content_uid,
                    reminder_at=reminder.reminder_at,
                    end=True,
                )
                if duplicate_list.count() > 1:
                    duplicate_list.exclude(uid=reminder.uid).update(end=True)
                if not reminder.end:
                    reminder.create_inappnotifications(
                        user=reminder.user,
                        inappnotification_type=inappnotification_type,
                    )
                    reminder.end = True
                    reminder.save()
