from collections.abc import Iterable
import uuid
import ast
from django.db import models
from django.contrib.auth.models import User
from django.template.defaultfilters import slugify
from django.contrib.postgres.fields import ArrayField
from django.db.models.signals import post_save

from manageable_apps.utils import WorkFlow, preprocess_cf_data
from uploads.models import Upload, Video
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
    user = models.ForeignKey(User, related_name="custom_%(class)s", on_delete=models.CASCADE)
    title = models.TextField(blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)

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
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)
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
        self.save_visible_users()
        super(Management, self).save(*args, **kwargs)


class CustomAppManager(models.Manager):
    def create_from_ai(self, user, network, data):
        app_data = preprocess_cf_data(user, network, data)
        return self.create(**app_data)
    

class CustomApp(ManagementBase):
    class Status(CustomEnum):
        DRAFT = 0
        PUBLISHED = 1
        CREATED = 2

    objects = CustomAppManager()

    assignee = models.ForeignKey(
        User,
        null=True,
        blank=True,
        related_name="assigned_apps",
        on_delete=models.SET_NULL,
    )
    title = models.TextField(blank=True, null=True)
    columns = ArrayField(models.JSONField(), null=True, blank=True)
    parent = models.ForeignKey("CustomApp", null=True, blank=True, on_delete=models.CASCADE)
    management = models.ForeignKey("Management", on_delete=models.CASCADE, null=True, blank=True)
    actions = ArrayField(models.JSONField(), null=True, blank=True)
    states = ArrayField(models.JSONField(), null=True, blank=True)
    workflow = models.JSONField(null=True, blank=True)
    channel = models.ForeignKey(Channel, null=True, blank=True, on_delete=models.CASCADE)
    content_privacy = models.JSONField(null=True, blank=True)
    custom_privacy = ArrayField(models.IntegerField(), null=True, blank=True)
    visible_users = ArrayField(models.IntegerField(), null=True, blank=True)
    history = HistoricalRecords()
    icon = models.ForeignKey(
        Upload,
        related_name="app_icon",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    colour = models.CharField(max_length=50, null=True, blank=True)
    form_title = models.CharField(max_length=150, null=True, blank=True)
    status = models.IntegerField(choices=Status.as_user_friendly(), default=Status.CREATED.value)

    attachments = models.ManyToManyField("CustomAppAttachment", related_name="attachments")

    industry = models.ForeignKey(
        "AppTemplateIndustry",
        blank=True,
        null=True,
        related_name="app_industries",
        on_delete=models.SET_NULL,
    )

    version = models.CharField(max_length=100, default="v1", null=True, blank=True)

    def __str__(self):
        return f"APP > {self.title} [{self.network_id}]"

    def save(self, *args, **kwargs):
        from users.serializers import UserSerializer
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
                        if action[key] and len(action[key]) == 36:
                            user = Profile.objects.select_related("user").get(uid=action[key]).user
                            # action["assignedUser"] = {"username": str(user.uid)}
                            # user = Profile.objects.select_related("user").get(uid=action[key]).user
                            action["assignedUser"] = UserSerializer(user, network=self.network, user=self.user).data
                        else:
                            action["assignedUser"] = action[key]
        if self.states and isinstance(self.states, list):
            for state in self.states:
                if "uid" not in state:
                    state["uid"] = str(uuid.uuid4())
                for key in user_keys:
                    if key in state:
                        state["assigned_user"] = state[key]
        self.save_visible_users()
        super(CustomApp, self).save(*args, **kwargs)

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
    def status_label(self):
        return self.Status.to_slug(self.status)

    def get_states(self):
        if not self.states:
            self.states = []
        self.states.insert(
            0,
            {
                "uid": str(uuid.uuid4()),
                "colour": "#ffffff",
                "textColour": "#333333",
                "state": "New",
            },
        )
        return self.states

    def get_actions(self, actions=None):
        from users.serializers import UserSerializer

        if self.actions or actions:
            actions = actions or self.actions
            for action in actions:
                if "assignedUser" in action and isinstance(action["assignedUser"], str):
                    assigned_user = action["assignedUser"]
                    if (
                        assigned_user
                        and validate_uuid4(assigned_user)
                        and Profile.objects.filter(uid=assigned_user).exists()
                    ):
                        user = Profile.objects.select_related("user").get(uid=assigned_user).user
                        action["assignedUser"] = UserSerializer(user, network=self.network, user=self.user).data
        return self.actions

    def update_table_items(self):
        workflow = self.workflow
        table_items = []
        columns = [col["name"] for col in self.columns] if self.columns else []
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

            if table_item.data:
                updated_data = {}
                for k, v in table_item.data.items():
                    if k in columns:
                        updated_data[k] = v
                table_item.data = updated_data

            table_items.append(table_item)

        TableItem.objects.bulk_update(table_items, ["action", "actions", "data"])

    @property
    @cached
    def attachments(self):
        return CustomAppAttachment.objects.filter(app=self)

    @property
    @cached
    def photos(self):
        return Upload.objects.filter(
            id__in=self.attachments.filter(
                type=CustomAppAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).values_list("upload", flat=True)
        )

    @property
    @cached
    def photo_attachments(self):
        return (
            [
                {"image": photo.upload.serialized_data}
                for photo in self.attachments.filter(
                    type=CustomAppAttachment.AttachmentTypes.PHOTO.value,
                    upload__isnull=False,
                ).only("uid", "upload")
            ]
            if self.attachments.filter(
                type=CustomAppAttachment.AttachmentTypes.PHOTO.value, upload__isnull=False
            ).exists()
            else None
        )

    @property
    @cached
    def get_image(self):
        if self.photos.exists():
            return self.photos[0].serialized_data["thumbnails"]["112"]
        elif self.upload:
            return self.upload.serialized_data["thumbnails"]["112"]
        return None

    @property
    @cached
    def url_attachments(self):
        return [
            {"url": i["url"], "preview": i["preview"]}
            for i in self.attachments.filter(
                type=CustomAppAttachment.AttachmentTypes.URL.value, url__isnull=False
            ).values("url", "preview")
        ]

    @property
    @cached
    def doc_attachments(self):
        return (
            [
                self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.DOC.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.DOC.value).exists()
            else None
        )

    @property
    @cached
    def audio_attachments(self):
        return (
            [
                self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.AUDIO.value)
                .select_related("upload")
                .first()
                .upload.serialized_data
            ]
            if self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.AUDIO.value).exists()
            else None
        )

    @property
    @cached
    def video_attachments(self):
        return (
            [
                self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.VIDEO.value)
                .first()
                .video.serialized_data
            ]
            if self.attachments.filter(type=CustomAppAttachment.AttachmentTypes.VIDEO.value).exists()
            else None
        )
    
    @property
    @cached
    def attachment_details(self):
        response = {}
        if not self.attachments.exists():
            return response

        if self.photo_attachments:
            response["gallery"] = self.photo_attachments
        elif self.url_attachments:
            response["url"] = self.url_attachments
        elif self.doc_attachments:
            response["doc"] = self.doc_attachments
        elif self.audio_attachments:
            response["audio"] = self.audio_attachments
        elif self.video_attachments:
            response["video"] = self.video_attachments
        return response

    @property
    def get_template_id(self):
        return self.apptemplate_set.only("uid").first().uid if self.apptemplate_set.only("uid").first() else None

    def create_default_report(self):
        from manageable_apps.models import CFReport

        CFReport.objects.create(
            **{"app": self, "parameter": "duration", "default_filter": "all-time", "default_report": True}
        )
        CFReport.objects.create(
            **{"app": self, "parameter": "count", "operator": 0, "default_filter": "all-time", "default_report": True}
        )

