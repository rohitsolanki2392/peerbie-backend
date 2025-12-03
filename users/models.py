# import pytz
import json
import uuid
import re
import requests
from datetime import datetime, timedelta, date
from functools import reduce
from enum import Enum

import pytz
from googleapiclient import model

import stripe
from django.db import models
from django.db.models import QuerySet, Q
from stripe.error import InvalidRequestError

from django.db.models.signals import post_delete, post_save
from django.utils.translation import ugettext as _
from django.contrib.postgres.fields import ArrayField

from django.contrib.auth.models import User, Group
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.gis.db import models as gismodels
from django.conf import settings
from utils.cache.mixins import CacheableMixin
from utils.datastructures import SortedDict
from utils.datastructures import CustomEnum
from utils.cache.utils import cached
from uploads.models import Upload
from geo.models import City, Address, Locale


# Constants
USERS_GROUP_NAME = "Users"


def get_user_full_name(user):
    full_name = user.get_full_name() or user.username
    if full_name == user.username:
        full_name = full_name.replace(full_name[:8], "*" * 8)
    return full_name


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class ContactInformationQueryset(QuerySet):
    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        contact_ct = ContentType.objects.get_for_model(ContactInformation)

        return self.extra(
            select=SortedDict(
                [
                    (
                        "rel_welcome",
                        "select uid from generic_welcome where \
                            generic_welcome.content_uid=users_contactinformation.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1",
                    )
                ]
            ),
            select_params=(contact_ct.pk, user.pk),
        )


class ContactInformation(models.Model):
    objects = BaseManager.from_queryset(ContactInformationQueryset)()

    class Sources(CustomEnum):
        Phone = 0
        Facebook = 1
        Google_plus = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.PositiveSmallIntegerField(choices=Sources.as_user_friendly(), default=0)
    first_name = models.CharField(max_length=50, null=True, blank=True)
    imported_users = models.ManyToManyField(User)
    last_name = models.CharField(max_length=50, null=True, blank=True)
    phone1 = models.CharField(max_length=20, null=True, blank=True)
    phone2 = models.CharField(max_length=20, null=True, blank=True)
    mobile = models.CharField(max_length=20, null=True, blank=True)
    pobox = models.CharField(max_length=20, null=True, blank=True)
    email = models.EmailField(blank=True, null=True)
    work_phone = models.CharField(max_length=20, blank=True, null=True)
    work_email = models.EmailField(blank=True, null=True)
    tags = models.ManyToManyField("Tag", blank=True)
    user = models.OneToOneField(User, related_name="contacts", null=True, on_delete=models.CASCADE)

    class Meta:
        verbose_name_plural = "Contact Information"

    def __str__(self):
        return "%s - %s" % (self.first_name, self.last_name)


