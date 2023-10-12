import uuid
from django.db import models
from django.contrib.auth.models import User
from django.template.defaultfilters import slugify
from django.contrib.postgres.fields import ArrayField
from manageable_apps.utils import WorkFlow

from utils.cache.mixins import CacheableMixin
from utils.cache.utils import cached
from networks.models import Network, Channel
from users.models import Profile, get_user_full_name
from simple_history.models import HistoricalRecords
from notifications.models import InAppNotifications
from utils.datastructures import CustomEnum
from utils.helpers import validate_uuid4


class ManagementBase(models.Model, CacheableMixin):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, related_name="custom_%(class)s", on_delete=models.CASCADE
    )
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    visible_users = models.ManyToManyField(User, blank=True)

    network = models.ForeignKey(
        Network,
        related_name="custom_%(class)s",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    share_url = models.URLField(max_length=255, blank=True, null=True)

    class Meta:
        abstract = True


class Management(ManagementBase):
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    history = HistoricalRecords()

    @property
    @cached
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    def save(self, *args, **kwargs):
        super(Management, self).save(*args, **kwargs)
        self.save_visible_users()


class CustomApp(ManagementBase):

    class Status(CustomEnum):
        DRAFT = 0
        PUBLISHED = 1

    assignee = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="assigned_apps",
        on_delete=models.SET_NULL,
    )
    title = models.TextField(blank=True, null=True)
    columns = ArrayField(models.JSONField(), null=True, blank=True)
    parent = models.ForeignKey(
        "CustomApp", null=True, blank=True, on_delete=models.CASCADE
    )
    management = models.ForeignKey("Management", on_delete=models.CASCADE, null=True, blank=True)
    actions = ArrayField(models.JSONField(), null=True, blank=True)
    states = ArrayField(models.JSONField(), null=True, blank=True)
    workflow = models.JSONField(null=True, blank=True)
    channel = models.ForeignKey(
        Channel, null=True, blank=True, on_delete=models.CASCADE
    )
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    visible_users = models.ManyToManyField(User, blank=True)
    history = HistoricalRecords()
    icon = models.CharField(max_length=50, null=True, blank=True)
    colour = models.CharField(max_length=50, null=True, blank=True)
    form_title = models.CharField(max_length=150, null=True, blank=True)
    status = models.IntegerField(choices=Status.as_user_friendly(), default=Status.DRAFT.value)

    def save(self, *args, **kwargs):
        user_keys = ["assignee", "assignedUser", "assigned_user"]
        if self.columns:
            for column in self.columns:
                if "uid" not in column:
                    column["uid"] = str(uuid.uuid4())
                if "name" in column:
                    name = slugify(column["name"])
                    if name in user_keys:
                        name = "assigned_user"
                    column["name"] = name
        if self.actions and isinstance(self.actions, list):
            for action in self.actions:
                if "uid" not in action:
                    action["uid"] = str(uuid.uuid4())

                if action["fields"]:
                    for field in action["fields"]:
                        if "uid" not in field:
                            field["uid"] = str(uuid.uuid4())
                        if "name" in field:
                            name = slugify(field["name"])
                            if name in user_keys:
                                name = "assigned_user"
                            field["name"] = name
                        
                for key in user_keys:
                    if key in action:
                        action["assignedUser"] = action[key]
        if self.states and isinstance(self.states, list):
            for state in self.states:
                if "uid" not in state:
                    state["uid"] = str(uuid.uuid4())
                for key in user_keys:
                    if key in state:
                        state["assigned_user"] = state[key]

        super(CustomApp, self).save(*args, **kwargs)
        self.save_visible_users()

    @property
    @cached
    def formatted_custom_privacy(self):
        if self.custom_privacy and self.custom_privacy != []:
            return [
                {"id": user.id, "name": get_user_full_name(user)}
                for user in User.objects.filter(id__in=self.custom_privacy).only(
                    "id", "username", "first_name", "last_name"
                )
            ]
        return None

    @property
    def get_template_data(self):
        data = {
            "title": self.title,
            "description": self.description,
        }
        columns = []
        actions = []
        states = []
        if self.columns:
            for col in self.columns:
                if 'uid' in col:
                    col.pop('uid')
                columns.append(col)
        data["columns"] = columns

        if self.actions:
            for action in self.actions:
                if 'uid' in action:
                    action.pop('uid')
                if action["fields"]:
                    for field in action["fields"]:
                        if "uid" in field:
                            field.pop('uid')
                actions.append(action)
        data["actions"] = actions

        if self.states:
            for state in self.states:
                if 'uid' in state:
                    state.pop('uid')
                states.append(state)
        data["states"] = states
        return data

    @property
    def status_label(self):
        return self.Status.to_slug(self.status)

    def get_states(self):
        if not self.states:
            self.states = []
        self.states.insert(0, {"uid": str(uuid.uuid4()), "colour": '#ffffff', "textColour": "#333333", "state": "New"})
        return self.states

    def get_actions(self, actions=None):
        from users.serializers import UserSerializer
        if self.actions or actions:
            actions = actions or self.actions
            for action in actions:
                if "assignedUser" in action and isinstance(action['assignedUser'], str):
                    assigned_user = action["assignedUser"]
                    if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
                        user = Profile.objects.select_related("user").get(uid=assigned_user).user
                        action["assignedUser"] = UserSerializer(user, network=self.network, user=self.user).data
        return self.actions
    

    def update_table_items(self):
        workflow = self.workflow
        table_items = []
        for table_item in self.table_items.all():
            action, actions = table_item.get_action_data(self.actions)
            workflow_data = {
                "workflow": workflow,
                "states": self.get_states(),
                "actions": actions,
                }
            _, actions = WorkFlow(workflow_data).get_sorted_actions_and_states()
            table_item.action = action
            table_item.actions = actions
            table_items.append(table_item)

        TableItem.objects.bulk_update(table_items, ["action", "actions"])


