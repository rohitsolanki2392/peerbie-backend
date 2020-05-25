# import pytz

import uuid
# from datetime import datetime
from django.db import models
from django.db.models import QuerySet
from utils.datastructures import SortedDict
# from django.db.models.signals import post_save
# from django.utils.translation import ugettext as _

# from django.db.models.expressions import F
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.gis.db import models as gismodels


# from django.db.models.signals import pre_delete

from utils.datastructures import CustomEnum
# from uuidfield.fields import UUIDField

# from cache.utils import cached
# from cache.mixins import CacheableMixin
# from taggit.managers import TaggableManager
from uploads.models import Upload
from geo.models import City, Address, Locale


# Constants
USERS_GROUP_NAME = 'Users'


class BaseManager(models.Manager):
    def manager_only_method(self):
        return


class ContactInformationQueryset(QuerySet):

    def annotate_for_user(self, user):
        """Appends the relationships to the users to the results of the queryset"""

        contact_ct = ContentType.objects.get_for_model(ContactInformation)

        return self.extra(select=SortedDict([
                         ('rel_welcome', 'select uid from generic_welcome where \
                            generic_welcome.content_uid=users_contactinformation.uid \
                            and generic_welcome.content_type_id=%s \
                            and generic_welcome.user_id=%s limit 1')]),
            select_params=(contact_ct.pk, user.pk))


class ContactInformation(models.Model):

    objects = BaseManager.from_queryset(ContactInformationQueryset)()

    class Sources(CustomEnum):
        Phone = 0
        Facebook = 1
        Google_plus = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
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
    tags = models.ManyToManyField('Tag', blank=True)
    user = models.OneToOneField(User, related_name="contacts", null=True, on_delete=models.CASCADE)


    class Meta:
        verbose_name_plural = 'Contact Information'

    def __unicode__(self):
        return "%s - %s" % (self.first_name, self.last_name)

    # @models.permalink
    # def get_api_uri(self):
    #     return ('contact-detail', (), {'contact_uid': self.uid})

    # @property
    # def name(self):
    #     return "%s - %s" % (self.first_name, self.last_name)

    # @property
    # def simplified(self):
    #     simplified = {
    #         'firstName': self.first_name,
    #         'lastName': self.last_name,
    #         'phone': self.phone1,
    #         'phone2': self.phone2
    #     }
    #     if self.profile:
    #         simplified['user'] = self.profile.summarized_with_image_list_view
    #     return simplified

    # @property
    # @cached
    # def profile(self):
    #     return self.user.profile if self.user else None

    # def summarized_for_user(self, user):
    #     from relationships.models import Relationship, RelationshipStatus
    #     if self.user:
    #         name = self.profile.get_full_name
    #     else:
    #         name = None
    #     annotated = {
    #         'uid': self.uid,
    #         'phoneNumber': self.phone1,
    #         'email': self.email,
    #         'username': self.user.username if self.user else None,
    #         'tags': [tag.label for tag in self.tags.all()],
    #         'images': [self.profile.get_recent_author_image] if self.profile else [],
    #         'name': name,
    #         'status': self.profile.availability_status if self.profile else None
    #     }
    #     annotated['myRelations'] = {
    #         'following': True if Relationship.objects.filter(
    #             from_user=user, to_user=self.user, follow=True).exists() else False,
    #         'followed': True if Relationship.objects.filter(
    #             from_user=self.user, to_user=user, follow=True).exists() else False,
    #     }
    #     relationship = Relationship.objects.filter(from_user=user, to_user=self.user).exclude(
    #         state=Relationship.States.Denied).exclude(
    #         status=RelationshipStatus.objects.following()).order_by('-created').first()
    #     if relationship:
    #         annotated['myRelations']['contacts'] = {
    #             'slug': relationship.status.to_slug,
    #             'label': relationship.label,
    #             'state': relationship.state
    #         }
    #     if self.profile:
    #         annotated['user'] = self.profile.summarized_with_image_list_view
    #     return annotated

    # def simplified_for_user(self, user):
    #     return self.summarized_for_user(user)


# class Login(models.Model):
#     "Helper table to keep track of User logins"
#     user = models.ForeignKey(User, related_name='logins')
#     ip = models.CharField(max_length=16, blank=True)
#     created = models.DateTimeField(auto_now_add=True)

#     class Meta:
#         db_table = 'auth_login'

    # def __unicode__(self):
    #     t = self.created.strftime("%Y-%m-%d %H:%M:%S")
    #     ip = self.ip if self.ip else "Unknown"
    #     return "%s@%s (IP: %s)" % (self.user.username, t, ip)

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if
    #                   (isinstance(i, models.DateTimeField) and getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(Login, self).save(*args, **kwargs)


