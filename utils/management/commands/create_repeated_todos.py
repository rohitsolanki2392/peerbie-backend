"""Module includes management command that calculates datacompleteness."""
from django.core.management.base import BaseCommand
from datetime import datetime
from issues.models import ToDo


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

    def handle(self, *args, **kwargs):
        """Handle that runs management command."""

        for todo in ToDo.objects.filter(repeat_time__isnull=False, repeat_time__lte=datetime.now()):
            print ("ToDo", todo)
            try:
                todo.repeat_time = None
                todo.save()
                todo.set_one_off
                todo.pk = None
                todo.created = todo.modified = datetime.now()
                todo.number_of_opens += 1
                todo.save()
            except Exception as e:
                print (e)
                pass
