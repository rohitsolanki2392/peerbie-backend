import uuid
from django.db import models
from django.contrib.auth.models import User
from django.contrib.postgres.fields import ArrayField, JSONField

from utils.cache.mixins import CacheableMixin
from utils.cache.utils import cached
from networks.models import Network, Channel
from users.models import get_user_full_name


class Management(models.Model, CacheableMixin):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='user_issue', on_delete=models.CASCADE)
    assignee = models.ForeignKey(
        User, null=True, blank=True, related_name='user_assigned_issue',
        on_delete=models.SET_NULL)
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)
    network = models.ForeignKey(Network, related_name='network_issue', null=True, blank=True, on_delete=models.CASCADE)
    content_privacy = JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    visible_users = models.ManyToManyField(User, blank=True)
    share_url = models.URLField(max_length=255, blank=True, null=True)

    @property
    @cached
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [{'id': user.id, 'name': get_user_full_name(user)} for user in
                    User.objects.filter(id__in=self.custom_privacy).only('id', 'username', 'first_name', 'last_name')]
        return None

    def save(self, *args, **kwargs):
        super(Management, self).save(*args, **kwargs)
        self.save_visible_users()



class Apps(models.Model, CacheableMixin):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='user_issue', on_delete=models.CASCADE)
    network = models.ForeignKey(Network, related_name='network_issue', null=True, blank=True, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    title = models.TextField(blank=True, null=True)
    columns = ArrayField(JSONField(), null=True, blank=True)
    parent = models.ForeignKey('Apps', null=True, blank=True, on_delete=models.CASCADE)


class TableItems(models.Model, CacheableMixin):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    app = models.ForeignKey(Apps, related_name='table', null=False, blank=False, on_delete=models.CASCADE)
    data = JSONField(null=False, blank=False)


