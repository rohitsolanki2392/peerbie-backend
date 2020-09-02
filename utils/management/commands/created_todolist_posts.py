"""Module includes management command that calculates datacompleteness."""
from django.core.management.base import BaseCommand
from datetime import datetime, timedelta
from notifications.models import InAppNotificationType
from posts.models import Post
from folders.models import ToDoList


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

        for todolist in ToDoList.objects.filter(
            one_off__range=(datetime.now(),
                            datetime.now() + timedelta(minutes=5))):
            print ("ToDoList", todolist)
            try:
                post = Post.create_todolist_post(todolist)
                print ("post created", post)
                if todolist.visible:
                    if todolist.collaboration:
                        inappnotification_type = InAppNotificationType.objects.get(
                            slug='new-todolist')
                    else:
                        inappnotification_type = InAppNotificationType.objects.get(slug='new-todolist')
                    todolist.create_inappnotifications(todolist.user, inappnotification_type)
            except Exception as e:
                print (e)
                pass