class UserAddress(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    current = models.BooleanField(default=True)
    address = models.ForeignKey(
        Address,
        related_name="user_address",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    class Meta:
        # db_table = 'users_address'
        verbose_name_plural = "User addresses"

    def __str__(self):
        return str(self.uid)


class Work(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="work_user", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    title = models.CharField(max_length=50, null=True, blank=True)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    department = models.ForeignKey("network_settings.Department", null=True, blank=True, on_delete=models.CASCADE)
    current = models.BooleanField(default=True)
    employee_id = models.CharField(max_length=50, null=True, blank=True)
    location = models.ForeignKey(City, related_name="user_work", null=True, blank=True, on_delete=models.SET_NULL)
    field_of_expertise = models.CharField(max_length=250, null=True, blank=True)
    class_name = models.CharField(max_length=250, null=True, blank=True)
    company = models.CharField(max_length=250, null=True, blank=True)
    industry = models.CharField(max_length=250, null=True, blank=True)

    @property
    def department_name(self):
        return self.department.name if self.department else None

    @property
    @cached
    def location_name(self):
        return self.location.name if self.location else None

    def __str__(self):
        return "%s" % self.name

    class Meta:
        verbose_name_plural = "Work"


class Education(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        related_name="education_user",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50, null=True, blank=True)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    department = models.ForeignKey("network_settings.Department", null=True, blank=True, on_delete=models.SET_NULL)
    current = models.BooleanField(default=True)
    student_id = models.CharField(max_length=50, null=True, blank=True)
    high_school_name = models.CharField(max_length=250, null=True, blank=True)

    @property
    def department_name(self):
        return self.department.name if self.department else None

    def __str__(self):
        return "%s" % self.name


class Family(models.Model):
    class Genders(CustomEnum):
        MALE = "m"
        FEMALE = "f"

    class Relationships(CustomEnum):
        BROTHER = "brother"
        SISTER = "sister"
        FATHER = "father"
        MOTHER = "mother"
        SON = "son"
        DAUGHTER = "daughter"
        COUSIN = "cousin"
        NEPHEW = "nephew"
        NIECE = "niece"
        AUNT = "aunt"
        UNCLE = "uncle"
        GRANDFATHER = "grandfather"
        GRANDMOTHER = "grandmother"
        GRANDSON = "grandson"
        GRANDDAUGHTER = "granddaughter"
        OTHER_RELATIVE = "other_relative"

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="family_user", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    dob = models.DateTimeField(null=True, blank=True)
    relationship = models.CharField(max_length=50, null=True, blank=True, choices=Relationships.as_user_friendly())
    gender = models.CharField(
        max_length=1,
        blank=True,
        choices=Genders.as_user_friendly(),
        default=Genders.MALE,
    )

    def __str__(self):
        return "%s" % self.name

    class Meta:
        verbose_name_plural = "Families"


class Club(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, related_name="club_user", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    joined = models.DateTimeField(null=True, blank=True)
    level = models.CharField(max_length=30, null=True, blank=True)
    club_id = models.CharField(max_length=50, null=True, blank=True)

    def __str__(self):
        return "%s" % self.name


class ActivityLog(models.Model, CacheableMixin):
    class ActivityType(CustomEnum):
        OPEN = 0
        IN_PROGRESS = 1
        PAUSED = 2
        CLOSED = 3
        DONE = 4
        UNDONE = 5
        START_DAY = 6
        END_DAY = 7
        STATUS_CHANGED = 8

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    activity_type = models.IntegerField(choices=ActivityType.as_user_friendly())
    member = models.ForeignKey("networks.Member", on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    todo = models.ForeignKey("issues.ToDo", null=True, blank=True, on_delete=models.CASCADE)
    created = models.DateTimeField(auto_now_add=True)
    tasks_uids = ArrayField(models.CharField(max_length=50), null=True, blank=True)
    text = models.TextField(null=True, blank=True)

    @classmethod
    def create(cls, member, tasks, type_slug, text):
        from issues.models import ToDo

        log = cls()
        log.member = member
        log.network = member.network
        log.tasks_uids = tasks
        log.text = text
        log.activity_type = cls.ActivityType.from_slug(type_slug)
        if log.activity_type == cls.ActivityType.END_DAY.value:
            queryset = ToDo.objects.filter(
                network=member.network,
                status=ToDo.Status.CLOSED.value,
                closed_date__date=date.today(),
            ).filter(Q(user=member.user) | Q(assignee=member.user)).exclude(
                ~Q(assignee=member.user) & Q(assignee__isnull=False)
            ) | ToDo.objects.filter(
                uid__in=log.tasks_uids
            )
            for todo in queryset:
                if str(todo.uid) not in log.tasks_uids:
                    log.tasks_uids.append(str(todo.uid))
        log.save()

    @property
    @cached
    def todos(self):
        from issues.models import ToDo

        return ToDo.all_objects.filter(uid__in=self.tasks_uids)

    @property
    @cached
    def end_day_properties(self):
        if self.activity_type == 7:
            if self.text and len(self.text.split("--")) == 3:
                return dict(zip(["text", "textWorked", "textDuration"], self.text.split("--")))
        return None

    @property
    @cached
    def label(self):
        if self.activity_type == 0:
            return "Task Opened"
        elif self.activity_type == 1:
            return "Task Started"
        elif self.activity_type == 2:
            return "Task Paused"
        elif self.activity_type == 3:
            return "Task Completion"
        elif self.activity_type == 4:
            return "Task Done"
        elif self.activity_type == 5:
            return "Task Undone"
        elif self.activity_type == 6:
            return "Start Day"
        elif self.activity_type == 7:
            return "End Day"
        elif self.activity_type == 8:
            return "Status Changed"
        return ""

    @property
    def workday_duration(self):
        total_time = 0
        if self.end_day_properties:
            text_worked = re.findall(r"(\d+.\d+)", self.end_day_properties["textWorked"])
            total_time = text_worked[0] if text_worked else 0
        return total_time


class AIAgentType(models.Model):

    name = models.CharField(max_length=75)
    slug = models.SlugField(max_length=75, unique=True)
    description = models.TextField(max_length=500, null=True, blank=True)

    def __str__(self):
        return self.slug

    class Meta:
        verbose_name_plural = "Agent Type"

    @property
    def summarized(self):
        summary = {"slug": self.slug}
        return summary
    

class AIAgentConfiguration(models.Model):
    # add agent configuration
    agent_type = models.ForeignKey(AIAgentType, related_name="ai_agent_configurations", on_delete=models.CASCADE)

    # Agent studio configurations
    api_key = models.TextField(null=True, blank=True)
    api_url = models.TextField(null=True, blank=True)
    fields_required = models.TextField(null=True, blank=True)

    # Integrations
    google_required = models.BooleanField(default=False)
    microsoft_required = models.BooleanField(default=False)
    facebook_required = models.BooleanField(default=False)
    instagram_required = models.BooleanField(default=False)
    linkedin_required = models.BooleanField(default=False)
    x_required = models.BooleanField(default=False)

    # Scopes that are required for each integration
    google_scopes = models.TextField(null=True, blank=True)
    microsoft_scopes = models.TextField(null=True, blank=True)
    facebook_scopes = models.TextField(null=True, blank=True)
    instagram_scopes = models.TextField(null=True, blank=True)
    linkedin_scopes = models.TextField(null=True, blank=True)
    x_scopes = models.TextField(null=True, blank=True)

    # Configurations that is required to show modals in frontend
    ai_instruction_required = models.BooleanField(default=False)
    connection_required = models.BooleanField(default=False)
    workflow_agent = models.BooleanField(default=False)

    modified = models.DateTimeField(auto_now=True)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.agent_type.name}"

    class Meta:
        verbose_name_plural = "AI Agent Configurations"
        


class Profile(models.Model, CacheableMixin):
    """The profile for a user as a consumer."""

    class Genders(CustomEnum):
        MALE = "m"
        FEMALE = "f"

    class Sources(CustomEnum):
        PEERBIE = 0
        PARTNERSTACK = 1
        APPSUMO = 2
        EXTERNAL = 3
        F26 = 4
        CES = 5

    def get_default_language():
        return Locale.objects.get(lcid="en-us")

    class ActivityEmailStatuses(CustomEnum):
        """Fields to store the users' in activity email last sent."""

        NO_NETWORK = "no_network"  # a) Signed up. b) Today.  c) Network NOT selected
        NO_ZOOM = "no_zoom"  # Zoom account NOT connected
        NO_MEMBERS = "no_members"  # a) joined a network b) ONLY himself in the network
        NOT_ACTIVE = "not_active"  # a) has a network b) have not been ACTIVE last 3 days
        NO_ = "no_"  #
        NO_ISSUES = "no_issues"  # a) has a network b) has NOT created a single issue at all
        NO_TODO = "no_todo"  # a) has a network  b) Has NOT created a single To-DO at all
        N0_TODO_CREATED = "no_todo_created"  # no todo created in a networ

        NO_INVITE = "no_invite"  # no invites on 4 th day

        @classmethod
        def as_choices(cls):
            return tuple((i.name, i.value) for i in cls)
        

    # class AIAgentTypes(CustomEnum):
    #     """Fields to store the ai agent type."""

    #     SOCIAL_MEDIA_AGENT = "social_media_agent"  
    #     SALES_DEMO_AGENT = "sales_demo_agent"  
    #     MARKETING_AGENT = "marketing_agent"  

    #     @classmethod
    #     def as_choices(cls):
    #         return tuple((i.name, i.value) for i in cls)
        

    uid = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    gender = models.CharField(max_length=1, blank=True, choices=Genders.as_user_friendly(), default="-")
    dob = models.DateField(blank=True, null=True)
    contact = models.ForeignKey(
        "ContactInformation",
        null=True,
        on_delete=models.SET_NULL,
        related_name="user_contact",
    )
    images = models.ManyToManyField(Upload, blank=True)
    image = models.ForeignKey(
        Upload,
        null=True,
        blank=True,
        related_name="profile_image",
        on_delete=models.SET_NULL,
    )
    city = models.ForeignKey(City, related_name="users", null=True, on_delete=models.SET_NULL)

    # tags = TaggableManager(blank=True)

    user_platform = models.CharField(
        max_length=15,
        blank=True,
        choices=(
            ("WEB", "WEB"),
            ("IPHONE", "IPHONE"),
            ("ANDROID", "ANDROID"),
            ("EXTERNAL", "EXTERNAL"),
            ("WEB-AND", "WEB-AND"),
            ("WEB-IPHONE", "WEB-IPHONE"),
            ("BULK", "BULK"),
            ("MOBILE-WEB", "MOBILE-WEB"),
        ),
        default="",
    )
    modified = models.DateTimeField(auto_now=True)
    startup_type = models.ForeignKey(
        ContentType,
        blank=True,
        null=True,
        related_name="starttype",
        on_delete=models.SET_NULL,
    )
    startup_uid = models.CharField(max_length=32, null=True, blank=True)
    startup = GenericForeignKey("startup_type", "startup_uid")
    language = models.ForeignKey(
        "geo.Locale",
        related_name="languages",
        blank=True,
        null=True,
        default=get_default_language,
        on_delete=models.SET_NULL,
    )
    country = models.ForeignKey(
        "geo.Country",
        related_name="user_country",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    availability_status = models.TextField(null=True, blank=True)
    last_seen = models.DateTimeField(blank=True, null=True)
    posts_last_seen = models.DateTimeField(blank=True, null=True)
    point = gismodels.PointField(null=True, blank=True)
    current_location = models.ForeignKey(
        "users.UserAddress",
        related_name="user_current_address",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    hometown_location = models.ForeignKey(
        "users.UserAddress",
        related_name="user_home_location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    zoom_token = models.JSONField(null=True, blank=True)
    zoom_user_id = models.CharField(max_length=650, null=True, blank=True)
    zoom_acc_id = models.CharField(max_length=650, null=True, blank=True)
    last_sent_activity_mail = models.CharField(
        max_length=100,
        blank=True,
        choices=ActivityEmailStatuses.as_user_friendly(),
        default="-",
    )
    unsubscribe_mails = models.BooleanField(default=False)
    stripe_customer_id = models.CharField(max_length=240, null=True, blank=True)
    stripe_payments_dump = models.TextField(blank=True, null=True)
    stripe_account_dump = models.TextField(blank=True, null=True)
    timezone = models.CharField(max_length=30, null=True, blank=True)
    notifications_last_seen = models.DateTimeField(blank=True, null=True)
    email_verified = models.BooleanField(default=True)

    # AD user provisioning
    azure_ad_user_id = models.TextField(blank=True, null=True)
    scim_id = models.CharField(
        _("SCIM ID"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        unique=True,
        help_text=_("A unique identifier for a SCIM resource as defined by the service provider."),
    )
    scim_external_id = models.CharField(
        _("SCIM External ID"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        db_index=True,
        help_text=_("A string that is an identifier for the resource as defined by the provisioning client."),
    )

    scim_username = models.CharField(
        _("SCIM Username"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        db_index=True,
        help_text=_("A service provider's unique identifier for the user"),
    )
    source = models.IntegerField(default=0, choices=Sources.as_user_friendly())

    # Used to store albato informations
    integration_data = models.JSONField(null=True, blank=True)
    cover_image = models.ForeignKey(
        Upload,
        null=True,
        blank=True,
        related_name="profile_cover_image",
        on_delete=models.SET_NULL,
    )

    is_ai_agent = models.BooleanField(default=False, help_text=_("Is this user an AI agent?"))
    # agent_type = models.CharField(
    #     max_length=100,
    #     blank=True,
    #     choices=AIAgentTypes.as_user_friendly(),
    #     default="",
    #     help_text=_("Type of AI agent"),
    # )
    ai_agent_config = models.ForeignKey(
        AIAgentConfiguration,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,        
    )

    # def __str__(self):
    #     return "Profile for: %s" % self.user.username

    # @models.permalink
    # def get_api_uri(self):
    #     return ('users-detail', (), {'username': self.user.username})

    # #
    # # Relations
    # #
    # @property
    # def comments(self):
    #     from generic.models import Comment
    #     return Comment.for_user(self.user)

    @property
    def promo_conditions_in_order(self):
        """Get order of promo emails."""
        return [
            self.ActivityEmailStatuses.NO_NETWORK.value,
            self.ActivityEmailStatuses.NO_ZOOM.value,
            self.ActivityEmailStatuses.NO_MEMBERS.value,
            self.ActivityEmailStatuses.NOT_ACTIVE.value,
            self.ActivityEmailStatuses.NO_.value,
            self.ActivityEmailStatuses.NO_ISSUES.value,
            self.ActivityEmailStatuses.NO_TODO.value,
            self.ActivityEmailStatuses.N0_TODO_CREATED.value,
            self.ActivityEmailStatuses.NO_INVITE.value,
        ]

    def send_promotion_email(self, email_condition: int, circulate=False):
        """Send Promo emails."""
        if self.unsubscribe_mails:
            return
        if not self.country:
            return

        # if self.country.code != 'TR':
        #     return
        mail_subjects = [
            "Şimdi Ağa Bağlanın!",
            "Şimdi hesabını bağla!",
            "Arkadaşlarınızı Davet Edin",
            "Yeniden Giriş Yapın",
            "Yeniden Giriş Yapın",
            "Şimdi hata yonetimini deneyimle",
            "Şimdi yapılacaklar listesi oluşturma!",
        ]

        index = email_condition
        self.last_sent_activity_mail = self.promo_conditions_in_order[index]
        self.save()
        email = self.user.email
        from users.tasks import send_no_activity_email

        send_no_activity_email(
            content={
                "subject": mail_subjects[index],
                "email": email,
                "template": "email/promo_{0}.html".format(index + 1),
            },
            index=index,
            email=email,
        )

    def selected_promo_already_sent(self, index):
        try:
            curr_index = self.promo_conditions_in_order.index(self.last_sent_activity_mail)
        except ValueError:
            curr_index = -1
        return curr_index >= index

    @property
    def comments_filtered(self):
        from generic.models import Comment
        from django.contrib.contenttypes.models import ContentType
        from posts.models import Post

        content_type = ContentType.objects.get_for_model(Post)
        return Comment.for_user(self.user).filter(content_type=content_type)

    @property
    def get_full_name(self):
        full_name = self.user.get_full_name() or self.user.username
        if full_name == self.user.username:
            full_name = full_name.replace(full_name[:8], "*" * 8)
        return full_name

    @property
    def get_default_locale(self):
        locale = "en"
        try:
            locale = self.country.default_locale.code
        except:
            pass
        return locale

    @property
    def follows(self):
        from generic.models import Follow

        return Follow.for_user(self.user)

    @property
    def flags(self):
        from generic.models import Flag

        return Flag.for_user(self.user)

    @property
    def purchases(self):
        from generic.models import Purchase

        return Purchase.for_user(self.user)

    @property
    def active_event_rsvps(self):
        from generic.models import RSVP
        from posts.models import Post

        return RSVP.objects.filter(user=self.user).filter(
            content_uid__in=Post.objects.filter(state=Post.States.ACTIVE.value)
        )

    @property
    def availability_status_choices(self):
        # Define Available status choices for both membership and user profile here.
        return [
            _("Available"),
            _("Not Available"),
            _("Do not contact me"),
            _("Urgent matters only"),
            _("Custom"),
        ]

    @property
    def active_post_count(self):
        "Active posts created by the user"
        from posts.models import Post

        return self.user.posts.filter(state=Post.States.ACTIVE.value).count()

    @property
    def get_membership_count(self):
        """Return all membership count"""
        from networks.models import Network, Member

        return (
            Member.objects.filter(network__state=Network.States.Active.value, user=self.user)
            .filter(Q(expires__gte=datetime.utcnow()) | Q(expires__isnull=True))
            .count()
        )

    def get_content_account_inappnotifications(self, network=None):
        from posts.models import Post
        from generic.models import Comment
        from networks.models import Member, ChannelMember
        from relationships.models import Relationship
        from notifications.models import InAppNotifications, InAppNotificationType

        if network:
            posts_uids = self.user.posts.filter(network_id=network).values_list("uid", flat=True)
            comments = Comment.objects.filter(network_id=network).filter(
                Q(mentioned_users=self.user) | Q(parent__user=self.user)
            )
            comment_uids = comments.values_list("uid", flat=True)
            member_uids = self.user.network_member.all().values_list("uid", flat=True)
            channel_member_uids = ChannelMember.objects.filter(
                member__user=self.user, channel__network_id=network
            ).values_list("uid", flat=True)
        else:
            posts_uids = self.user.posts.all().values_list("uid", flat=True)
            comments = Comment.objects.filter(mentioned_users=self.user) | Comment.objects.filter(
                parent__user=self.user
            )
            comment_uids = comments.values_list("uid", flat=True)
            member_uids = self.user.network_member.all().values_list("uid", flat=True)

            channel_member_uids = ChannelMember.objects.filter(member__user=self.user).values_list("uid", flat=True)

        relationships_uids = Relationship.objects.filter(to_user=self.user).values_list("uid", flat=True)
        queryset = (
            InAppNotifications.objects.filter(created__gte=datetime.now() - timedelta(days=30))
            .filter(inappnotification_type__type=InAppNotificationType.Types.ACCOUNT.value)
            .filter(
                Q(
                    content_type=ContentType.objects.get_for_model(Post),
                    content_uid__in=posts_uids,
                )
                | Q(
                    content_type=ContentType.objects.get_for_model(Comment),
                    content_uid__in=comment_uids,
                )
                | Q(
                    content_type=ContentType.objects.get_for_model(Member),
                    content_uid__in=member_uids,
                )
                | Q(
                    content_type=ContentType.objects.get_for_model(ChannelMember),
                    content_uid__in=channel_member_uids,
                )
                | Q(
                    content_type=ContentType.objects.get_for_model(Relationship),
                    content_uid__in=relationships_uids,
                )
            )
        )
        if network:
            queryset = queryset.filter(network=network)

        return queryset

    def get_stripe_customer_id(self):
        if not self.stripe_customer_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            if self.user.email:
                customer = stripe.Customer.create(email=self.user.email)
                self.stripe_customer_id = customer.id
                self.save()
            else:
                email = "{0}_test@peerbie.com".format(self.user.username)
                if "@" in self.user.username:
                    email = self.user.username
                customer = stripe.Customer.create(email=email)
                self.stripe_customer_id = customer.id
                self.save()
        return self.stripe_customer_id

    def get_stripe_account(self, use_cached=False):
        stripe.api_key = settings.STRIPE_SECRET_KEY
        if use_cached and self.stripe_account_dump:
            try:
                return json.loads(self.stripe_account_dump)
            except json.JSONDecodeError:
                pass
            except TypeError:
                pass
        user_data = stripe.Customer.retrieve(id=self.get_stripe_customer_id())
        self.stripe_account_dump = json.dumps(user_data)
        self.save()
        return user_data

    def get_stripe_payment_method(self, payment_method_id=None, update=True):
        if payment_method_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            return stripe.PaymentMethod.retrieve(payment_method_id)
        if not update and self.stripe_payments_dump:
            try:
                return json.loads(self.stripe_payments_dump)
            except json.JSONDecodeError:
                pass
            except TypeError:
                pass
        if self.stripe_customer_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            cards = stripe.PaymentMethod.list(customer=self.stripe_customer_id, type="card")
            try:
                card = cards.get("data")[0]
                self.stripe_payments_dump = json.dumps(card)
                self.save()
                return card
            except Exception:
                return {}
        return {}

    def update_stripe_payment(self, payment_method_id):
        if not self.stripe_customer_id:
            res = self.get_stripe_account()
        if self.stripe_customer_id:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            # Attach the payment method to the customer
            try:
                stripe.PaymentMethod.attach(
                    payment_method_id,
                    customer=self.stripe_customer_id,
                )
                # Set the default payment method on the customer
                stripe.Customer.modify(
                    self.stripe_customer_id,
                    invoice_settings={
                        "default_payment_method": payment_method_id,
                    },
                )
                return True, ""
            except InvalidRequestError as e:
                return False, e
        return False, ""

    def parse_stripe_data(self, response=None, use_cached=False):
        response_data = {}
        valid_data = ["name", "email", "phone", "address", "shipping"]
        if not response and self.stripe_customer_id:
            response = self.get_stripe_account(use_cached=use_cached)
        if response:
            response_data = {"id": response.get("id")}
            for key in valid_data:
                response_data[key] = response.get(key)
        return response_data

    def update_stripe_data(self, post_data):
        valid_data = ["name", "email", "phone", "address", "shipping"]
        customer_id = self.get_stripe_customer_id()
        try:
            data = {}
            for key in post_data.keys():
                if key in valid_data:
                    data[key] = post_data.get(key)

            response = stripe.Customer.modify(customer_id, **data)
            return self.parse_stripe_data(response)

        except InvalidRequestError:
            sample = {
                "email": "email",
                "name": "name",
                "phone": "phone",
                "address": {
                    "city": "city",
                    "country": "Two-letter country code (ISO 3166-1 alpha-2)",
                    "line1": "line1",
                    "line2": "line2",
                    "postal_code": "postal_code",
                    "state": "state",
                },
                "shipping": {"address": {}},
            }
            return {"error": "Invalid Data", "sample": sample}

    def localized_time(self, date_time=None):
        """Get current time in users timezone"""
        date_time = date_time or datetime.now()
        if self.timezone:
            timezone = pytz.timezone(self.timezone)
            return date_time.astimezone(timezone)
        return date_time

    @property
    def get_short_name(self):
        short = ""
        if self.user.first_name:
            short += self.user.first_name[0]
        if self.user.last_name:
            short += self.user.last_name[0]
        return short or self.user.user_name[-2:]


class Tag(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    label = models.CharField(max_length=100)

    def __str__(self):
        return "%s - %s" % (self.user, self.label)

    class Meta:
        unique_together = ("label", "user")


class DailyLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", null=True, blank=True, on_delete=models.CASCADE)
    log_type = models.CharField(max_length=100)
    date = models.DateField()
    send = models.BooleanField(default=False)


class NetworkLeave(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", on_delete=models.CASCADE)
    left = models.DateTimeField(blank=True, null=True)
    joined = models.DateTimeField(blank=True, null=True)
    username = models.CharField(null=True, blank=True, max_length=50)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return "%s left at %s" % (self.user, self.left)


class PasswordResetToken(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    token = models.CharField(max_length=256)


class IdentityProvider(models.Model):
    class Providers(CustomEnum):
        GOOGLE = "google"
        AZURE_AD = "azure"

    provider = models.CharField(max_length=50, blank=True, choices=Providers.as_user_friendly(), default="-")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", on_delete=models.CASCADE)
    token_info = models.JSONField(null=True, blank=True)
    delta_link = models.TextField(null=True, blank=True)
    config = models.JSONField(null=True, blank=True)
    last_sync = models.DateTimeField(null=True, blank=True)
    in_progress = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return "SP: %s User: %s Network: %s" % (self.provider, self.user, self.network)


class PartnerStackProfile(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField()
    first_name = models.CharField(null=True, blank=True, max_length=256)
    last_name = models.CharField(null=True, blank=True, max_length=256)


class SCIMGroup(models.Model):
    scim_id = models.CharField(
        _("SCIM ID"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        unique=True,
        help_text=_("A unique identifier for a SCIM resource as defined by the service provider."),
    )
    scim_external_id = models.CharField(
        _("SCIM External ID"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        db_index=True,
        help_text=_("A string that is an identifier for the resource as defined by the provisioning client."),
    )

    scim_display_name = models.CharField(
        _("SCIM Display Name"),
        max_length=254,
        null=True,
        blank=True,
        default=None,
        db_index=True,
        help_text=_("A human-readable name for the Group."),
    )
    modified = models.DateTimeField(auto_now=True)

    scim_group = models.OneToOneField(Group, on_delete=models.CASCADE)

    def set_scim_id(self, is_new):
        if is_new:
            self.__class__.objects.filter(id=self.id).update(scim_id=self.id)
            self.scim_id = str(self.id)

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        is_new = self.id is None
        self.set_scim_id(is_new)


class ZapierSubscription(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    url = models.TextField(verbose_name="Zap webhook url")
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey("networks.Network", on_delete=models.CASCADE, null=True, blank=True)
    channel = models.ForeignKey("networks.Channel", on_delete=models.CASCADE, null=True, blank=True)
    todolist = models.ForeignKey("folders.Folder", on_delete=models.CASCADE, null=True, blank=True)
    product = models.ForeignKey("issues.Product", on_delete=models.CASCADE, null=True, blank=True)
    last_update = models.DateTimeField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    modified = models.DateTimeField(auto_now=True)
    type = models.CharField(max_length=10, null=True, blank=True)

    @staticmethod
    def fetch_push_to_zapier(instance, data):
        """
        ToDo -- check todolist, channel, network
        Issue -- check channel, product, network
        Customer -- check network, channel
        Post/Event check, channel
        """
        filter_conditions = [
            Q(network=instance.network),
            Q(user_id__in=instance.visible_users),
        ]
        if getattr(instance, "channel"):
            filter_conditions.append(Q(channel=instance.channel))
        if instance.__class__.__name__ == "Issue" and instance.product:
            filter_conditions.append(Q(product=instance.product, type="issue"))
        if instance.__class__.__name__ == "ToDo" and instance.folder:
            filter_conditions.append(Q(todolist=instance.folder, type="todo"))
        if instance.__class__.__name__ == "Customer":
            filter_conditions.append(Q(type="customer"))
        if instance.__class__.__name__ == "Post":
            if instance.type == instance.Types.EVENT.value:
                filter_conditions.append(Q(type="event"))
            else:
                filter_conditions.append(Q(type="post"))

        for subscription in ZapierSubscription.objects.filter(reduce(lambda a, b: a & b, filter_conditions)):
            requests.post(subscription.url, data)


class EmailValidation(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    token = models.CharField(max_length=300, null=True, blank=True)
    email = models.EmailField()
    email_verified = models.BooleanField(default=False)
    expiry = models.DateTimeField(null=True, blank=True)


# Signal handling
def create_profile(sender, instance, created, raw, **kwargs):
    """Fleshes out the profile for the newly created user"""
    from users.tasks import create_user_identity_in_mongo
    from notifications.models import UserNotification

    # from utils.helpers import call_mailchimp

    if created:
        if ContactInformation.objects.filter(
            Q(user_contact__user__isnull=True),
            Q(email=instance.username) | Q(phone1=instance.username),
        ).exists():
            contact = ContactInformation.objects.filter(
                Q(user_contact__user__isnull=True),
                Q(email=instance.username) | Q(phone1=instance.username),
            )[0]
        else:
            contact = ContactInformation(first_name=instance.first_name, last_name=instance.last_name)
            if instance.username.isdigit():
                contact.phone1 = instance.username
            if instance.email:
                contact.email = instance.email
        if instance.first_name:
            contact.first_name = instance.first_name
        if instance.last_name:
            contact.last_name = instance.last_name
        contact.save()
        if not instance.first_name and not instance.last_name:
            if len(instance.username) < 31:
                instance.first_name = instance.username.replace(instance.username[:8], "*" * 8)
                instance.save()

        profile = Profile(user=instance, contact=contact)
        profile.save()

        create_user_identity_in_mongo.delay(str(instance.id))

        mute = UserNotification(
            user=instance,
            notification_type=UserNotification.NotificationType.ALL.value,
            notification_method=["phone", "email"],
        )
        mute.save()

        if EmailValidation.objects.filter(email=instance.username, email_verified=True).exists():
            profile.email_verified = True
            profile.save()
            EmailValidation.objects.filter(email=instance.username).delete()

        # call_mailchimp(
        #     {
        #         "email_address": instance.email,
        #         "status": "subscribed",
        #         "merge_fields": {
        #             "FNAME": instance.first_name,
        #             "LNAME": instance.last_name,
        #             # "WORKSPACE": "Peerbie Workspace",
        #             # "TITLE": "Developer",
        #             # "DEPT": "IT",
        #             # "ULEVEL": "Member"
        #         },
        #     }
        # )


def assign_to_group(sender, instance, created, raw, **kwargs):
    """Assigns every newly-created user to the Users group by default"""
    if created:
        users = Group.objects.get(name=USERS_GROUP_NAME)
        if not (users in instance.groups.all()):
            instance.groups.add(users)


def create_signup_credit(sender, instance, created, raw, **kwargs):
    """Create a new credit for the value"""
    from payments.models import Reward, RewardTrigger

    # from tasks import signup_credit_email

    if created and not raw:
        reward_trigger = RewardTrigger.objects.get(slug="sign-up")
        reward = Reward.assign_to_user(instance, reward_trigger=reward_trigger, condition_table=instance.profile)

        # Only send the e-mail if this is not from a fixture
        if not raw and reward:
            reward.create_inappnotifications()
            # reward.create_messages()
            # signup_credit_email.apply_async([str(credit.pk)], countdown=30)


def clean_mongo_entry(sender, instance, *args, **kwargs):
    """delete user from mongo db"""
    from users.tasks import delete_user_info_from_mongo

    delete_user_info_from_mongo.delay(instance.id)


def send_email_verification(sender, instance, created, raw, **kwargs):
    """Send a verification email if users email is changed"""

    if created:
        changed_email = False
    else:
        user = User.objects.get(id=instance.id)
        changed_email = user.email != instance.email
    if changed_email and hasattr(instance, "profile"):
        from users.tasks import send_email_re_verify_mail

        try:
            instance.profile.email_verified = False
            instance.profile.save()
            language = instance.profile.language.code if instance.profile and instance.profile.language else "tr"
            send_email_re_verify_mail.delay(instance.username, instance.email, language)
        except:
            pass


post_save.connect(create_profile, sender=User, dispatch_uid="users.models.create_profile")
post_save.connect(assign_to_group, sender=User, dispatch_uid="users.models.assign_to_group")
post_save.connect(create_signup_credit, sender=User, dispatch_uid="users.models.create_signup_credit")
post_save.connect(
    send_email_verification,
    sender=User,
    dispatch_uid="users.models.verify_changed_email",
)
post_delete.connect(clean_mongo_entry, sender=User, dispatch_uid="users.models.clean_mongo_entry")


def get_system_user():
    """Returns a default, system-wide, users that can be used to group/add
    stuff that is produced by the system.
    """

    name = getattr(settings, "SYSTEM_USER", "system")
    return User.objects.get(username=name)