def create_default_report(sender, instance, created, raw, **kwargs):
    if created:
        instance.create_default_report()


post_save.connect(create_default_report, sender=CustomApp, dispatch_uid="create_default_report_post_save")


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
    archive = models.BooleanField(default=False)

    def __str__(self):
        return f"Table Item : APP > {self.app.title} > State : { self.state['state'] if self.state else None}"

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
        if "name" in self.data:
            return self.data["name"]
        if "title" in self.data:
            return self.data["title"]
        return "Content"

    @property
    def attachments(self):
        from uploads.models import Upload

        attachments = {"images": [], "files": []}
        for field_name in self.data:
            for field in self.app.columns:
                if field["name"] == field_name and field["type"] == "attachment" and self.data[field_name]:
                    response = self.data[field_name]
                    if isinstance(response, str):
                        response = ast.literal_eval(response)

                    if "images" in response:
                        for _uid in response["images"]:
                            upload = Upload.objects.filter(uid=_uid).first()
                            if upload:
                                if field["attachmentType"] == "documents":
                                    field["attachmentType"] = "files"
                                attachments[field["attachmentType"]].append(upload.serialized_data)
                    elif "uid" in response and Upload.objects.filter(uid=response["uid"]).exists():
                        upload = Upload.objects.get(uid=response["uid"])
                        if field["attachmentType"] == "documents":
                            field["attachmentType"] = "files"
                        attachments[field["attachmentType"]].append(upload.serialized_data)
        return attachments if any([attachment for attachment in attachments if attachment]) else None

    @property
    def comments(self):
        from generic.models import Comment

        return Comment.for_content(self).order_by("-created")

    @property
    def get_actions(self):
        return self.actions if self.actions else self.app.actions

    def get_assigned_user(self, action, user=None):
        from users.serializers import UserSerializer

        if user:
            assigned_user = user["username"]
        else:
            assigned_user = (
                action["assignedUser"]["username"]
                if action and "assignedUser" in action and action["assignedUser"]
                else None
            )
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
        Update the table items
        """
        app_actions = app_actions or []
        table_item_actions = self.actions or app_actions

        updated_actions = None
        new_action = app_actions[0] if not self.action else self.action
        existing_actions = [
            action for action in table_item_actions if action["name"] in [_an["name"] for _an in app_actions]
        ]
        if existing_actions and len(app_actions) != len(table_item_actions):
            for action in existing_actions:
                for i, _action in enumerate(app_actions):
                    if action["name"] == _action["name"]:
                        app_actions[i] = action
            updated_actions = app_actions
            if self.state["state"] != "New" and self.action and updated_actions:
                try:
                    old_action_index = [
                        i for i, _an in enumerate(updated_actions) if _an["name"] == self.action["name"]
                    ][0]
                    try:
                        new_action = updated_actions[old_action_index + 1]
                    except IndexError:
                        new_action = updated_actions[old_action_index]
                except IndexError:
                    pass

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

    def save_ai_comment(self, user, comment):
        """Auto generate comments when users change states"""
        from generic.models import Comment

        text = comment
        comment = Comment(text=text)
        comment.user = user
        comment.auto_generated = True
        comment.content = self
        comment.network = self.app.network
        comment.save()



class AppTemplateDepartment(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)


class AppTemplateIndustry(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)


class AppTemplate(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="custom_%(class)s", on_delete=models.CASCADE)

    columns = ArrayField(models.JSONField(), null=True, blank=True)

    parent = models.ForeignKey("CustomApp", null=True, blank=True, on_delete=models.SET_NULL)
    actions = ArrayField(models.JSONField(), null=True, blank=True)
    states = ArrayField(models.JSONField(), null=True, blank=True)
    workflow = models.JSONField(null=True, blank=True)
    # icon = models.CharField(max_length=50, null=True, blank=True)
    icon = models.ForeignKey(
        Upload,
        related_name="template_icon",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    colour = models.CharField(max_length=50, null=True, blank=True)
    form_title = models.CharField(max_length=150, null=True, blank=True)

    network = models.ForeignKey(Network, null=True, blank=True, on_delete=models.CASCADE)

    public = models.BooleanField(default=False)
    title = models.CharField(max_length=255, null=True, blank=True)
    description = models.TextField(null=True, blank=True)
    industry = models.ForeignKey(
        AppTemplateIndustry,
        blank=True,
        null=True,
        related_name="template_industries",
        on_delete=models.SET_NULL,
    )
    department = models.ForeignKey(
        AppTemplateDepartment,
        blank=True,
        null=True,
        related_name="template_departments",
        on_delete=models.SET_NULL,
    )
    share_url = models.URLField(max_length=255, blank=True, null=True)

    workflow_view_img = models.ForeignKey(
        Upload,
        blank=True,
        null=True,
        related_name="work_flow_image",
        on_delete=models.SET_NULL,
    )
    list_view_img = models.ForeignKey(
        Upload,
        blank=True,
        null=True,
        related_name="list_view_image",
        on_delete=models.SET_NULL,
    )
    board_view_img = models.ForeignKey(
        Upload,
        blank=True,
        null=True,
        related_name="board_view_img",
        on_delete=models.SET_NULL,
    )

    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    version = models.CharField(max_length=100, default="v1", null=True, blank=True)

    reports = ArrayField(models.JSONField(), null=True, blank=True)

    def __str__(self):

        return f"{self.title} [{self.network_id}]"

    @property
    def get_template_details(self) -> tuple:
        """
        Update the UIDs to avoid duplicate
        """
        columns = []
        actions = []
        states = []

        uid_mapper = {}

        if self.columns:
            for col in self.columns:
                if "uid" in col:
                    col["uid"] = str(uuid.uuid4())
                columns.append(col)

        if self.actions:
            for action in self.actions:
                if "uid" in action:
                    action["uid"] = str(uuid.uuid4())
                if action["fields"]:
                    for field in action["fields"]:
                        if "uid" in field:
                            _uid = str(uuid.uuid4())
                            uid_mapper[field["uid"]] = _uid
                            field["uid"] = _uid
                actions.append(action)

        if self.states:

            for state in self.states:
                if "uid" in state:
                    _uid = str(uuid.uuid4())
                    uid_mapper[state["uid"]] = _uid
                    state["uid"] = _uid
                states.append(state)

        operators = {}
        for key, value in self.workflow["operators"].items():
            state = value["properties"]["state"]
            state["uid"] = uid_mapper.get(state["uid"], state["uid"])
            value["properties"]["state"] = state
            fields = value["properties"]["fields"] or []
            for field in fields:
                try:
                    field["uid"] = uid_mapper.get(field["uid"], field["uid"])
                except KeyError:
                    _uid = str(uuid.uuid4())
                    field["uid"] = _uid

            value["properties"]["fields"] = fields
            operators[key] = value

        self.workflow["operators"] = operators

        return (
            actions,
            states,
            self.workflow,
            columns,
            self.icon,
            self.colour,
            self.form_title,
            self.industry,
            self.version,
            self.reports,
        )


class CustomAppAttachment(models.Model):
    """Holds extra information about the relationship between an CustomApp and its
    attachments.
    """

    class AttachmentTypes(CustomEnum):
        PHOTO = 0
        URL = 1
        DOC = 2
        VIDEO = 3
        AUDIO = 4
        PDF = 5

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    app = models.ForeignKey(CustomApp, on_delete=models.CASCADE)
    type = models.IntegerField(default=AttachmentTypes.PHOTO, choices=AttachmentTypes.as_user_friendly())
    upload = models.ForeignKey(Upload, null=True, blank=True, on_delete=models.CASCADE)
    url = models.URLField(null=True, blank=True, max_length=500)
    preview = models.JSONField(null=True, blank=True)
    video = models.ForeignKey(
        Video,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )  # Used for video posts
    
    def __str__(self):
        return self.app.title if self.app.title else None


class CFReport(models.Model):
    """Custom CF reports"""

    class ChartType(CustomEnum):
        BAR = 0
        COLUMN = 1
        LINE = 2
        PIE = 3

    class OperatorType(CustomEnum):
        SUM = 0
        AVG = 1
        MIN = 2
        MAX = 3

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=500, blank=True)
    parameter = models.CharField(max_length=150)
    operator = models.IntegerField(default=OperatorType.AVG.value, choices=OperatorType.as_user_friendly())
    chart_type = models.IntegerField(default=ChartType.COLUMN.value, choices=ChartType.as_user_friendly())
    default_filter = models.CharField(max_length=50, default="all")
    app = models.ForeignKey(CustomApp, on_delete=models.CASCADE)
    default_report = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Report of {self.app} : {self.title}"

    def save(self, *args, **kwargs):
        if not self.title:
            self.title = (
                f"{dict(CFReport.OperatorType.as_user_friendly())[self.operator].lower()} {self.parameter}".title()
            )
        return super().save(*args, **kwargs)


class AiSource(models.Model):
    """AI Source model for storing user's AI sources"""
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    state_uid = models.CharField(max_length=255, blank=True, null=True)
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True, null=True)
    user = models.ForeignKey(User, related_name="ai_sources", on_delete=models.CASCADE)
    app = models.ForeignKey(
        CustomApp,
        related_name="ai_sources",
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )
    mapped_field = models.CharField(max_length=255, blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.user.username}"

    class Meta:
        ordering = ['-created']