# class AdminLog(models.Model):
#     text = models.TextField(blank=True)
#     created = models.DateTimeField(auto_now_add=True)
#     uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
#                            editable=False)
#     user = models.ForeignKey(User)

    # class Meta:
    #     db_table = 'admin_log'

    # def __unicode__(self):
    #     t = self.created.strftime("%Y-%m-%d %H:%M:%S")
    #     return "%s@%s" % (self.user.username, t)

    # def save(self, *args, **kwargs):
    #     for field in [i.name for i in self._meta.get_fields() if
    #                   (isinstance(i, models.DateTimeField) and getattr(self, i.name))]:
    #         try:
    #             value = getattr(self, field).astimezone(pytz.utc)
    #         except:
    #             value = getattr(self, field)
    #         setattr(self, field, value)
    #     super(AdminLog, self).save(*args, **kwargs)


class UserAddress(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    current = models.BooleanField(default=True)
    address = models.ForeignKey(Address, related_name='user_address', null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        # db_table = 'users_address'
        verbose_name_plural = 'User addresses'

    def __unicode__(self):
        return str(self.uid)

    # @property
    # @cached
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'start': self.start,
    #         'end': self.end,
    #         'address': self.address.simplified if self.address else None,
    #     }

    # @property
    # def simplified(self):
    #     return self.summarized


class Work(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='work_user', on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    title = models.CharField(max_length=50, null=True, blank=True)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    department = models.ForeignKey('network_settings.Department', null=True, blank=True, on_delete=models.CASCADE)
    current = models.BooleanField(default=True)
    employee_id = models.CharField(max_length=50, null=True, blank=True)
    location = models.ForeignKey(City, related_name='user_work', null=True, blank=True, on_delete=models.SET_NULL)
    field_of_expertise = models.CharField(max_length=250, null=True, blank=True)
    class_name = models.CharField(max_length=250, null=True, blank=True)
    company = models.CharField(max_length=250, null=True, blank=True)
    industry = models.CharField(max_length=250, null=True, blank=True)

    @property
    def department_name(self):
        return self.department.name if self.department else None

    @property
    def location_name(self):
        return self.location.name if self.location else None

    def __unicode__(self):
        return "%s" % self.name

    class Meta:
        verbose_name_plural = 'Work'

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.user.profile.summarized,
    #         'start': self.start,
    #         'end': self.end,
    #         'department': self.department.simplified,
    #         'current': self.current,
    #         'employeeId': self.employee_id,
    #         'name': self.name,
    #         'title': self.title,
    #         'location': self.location.simplified if self.location else None
    #     }

    # @property
    # def simplified(self):
    #     return self.summarized


class Education(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='education_user', null=True, blank=True, on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50, null=True, blank=True)
    start = models.DateTimeField(null=True, blank=True)
    end = models.DateTimeField(null=True, blank=True)
    department = models.ForeignKey('network_settings.Department', null=True, blank=True, on_delete=models.SET_NULL)
    current = models.BooleanField(default=True)
    student_id = models.CharField(max_length=50, null=True, blank=True)
    high_school_name = models.CharField(max_length=250, null=True, blank=True)

    @property
    def department_name(self):
        return self.department.name if self.department else None

    def __unicode__(self):
        return "%s" % self.name

    # class Meta:
    #     verbose_name_plural = 'Education'

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.user.profile.summarized,
    #         'start': self.start,
    #         'end': self.end,
    #         'department': self.department.simplified,
    #         'current': self.current,
    #         'studentId': self.student_id,
    #         'name': self.name
    #     }

    # @property
    # def simplified(self):
    #     return self.summarized


class Family(models.Model):

    class Genders(CustomEnum):
        MALE = 'm'
        FEMALE = 'f'

    class Relationships(CustomEnum):
        BROTHER = 'brother'
        SISTER = 'sister'
        FATHER = 'father'
        MOTHER = 'mother'
        SON = 'son'
        DAUGHTER = 'daughter'
        COUSIN = 'cousin'
        NEPHEW = 'nephew'
        NIECE = 'niece'
        AUNT = 'aunt'
        UNCLE = 'uncle'
        GRANDFATHER = 'grandfather'
        GRANDMOTHER = 'grandmother'
        GRANDSON = 'grandson'
        GRANDDAUGHTER = 'granddaughter'
        OTHER_RELATIVE = 'other_relative'

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='family_user', on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    dob = models.DateTimeField(null=True, blank=True)
    relationship = models.CharField(max_length=50, null=True, blank=True, choices=Relationships.as_user_friendly())
    gender = models.CharField(max_length=1, blank=True, choices=Genders.as_user_friendly(), default=Genders.MALE)

    def __unicode__(self):
        return "%s" % self.name

    class Meta:
        verbose_name_plural = 'Families'

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.user.profile.summarized,
    #         'dob': self.dob,
    #         'relationship': self.relationship,
    #         'name': self.name,
    #         'gender': self.gender,
    #     }

    # @property
    # def simplified(self):
    #     return self.summarized


class Club(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, related_name='club_user', on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    name = models.CharField(max_length=50)
    joined = models.DateTimeField(null=True, blank=True)
    level = models.CharField(max_length=30, null=True, blank=True)
    club_id = models.CharField(max_length=50, null=True, blank=True)

    def __unicode__(self):
        return "%s" % self.name

    # @property
    # def summarized(self):
    #     return {
    #         'uid': self.uid,
    #         'user': self.user.profile.summarized,
    #         'joined': self.joined,
    #         'name': self.name,
    #         'level': self.level,
    #         'clubId': self.club_id,
    #     }

    # @property
    # def simplified(self):
    #     return self.summarized


class Profile(models.Model):
    """The profile for a user as a consumer.
    """

    class Genders(CustomEnum):
        MALE = 'm'
        FEMALE = 'f'

    def get_default_language():
        return Locale.objects.get(lcid='en-us')

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    gender = models.CharField(max_length=1, blank=True, choices=Genders.as_user_friendly(), default='-')
    dob = models.DateField(blank=True, null=True)
    contact = models.ForeignKey('ContactInformation', null=True, on_delete=models.SET_NULL, related_name="user_contact")
    images = models.ManyToManyField(Upload, blank=True)
    image = models.ForeignKey(Upload, null=True, blank=True, related_name='profile_image', on_delete=models.SET_NULL)
    city = models.ForeignKey(City, related_name='users', null=True, on_delete=models.SET_NULL)

    # tags = TaggableManager(blank=True)

    user_platform = models.CharField(max_length=15, blank=True,
                                     choices=(('WEB', 'WEB'), ('IPHONE', 'IPHONE'), ('ANDROID', 'ANDROID'),
                                              ('EXTERNAL', 'EXTERNAL'), ('WEB-AND', 'WEB-AND'),
                                              ('WEB-IPHONE', 'WEB-IPHONE'),
                                              ('BULK', 'BULK'), ('MOBILE-WEB', 'MOBILE-WEB')), default='')
    modified = models.DateTimeField(auto_now=True)
    startup_type = models.ForeignKey(ContentType, blank=True, null=True, related_name="starttype", on_delete=models.SET_NULL)
    startup_uid = models.CharField(max_length=32, null=True, blank=True)
    startup = GenericForeignKey('startup_type', 'startup_uid')
    language = models.ForeignKey('geo.Locale', related_name='languages', blank=True,
                                 null=True, default=get_default_language, on_delete=models.SET_NULL)
    country = models.ForeignKey('geo.Country', related_name='user_country', null=True, blank=True, on_delete=models.SET_NULL)
    phone_number = models.CharField(max_length=15, blank=True, null=True)
    availability_status = models.TextField(null=True, blank=True)
    last_seen = models.DateTimeField(blank=True, null=True)
    posts_last_seen = models.DateTimeField(blank=True, null=True)
    geo_point = gismodels.PointField(null=True, blank=True)
    current_location = models.ForeignKey('users.UserAddress', related_name='user_current_address',
                                         null=True, blank=True, on_delete=models.SET_NULL)
    hometown_location = models.ForeignKey('users.UserAddress', related_name='user_home_location', null=True, blank=True, on_delete=models.SET_NULL)

    zoom_token = models.TextField(null=True, blank=True)
    zoom_user_id = models.CharField(max_length=650, null=True, blank=True)
    zoom_acc_id = models.CharField(max_length=650, null=True, blank=True)
    
    # def __unicode__(self):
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

    # @property
    # def comments_filtered(self):
    #     from generic.models import Comment
    #     from django.contrib.contenttypes.models import ContentType
    #     from posts.models import Post
    #     content_type = ContentType.objects.get_for_model(Post)
    #     return Comment.for_user(self.user).filter(content_type=content_type)

    # @property
    # def posts(self):
    #     return self.user.posts

    # @property
    # def get_full_name(self):
    #     full_name = self.user.get_full_name() or self.user.username
    #     if full_name == self.user.username:
    #         full_name = full_name.replace(full_name[:8], '*' * 8)
    #     return full_name

    # @property
    # def get_default_locale(self):
    #     locale = 'en'
    #     try:
    #         locale = self.country.default_locale.code
    #     except:
    #         pass
    #     return locale

    # @property
    # def bookmarks(self):
    #     from generic.models import Bookmark
    #     return Bookmark.for_user(self.user)

    # @property
    # def active_bookmarks(self):
    #     from generic.models import Bookmark
    #     from posts.models import Post
    #     return Bookmark.objects.filter(user=self.user).\
    #         filter(content_uid__in=Post.objects.filter(ends__gt=datetime.utcnow()))

    # @property
    # def follows(self):
    #     from generic.models import Follow
    #     return Follow.for_user(self.user)

    # @property
    # def flags(self):
    #     from generic.models import Flag
    #     return Flag.for_user(self.user)

    # @property
    # def purchases(self):
    #     from generic.models import Purchase
    #     return Purchase.for_user(self.user)

    # @property
    # def rsvps(self):
    #     from generic.models import RSVP
    #     return RSVP.for_user(self.user)

    # @property
    # def active_event_rsvps(self):
    #     from generic.models import RSVP
    #     from posts.models import Post
    #     return RSVP.objects.filter(user=self.user).\
    #         filter(content_uid__in=Post.objects.filter(state=Post.States.ACTIVE))

    # @property
    # def accounts(self):
    #     return self.user.accounts

    # @property
    # def networks(self):
    #     return self.user.network_admin

    # def has_enabled_dd(self, network):
    #     if self.user.user_notification.filter(network=network, daily_digest=True).exists():
    #         return True
    #     return False

    # @property
    # @cached
    # def user_full_name(self):
    #     username = self.user.profile.get_full_name
    #     if username.strip() == '':
    #         username = self.user.username
    #     if username[:2] == 'fb':
    #         username = 'A facebook user'
    #     return username.strip()

    # @property
    # @cached
    # def get_safe_user_name(self):
    #     if self.networks.count():
    #         network = self.networks.all()[0]
    #         name = network.name
    #     elif self.accounts.exists():
    #         account = self.accounts.all()[0]
    #         name = account.name
    #     else:
    #         name = self.user.profile.get_full_name or self.user.username
    #     return name

    # @property
    # @cached
    # def availability_status_choices(self):
    #     # Define Available status choices for both membership and user profile here.
    #     return [
    #         _('Available'),
    #         _('Not Available'),
    #         _('Do not contact me'),
    #         _('Urgent matters only'),
    #         _('Custom')
    #     ]

    # #
    # # Serialization
    # #
    # @property
    # @cached
    # def summarized(self):
    #     # select default price
    #     name = self.user_full_name

    #     annotated = {
    #         'username': self.user.username,
    #         'name': name,
    #         'userId': self.user.id,
    #     }
    #     annotated['muteSettings'] = self.user.user_notification.filter(
    #         mute=True,
    #         network__isnull=False).values_list('network_id', flat=True)
    #     annotated['dailyDigestSettings'] = self.user.user_notification.filter(
    #         daily_digest=True, network__isnull=False).values_list('network_id', flat=True)
    #     annotated['contactsMute'] = self.user.user_notification.filter(mute=True, contact__isnull=False).exists()
    #     annotated['tags'] = [tag.label for tag in Tag.objects.filter(user=self.user)]
    #     annotated['postsLastSeen'] = self.posts_last_seen
    #     return annotated

    # @property
    # def summarized_full(self):
    #     "Append first and last name to the object"
    #     summarized = self.summarized
    #     summarized.update({
    #         'firstName': self.user.first_name,
    #         'lastName': self.user.last_name,
    #     })
    #     return summarized

    # @property
    # @cached
    # def summarized_with_image_list_view(self):
    #     # select default price
    #     name = self.get_full_name

    #     annotated = {
    #         'username': self.user.username,
    #         'name': name,
    #         'resourceUri': self.get_api_uri(),
    #         'userId': self.user.id,
    #         'firstName': self.user.first_name,
    #         'lastName': self.user.last_name,
    #         'images': [self.get_recent_author_image]
    #     }
    #     # annotated['postsLastSeen'] = self.posts_last_seen
    #     return annotated

    # @property
    # # @cached
    # def summarized_with_image(self):
    #     summary = self.summarized
    #     summary['images'] = [self.get_recent_author_image]
    #     return summary

    # @property
    # def get_recent_author_image(self):
    #     if self.image:
    #         return self.image.simplified
    #     return None

    # @property
    # def simplified(self):
    #     """Returns a nice dictionary ready to be serialized by the API"""
    #     from uploads.models import GalleryItem
    #     summarized = self.summarized
    #     summarized.update({
    #         'gender': self.gender,
    #         'dateJoined': self.user.date_joined,
    #         'commentCount': self.comments_filtered.count(),
    #         'postCount': self.posts.count(),
    #         'bookmarkCount': self.active_bookmarks.count(),
    #         'followCount': self.follows.count(),
    #         'rsvpCount': self.active_event_rsvps.count(),
    #         # 'eventsCount': self.user.events.count(),
    #         'flagCount': self.flags.count(),
    #         'purchaseCount': self.purchases.count(),
    #         'availableVoucherCount': self.user.voucher_set.user_available().count() + self.user.user_gift_vouchers.\
    #         available().count(),
    #         'membershipCount': self.get_membership_count(),
    #         'voucherCount': self.user.voucher_set.available().count(),
    #         'postCount': self.active_post_count,
    #         # images
    #         'images': [self.get_recent_author_image],
    #         # galleryCount
    #         'galleryCount': GalleryItem.objects.filter(image__owner=self.user).count(),
    #         # FIXME: these two need to grow or go
    #         'bio': '',
    #         'currentLocation': self.current_location.summarized if self.current_location else None,
    #         'hometownLocation': self.hometown_location.summarized if self.hometown_location else None,
    #         'availabilityStatus': self.availability_status,
    #         'availabilityStatusChoices': self.availability_status_choices,
    #         'phoneNumber': self.phone_number or self.contact.phone1,
    #         'postsLastSeen': self.posts_last_seen

    #     })

    #     total_geo_point = 0
    #     credit_details = {'system': 0, 'contibutor': 0, 'external': 0, 'network': {}}
    #     network_credit = {}
    #     for credit in self.user.reward_set.filter(state=0, expires__gt=datetime.utcnow()):
    #         total_point += credit.amount
    #         if credit.type == 0:
    #             credit_details['system'] += credit.amount
    #         elif credit.type == 2:
    #             credit_details['contibutor'] += credit.amount
    #         elif credit.type == 3:
    #             credit_details['external'] += credit.amount
    #         else:
    #             if credit.context_uid in network_credit:
    #                 network_credit[credit.context_uid] += credit.amount
    #             else:
    #                 network_credit[credit.context_uid] = credit.amount

    #     credit_details['network'] = network_credit

    #     summarized['totalReward'] = total_point
    #     summarized['pointDetails'] = credit_details

    #     if self.last_seen:
    #         summarized['unreadInAppNotificationsCount'] = self.user.messages.filter(created__gt=self.last_seen).count()
    #     else:
    #         summarized['unreadInAppNotificationsCount'] = self.user.messages.count()
    #     return summarized

    # @property
    # @cached
    # def simplified_basic(self):
    #     # from relationships.models import Relationship
    #     """Returns a nice dictionary ready to be serialized by the API"""
    #     summarized = self.summarized
    #     summarized.update({
    #         'firstName': self.user.first_name,
    #         'lastName': self.user.last_name,
    #         'gender': self.gender,
    #         'dateJoined': self.user.date_joined,
    #         'images': [self.get_recent_author_image],
    #     })
    #     return summarized

    # @property
    # def simplified_for_reward(self):

    #     summary = self.summarized
    #     summary['email'] = self.user.email
    #     summary['userId'] = self.user.id

    #     return summary

    # # @property
    # # @cached
    # def get_active_memberships(self, **kwargs):
    #     from networks.models import Member
    #     network = kwargs.get('network')
    #     network_type = kwargs.get('network_type')
    #     memberships = self.user.network_member.filter(state__in=[Member.States.Active, Member.States.Pending])
    #     if network:
    #         memberships = memberships.filter(network=network)
    #     if network_type:
    #         memberships = memberships.filter(network__network_type=network_type)
    #     return [membership.summarized_for_userdetails for membership in memberships]

    # @property
    # @cached
    # def get_active_sub_network_memberships(self):
    #     from networks.models import SubNetworkMember, Member
    #     sub_network_memberships = SubNetworkMember.objects.filter(
    #         member__user=self.user,
    #         member__state__in=[Member.States.Active, Member.States.Pending])
    #     return [membership.summarized for membership in sub_network_memberships]

    # def get_active_contributor_memberships(self):
    #     from networks.models import Network
    #     from network_settings.models import Contributor
    #     if self.user.accounts.exists():
    #         account = self.user.accounts.all()[0]
    #         memberships = account.contributor.all()
    #         memberships = account.contributor.filter(
    #             Q(expires__isnull=True) | Q(expires__gt=datetime.utcnow()),
    #             Q(state=Contributor.States.Active)).filter(
    #             Q(network__expires__isnull=True) | Q(network__expires__gt=datetime.utcnow()),
    #             Q(network__state=Network.States.Active))
    #         return [membership.simplified_for_account(self.user) for membership in memberships]
    #     return []

    # @property
    # def simplified_for_gallery(self):
    #     summarized = self.summarized
    #     if self.networks.exists():
    #         network = self.networks.all()[0]
    #         name = network.name
    #     elif self.user.accounts.exists():
    #         account = self.user.accounts.all()[0]
    #         name = account.name
    #     else:
    #         name = self.get_full_name

    #     summarized.update({
    #         'name': name,
    #         'gender': self.gender,
    #         'dateJoined': self.user.date_joined,
    #         # FIXME: these two need to grow or go
    #         'bio': '',
    #         'images': [self.get_recent_author_image],
    #     })
    #     return summarized

    # # @property
    # def simplified_full(self, **kwargs):
    #     from relationships.models import Relationship
    #     summarized = self.simplified_basic

    #     summarized.update({
    #         'name': self.get_full_name,
    #         'firstName': self.user.first_name,
    #         'lastName': self.user.last_name,
    #         'gender': self.gender,
    #         'dateJoined': self.user.date_joined,
    #         'images': [self.get_recent_author_image],
    #         # 'hometownLocation': self.hometown_location.summarized if self.hometown_location else None,
    #         'availabilityStatus': self.availability_status,
    #         'availabilityStatusChoices': self.availability_status_choices,
    #         'phoneNumber': self.phone_number or self.contact.phone1,
    #         'key': self.user.api_key.key,
    #         'email': self.user.email,
    #         # Active memberships of the user
    #         'activeMemberships': self.get_active_memberships(**kwargs),
    #         # 'activeSubNetworkMemberships': self.get_active_sub_network_memberships,
    #         'following': self.user.relationships.following().count() if Relationship.objects.filter(
    #             from_user=self.user).exists() else 0,
    #         'country': self.country.summarized_for_user if self.country else None,
    #     })
    #     if self.last_seen:
    #         summarized['unreadInAppNotificationsCount'] = self.user.messages.filter(created__gt=self.last_seen).count()
    #     else:
    #         summarized['unreadInAppNotificationsCount'] = self.user.messages.count()
    #     summarized['muted'] = self.user.user_notification.first().uid if self.user.user_notification.exists() else None

    #     return summarized

    # # @property
    # def simplified_for_detail(self, **kwargs):
    #     data = self.simplified
    #     # Active memberships of the user
    #     data['activeMemberships'] = self.get_active_memberships(**kwargs)
    #     data['activeSubNetworkMemberships'] = self.get_active_sub_network_memberships
    #     data['startupType'] = self.safe_startup_type
    #     data['startupUid'] = self.startup_uid
    #     return data

    # @property
    # def simplified_account(self):
    #     """
    #     Returns the normal user, extended with a 'accounts' attribute exposing
    #     what accounts the user can manage/owns.
    #     """
    #     data = self.simplified_full

    #     # Decide what merchants to expose
    #     if self.is_account_admin:
    #         accounts = [dict(account.simplified, **account.get_membership_count) for account in self.accounts.all()]
    #         contributors = self.get_active_contributor_memberships()
    #         if contributors:
    #             data.update({
    #                 'activeMemberships': contributors
    #             })
    #     elif self.is_account_staff:
    #         accounts = [dict(account.simplified, **account.get_membership_count) for
    #                     account in self.user.managed_accounts.all()]
    #     else:
    #         accounts = []

    #     # Only append the key if there are merchants for this user
    #     if accounts:
    #         data.update({
    #             'accounts': accounts
    #         })

    #     return data

    # @property
    # def simplified_network(self):
    #     data = self.simplified_full()

    #     # Decide what merchants to expose
    #     if self.is_network_admin:
    #         networks = [network.summarized_for_admin(self.user) for network in self.user.network_admin.all()]
    #     else:
    #         networks = []

    #     # Only append the key if there are merchants for this user
    #     if networks:
    #         data.update({
    #             'networks': networks
    #         })

    #     return data

    # @property
    # def simplified_account_override(self):
    #     """
    #     Overrides the default 'name' and 'images' variables with the ones stored
    #     in the network/account profile.
    #     """
    #     data = self.simplified
    #     return data

    # @property
    # def simplified_for_post(self):
    #     "Only for post comment object"
    #     data = self.summarized
    #     data['images'] = [self.get_recent_author_image]
    #     return data

    # @property
    # def simplified_for_message(self):
    #     """
    #     Overrides the default 'name' and 'images' variables with the ones stored
    #     in the user profile.
    #     """

    #     data = {
    #         'name': (self.get_full_name),
    #         'images': [self.get_recent_author_image],
    #     }

    #     return data

    # @property
    # def active_post_count(self):
    #     "Active posts created by the user"
    #     from posts.models import Post
    #     return self.user.posts.filter(state=Post.States.ACTIVE).count()

    # @property
    # def get_recent_image(self):
    #     if self.images.exists():
    #         return [image.simplified for image in self.images.order_by('-created')[:1]]
    #     return None

    # @property
    # def savings(self):
    #     """
    #     Dictionary containing a summary of all savings made by the user.
    #     """
    #     from generic.models import Purchase, Voucher
    #     return {
    #         'total': float(Purchase.total_savings_for_user(self.user) +
    #                        Voucher.total_savings_for_user(self.user)),
    #         'monthly': float(Purchase.monthly_savings_for_user(self.user) +
    #                          Voucher.monthly_savings_for_user(self.user)),
    #         'yearly': float(Purchase.yearly_savings_for_user(self.user) + Voucher.yearly_savings_for_user(self.user)),
    #     }

    # @property
    # def is_account_admin(self):
    #     return bool(self.accounts.count())

    # @property
    # def is_network_admin(self):
    #     return bool(self.user.network_admin.count())

    # @property
    # def is_account_staff(self):
    #     "True if the user is a account staff"
    #     return bool(self.user.managed_accounts.count())

    # def is_notification_enabled(self, slug):
    #     "Checks if a notification is enabled for this user"
    #     return self.notification_settings.filter(slug=slug).exists()

    # def get_membership_count(self):
    #     """Return all membership count"""
    #     from networks.models import Network, Member
    #     return Member.objects.filter(network__state=Network.States.Active, user=self.user,
    #                                  state=Member.States.Active).filter(
    #         Q(expires__gte=datetime.utcnow()) | Q(expires__isnull=True)).count()

    # @property
    # def safe_startup_type(self):
    #     if self.startup_type:
    #         startup_type_dict = {
    #             "network": "networks",
    #             "location": "shops",
    #             "account": "accounts",
    #             "event": "events",
    #             "post": "posts",
    #             "post": "posts",
    #             "account": "accounts"
    #         }
    #         try:
    #             startup_type = startup_type_dict[self.startup_type.name]
    #         except:
    #             startup_type = self.startup_type.name + "s"
    #         return startup_type
    #     return None

    # def get_content_account_inappnotifications(self, network=None):
    #     from posts.models import Post
    #     from generic.models import Comment
    #     from networks.models import Member, SubNetworkMember
    #     from relationships.models import Relationship
    #     from notifications.models import InAppNotifications, InAppNotificationType

    #     if network:
    #         posts_uids = map(str, self.user.posts.filter(network_id=network).values_list('uid', flat=True))
    #         comments = Comment.objects.filter(network_id=network).filter(
    #             Q(mentioned_users=self.user) | Q(parent__user=self.user))
    #         comment_uids = map(str, comments.values_list('uid', flat=True))
    #         member_uids = map(str, self.user.network_member.all().values_list('uid', flat=True))
    #         subnetwork_member_uids = map(str, SubNetworkMember.objects.filter(
    #             member__user=self.user, subnetwork__network_id=network).values_list('uid', flat=True))
    #     else:
    #         posts_uids = map(str, self.user.posts.all().values_list('uid', flat=True))
    #         comments = Comment.objects.filter(
    #             mentioned_users=self.user) | Comment.objects.filter(parent__user=self.user)
    #         comment_uids = map(str, comments.values_list('uid', flat=True))
    #         member_uids = map(str, self.user.network_member.all().values_list('uid', flat=True))

    #         subnetwork_member_uids = map(str, SubNetworkMember.objects.filter(
    #             member__user=self.user).values_list('uid', flat=True))

    #     relationships_uids = map(str, Relationship.objects.filter(
    #         to_user=self.user).values_list('uid', flat=True))
    #     queryset = InAppNotifications.objects.filter(
    #         inappnotification_type__type=InAppNotificationType.Types.ACCOUNT).filter(
    #         Q(content_type=ContentType.objects.get_for_model(Post), content_uid__in=posts_uids) |
    #         Q(content_type=ContentType.objects.get_for_model(Comment), content_uid__in=comment_uids) |
    #         Q(content_type=ContentType.objects.get_for_model(Member), content_uid__in=member_uids) |
    #         Q(content_type=ContentType.objects.get_for_model(SubNetworkMember), content_uid__in=subnetwork_member_uids) |
    #         Q(content_type=ContentType.objects.get_for_model(Relationship), content_uid__in=relationships_uids))
    #     if network:
    #         queryset = queryset.filter(network=network)
    #     return queryset


class Tag(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    label = models.CharField(max_length=100)

    def __unicode__(self):
        return "%s - %s" % (self.user, self.label)

    class Meta:
        unique_together = ('label', 'user')

    # @property
    # def simplified(self):
    #     return {
    #         'uid': self.uid,
    #         'label': self.label,
    #         'users': ContactInformation.objects.filter(
    #             user_contact__isnull=False, tags=self).annotate(
    #             username=F('user_contact__user__username'), contactUid=F('uid'),
    #             firstName=F('user_contact__user__first_name'),
    #             lastName=F('user_contact__user__last_name')).values('username', 'contactUid', 'firstName', 'lastName'),
    #     }


class DailyLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', null=True, blank=True, on_delete=models.CASCADE)
    log_type = models.CharField(max_length=100)
    date = models.DateField()
    send = models.BooleanField(default=False)

    # class Meta:
    #     db_table = 'users_daily_log'


class NetworkLeave(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    network = models.ForeignKey('networks.Network', on_delete=models.CASCADE)
    left = models.DateTimeField(blank=True, null=True)
    joined = models.DateTimeField(blank=True, null=True)
    username = models.CharField(null=True, blank=True, max_length=50)
    created = models.DateTimeField(auto_now_add=True)

    # class Meta:
    #     db_table = 'users_network_leave'

    # def __unicode__(self):
    #     return "%s left at %s" % (self.user, self.left)

    # def save(self, *args, **kwargs):
    #     if self.user:
    #         self.username = self.user.username
    #     super(NetworkLeave, self).save(*args, **kwargs)


class PasswordResetToken(models.Model):
    uid = models.UUIDField(primary_key=True, default=uuid.uuid4,
                           editable=False)
    token = models.CharField(max_length=256)

    # class Meta:
    #     db_table = 'users_password_token'


# # Signal handling
# def create_profile(sender, instance, created, raw, **kwargs):
#     """Fleshes out the profile for the newly created user"""
#     from tasks import create_layer_identity_for_user, create_user_identity_in_mongo
#     if created:
#         if ContactInformation.objects.filter(Q(user_contact__user__isnull=True),
#                                              Q(email=instance.username) |
#                                              Q(phone1=instance.username)).exists():
#             contact = ContactInformation.objects.filter(Q(user_contact__user__isnull=True),
#                                                         Q(email=instance.username) |
#                                                         Q(phone1=instance.username))[0]
#         else:
#             contact = ContactInformation(first_name=instance.first_name, last_name=instance.last_name)
#             if instance.username.isdigit():
#                 contact.phone1 = instance.username
#             if instance.email:
#                 contact.email = instance.email
#         if instance.first_name:
#             contact.first_name = instance.first_name
#         if instance.last_name:
#             contact.last_name = instance.last_name
#         contact.save()
#         if not instance.first_name and not instance.last_name:
#             instance.first_name = instance.username.replace(instance.username[:8], '*' * 8)
#             instance.save()

#         profile = Profile(user=instance, contact=contact)
#         profile.save()

#         create_layer_identity_for_user.delay(instance)
#         create_user_identity_in_mongo.delay(instance)


# def assign_to_group(sender, instance, created, raw, **kwargs):
#     """Assigns every newly-created user to the Users group by default"""
#     if created:
#         users = AuthGroup.objects.get(name=USERS_GROUP_NAME)
#         if not (users in instance.groups.all()):
#             instance.groups.add(users)


# def create_signup_credit(sender, instance, created, raw, **kwargs):
#     """Create a new credit for the value"""
#     from payments.models import Reward, RewardTrigger
#     # from tasks import signup_credit_email

#     if created and not raw:
#         reward_trigger = RewardTrigger.objects.get(slug='sign-up')
#         reward = Reward.assign_to_user(instance, reward_trigger=reward_trigger, condition_table=instance.profile)

#         # Only send the e-mail if this is not from a fixture
#         if not raw and reward:
#             reward.create_inappnotifications()
#             # reward.create_messages()
#             # signup_credit_email.apply_async([str(credit.pk)], countdown=30)


# def log_deleted_question(sender, instance, using, **kwargs):
#     if instance.contact_id and ContactInformation.objects.filter(pk=instance.contact_id).exists():
#         instance.contact.delete()

# pre_delete.connect(log_deleted_question, sender=Profile)

# post_save.connect(create_profile, sender=User, dispatch_uid='users.models.create_profile')
# post_save.connect(assign_to_group, sender=User, dispatch_uid='users.models.assign_to_group')
# post_save.connect(create_signup_credit, sender=User, dispatch_uid='users.models.create_signup_credit')