class TableItem(ManagementBase):
    app = models.ForeignKey(
        CustomApp,
        related_name="table_items",
        null=False,
        blank=False,
        on_delete=models.CASCADE,
    )
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE)
    data = models.JSONField(null=False, blank=False)
    action = models.JSONField(null=True, blank=True)
    state = models.JSONField(null=True, blank=True)
    actions = models.JSONField(null=True, blank=True)
    history = HistoricalRecords()

    def create_inappnotifications(self, user=None, inappnotification_type=None):
        msg = InAppNotifications(inappnotification_type=inappnotification_type, content=self, user=user)
        msg.save()

    @property
    def custom_privacy(self):
        return self.app.custom_privacy

    @property
    def content_privacy(self):
        return self.app.custom_privacy

    @property
    def visible_users(self):
        return self.app.visible_users

    @property
    def get_item_name(self):
        if 'name' in self.data:
            return self.data['name']
        if 'title' in self.data:
            return self.data['title']
        return 'Content'

    @property
    def attachments(self):
        from uploads.models import Upload
        for item in self.data:
            for field in self.app.columns:
                if field["name"] == item and field["type"] == "FileField":
                    upload = Upload.objects.get(uid=self.data[item])
                    return upload.serialized_data
                elif field["name"] == "attachment" and field["type"] == "attachment" and self.data["attachment"]:
                    upload = Upload.objects.filter(uid=self.data["attachment"]).first()
                    if upload:
                        return upload.serialized_data
        return {}

    @property
    def comments(self):
        from generic.models import Comment
        return Comment.for_content(self).order_by('-created')
    
    @property
    def get_actions(self):
     return self.actions if self.actions else self.app.actions

    def get_assigned_user(self, action, user=None):
        from users.serializers import UserSerializer
        if user:
            assigned_user = user["username"]
        else:
            assigned_user = action["assignedUser"]["username"] if action and "assignedUser" in action and action['assignedUser'] else None
        if assigned_user and validate_uuid4(assigned_user) and Profile.objects.filter(uid=assigned_user).exists():
            user = Profile.objects.get(uid=assigned_user).user
            return user
        return {}
    
    def save(self, *args, **kwargs):
        user_keys = ["assignee", "assigned_user", "assignedUser"]
        for key in user_keys:
            if self.action and key in self.action:
                if self.action[key]:
                    self.action["assignedUser"] = self.action[key]
            if self.state and key in self.state:
                if self.state[key]:
                    self.state["assignedUser"] = self.state[key]

        if self.actions and isinstance(self.actions, list):
            for action in self.actions:
                for key in user_keys:
                    if key in action:
                        if action[key]:
                            action["assignedUser"] = action[key]

        super(TableItem, self).save(*args, **kwargs)


    def get_action_data(self, app_actions):
        """
        If there is any update happend in the workflow the instead of updating the table item obj
        we are just find the next action and updated actions. Since if there are 1000's of records
        it might be a good idea to update all the table items. Bit odd but there is no other way
        """
        table_item_actions = self.actions or app_actions
        updated_actions = None
        new_action = app_actions[0] if not self.action else self.action
        existing_actions = [action for action in table_item_actions if action["name"] in [_an["name"] for _an in app_actions]]
        if existing_actions and len(app_actions) != len(table_item_actions):
            for action in existing_actions:
                for i, _action in enumerate(app_actions):
                    if action["name"] == _action["name"]:
                        app_actions[i] = action
            updated_actions = app_actions
            if self.state["state"] != 'New' and self.action and updated_actions:
                old_action_index = [i for i, _an in enumerate(updated_actions) if _an["name"] == self.action["name"]][0]
                try:
                    new_action = updated_actions[old_action_index+1]
                except IndexError:
                    new_action =  updated_actions[old_action_index]

        return new_action, updated_actions if updated_actions else table_item_actions
    

    def auto_generate_comment(self, user):
        """Auto generate comments when users change states"""
        from generic.models import Comment
        text = f'{user.profile.get_full_name} did <b>{self.action["name"]}</b> and marked it as <b>{self.state["state"]}</b>'
        comment = Comment(text=text)
        comment.user = user
        comment.auto_generated = True
        comment.content = self
        comment.network = self.app.network
        comment.save()


class AppTemplate(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, related_name="custom_%(class)s", on_delete=models.CASCADE
    )
    data = models.JSONField(null=True, blank=True)
    public = models.BooleanField(default=False)
    network = models.ForeignKey(Network, null=True, blank=True, on_delete=models.CASCADE)
    description = models.TextField(null=True, blank=True)
    industry = models.CharField(max_length=100, null=True, blank=True)
    department = models.CharField(max_length=100, null=True, blank=True)