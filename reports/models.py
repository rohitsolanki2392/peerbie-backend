from django.db import models
from issues.models import Project
from networks.models import Network, Channel
from folders.models import Folder
from django.contrib.auth.models import User

# Create your models here.


class TodoReport(models.Model):
    """
    Keep summary data of a user per day per todolist
    This data is used for reporting purpose
    We can filter this by
        per user, totodlist, team, project
          per day, week, month
    """

    day = models.DateField()

    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)

    todo_list = models.ForeignKey(
        Folder, on_delete=models.CASCADE, null=True, blank=True
    )
    channel = models.ForeignKey(
        Channel, on_delete=models.CASCADE, null=True, blank=True
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True
    )

    completion_count = models.IntegerField(default=0)
    assignment_count = models.IntegerField(default=0)
    avg_time_delay = models.FloatField(default=0.0)
    avg_duration = models.FloatField(default=0.0)
    avg_dev_time = models.FloatField(default=0.0)

    def __str__(self):
        return "{} - {} - {} - {} - {}".format(
            self.day, self.user, self.todo_list, self.project, self.channel
        )
