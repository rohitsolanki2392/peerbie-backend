import pika
import json
import sys
import logging
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils.translation import ugettext as _
from django.db.models import Q

from datetime import datetime, timedelta


from issues.models import ToDo

loger = logging.getLogger("commands")


class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        """Handle that runs management command."""
        try:
            time_start = datetime.now()
            time_end = time_start + timedelta(minutes=10)
            queryset = (
                ToDo.objects.filter(status=ToDo.Status.OPEN.value)
                .filter(
                    Q(estimated_time__range=[time_start, time_end])
                    | Q(start_time__range=[time_start, time_end])
                )
                .select_related(
                    "user", "assignee", "user__profile", "assignee__profile"
                )
            )

            if queryset.exists():
                parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
                connection = pika.BlockingConnection(parameters)
                channel = connection.channel()
                channel.queue_declare(
                    queue="socketio-queue",
                    durable=True,
                    exclusive=False,
                    auto_delete=False,
                )
                for todo in queryset:
                    if todo.assignee:
                        user = todo.assignee
                    else:
                        user = todo.user
                    task_time = todo.start_time
                    if not task_time:
                        task_time = todo.estimated_time

                    message = _(
                        "%(user)s, you have a task coming in 10 mins!"
                        % {"user": user.profile.get_full_name}
                    )
                    body = json.dumps(
                        {
                            "type": "custom-message",
                            "message": message,
                            "userId": user.id,
                            "message2": "",
                            "task_time": str(task_time),
                            "slug": "upcoming-tasks",
                            "networkId": str(todo.network_id),
                        }
                    )
                    channel.basic_publish(
                        exchange="", routing_key="socketio-queue", body=body
                    )
                connection.close()

        except Exception as e:
            logging.error(
                "Admin Command Error: %s", " ".join(sys.argv), exc_info=sys.exc_info()
            )
            # Raise the exception again so it gets logged in standard error also.
            # raise e
