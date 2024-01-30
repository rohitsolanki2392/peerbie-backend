# import pytz
import uuid

# from uuidfield.fields import UUIDField
from django.db import models
from django.db.models.fields.related import ManyToManyRel
from django.contrib.contenttypes.models import ContentType
from django.db.models.fields.related_descriptors import (
    create_forward_many_to_many_manager,
)

from django.contrib.auth.models import User
from notifications.models import InAppNotifications
from utils.datastructures import CustomEnum


class RelationshipStatusManager(models.Manager):
    # convenience methods to handle some default statuses
    def following(self):
        return self.get(from_slug="following")

    def blocking(self):
        return self.get(from_slug="blocking")

    def family(self):
        return self.get(from_slug="family")

    def friends(self):
        return self.get(from_slug="friends")

    def by_slug(self, status_slug):
        return self.get(
            models.Q(from_slug=status_slug)
            | models.Q(to_slug=status_slug)
            | models.Q(symmetrical_slug=status_slug)
        )


class RelationshipStatus(models.Model):
    name = models.CharField("name", max_length=100)
    verb = models.CharField("verb", max_length=100)
    from_slug = models.CharField(
        "from slug",
        max_length=100,
        help_text="Denote the relationship from the user, i.e. 'following'",
    )
    to_slug = models.CharField(
        "to slug",
        max_length=100,
        help_text="Denote the relationship to the user, i.e. 'followers'",
    )
    symmetrical_slug = models.CharField(
        "symmetrical slug",
        max_length=100,
        help_text="When a mutual relationship exists, i.e. 'friends'",
    )
    login_required = models.BooleanField(
        "login required",
        default=False,
        help_text="Users must be logged in to see these relationships",
    )
    private = models.BooleanField(
        "private",
        default=False,
        help_text="Only the user who owns these relationships can see them",
    )

    objects = RelationshipStatusManager()

    class Meta:
        ordering = ("name",)
        verbose_name = "Relationship status"
        verbose_name_plural = "Relationship statuses"

    def __str__(self):
        return self.name


class Relationship(models.Model):
    class States(CustomEnum):
        Pending = 0
        Accepted = 1
        Denied = 2

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_user = models.ForeignKey(
        User,
        related_name="from_users",
        verbose_name="from user",
        on_delete=models.CASCADE,
    )
    to_user = models.ForeignKey(
        User, related_name="to_users", verbose_name="to user", on_delete=models.CASCADE
    )
    status = models.ForeignKey(
        RelationshipStatus,
        verbose_name="status",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    created = models.DateTimeField("created", auto_now_add=True)
    follow = models.BooleanField(default=False)
    label = models.CharField("label", max_length=100, null=True, blank=True)
    network = models.ForeignKey(
        "networks.Network",
        verbose_name="network",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    state = models.IntegerField(default=0, choices=States.as_user_friendly())

    class Meta:
        unique_together = (("from_user", "to_user", "status"),)
        ordering = ("created",)
        verbose_name = "Relationship"
        verbose_name_plural = "Relationships"

    def __str__(self):
        return "Relationship from %(from_user)s to %(to_user)s" % {
            "from_user": self.from_user.username,
            "to_user": self.to_user.username,
        }

    @property
    def state_slug(self):
        return Relationship.States.to_slug(self.state)

    @property
    def simplified(self):
        return {
            "following": self.follow,
            "label": self.label,
            "state": self.state,
            "statusSlug": self.status.to_slug,
        }

    def create_inappnotifications(self, inappnotification_type, user=None):
        msg = InAppNotifications(
            inappnotification_type=inappnotification_type,
            content=self,
            user=user,
            network=self.network,
        )
        msg.save()

        return msg

    def delete(self, *args, **kwargs):
        InAppNotifications.objects.filter(
            content_type=ContentType.objects.get_for_model(self), content_uid=self.pk
        ).delete()
        super(Relationship, self).delete(*args, **kwargs)

    @property
    def simplified_details(self):
        annotated = self.simplified
        annotated["id"] = self.id
        annotated["fromUser"] = self.from_user.username
        annotated["toUser"] = self.to_user.username
        return annotated

    def simplified_user_details(self, contact=False, reverse_user=False, network=None):
        from networks.models import Member
        from users.serializers import UserSerializer
        from networks.serializers import MemberListSerializer

        if reverse_user:
            user = self.from_user
        else:
            user = self.to_user
        annotated = UserSerializer(network=network, user=user, instance=user).data

        if "myRelations" not in annotated:
            annotated["myRelations"] = {}

        annotated["myRelations"]["following"] = (
            {"uid": self.follow.uid, "state": self.follow.state_slug}
            if self.follow
            else {}
        )
        annotated["myRelations"]["followed"] = (
            True
            if Relationship.objects.filter(
                status=RelationshipStatus.objects.following(),
                from_user=self.to_user,
                to_user=self.from_user,
                follow=True,
            ).exists()
            else False
        )

        if contact:
            annotated["myRelations"]["contacts"] = {
                "slug": self.status.to_slug,
                "label": self.label,
                "state": self.state,
            }
        summarized = annotated
        if network:
            if Member.objects.filter(network_id=network, user=user).exists():
                member = Member.objects.filter(network_id=network, user=user)[0]
                summarized = MemberListSerializer(instance=member).data
        return summarized

    @classmethod
    def create_relations(cls, status, from_user, to_user, symmetrical):
        for user in to_user:
            if not cls.objects.filter(
                from_user=from_user, to_user=user, status=status
            ).exists():
                relationship = cls(
                    from_user=from_user,
                    to_user=user,
                    status=status,
                    follow=True,
                    state=cls.States.Accepted.value,
                )
                relationship.save()
            if symmetrical:
                if not cls.objects.filter(
                    from_user=user, to_user=from_user, status=status
                ).exists():
                    reverse_relationship = cls(
                        from_user=user,
                        to_user=from_user,
                        status=status,
                        follow=True,
                        state=cls.States.Accepted.value,
                    )
                    reverse_relationship.save()
        return


field = models.ManyToManyField(
    User, through=Relationship, symmetrical=False, related_name="related_to"
)


class RelationshipManager(User._default_manager.__class__):
    def __init__(self, instance=None, *args, **kwargs):
        super(RelationshipManager, self).__init__(*args, **kwargs)
        self.instance = instance

    def add(self, user, status=None, symmetrical=False):
        """
        Add a relationship from one user to another with the given status,
        which defaults to "following".

        Adding a relationship is by default asymmetrical (akin to following
        someone on twitter).  Specify a symmetrical relationship (akin to being
        friends on facebook) by passing in :param:`symmetrical` = True

        .. note::

            If :param:`symmetrical` is set, the function will return a tuple
            containing the two relationship objects created
        """
        if not status:
            status = RelationshipStatus.objects.following()

        relationship, created = Relationship.objects.get_or_create(
            from_user=self.instance, to_user=user, status=status
        )

        if symmetrical:
            return (relationship, user.relationships.add(self.instance, status, False))
        else:
            return relationship

    def remove(self, user, status=None, symmetrical=False):
        """
        Remove a relationship from one user to another, with the same caveats
        and behavior as adding a relationship.
        """
        if not status:
            status = RelationshipStatus.objects.following()

        res = Relationship.objects.filter(
            from_user=self.instance, to_user=user, status=status
        ).delete()

        if symmetrical:
            return (res, user.relationships.remove(self.instance, status, False))
        else:
            return res

    def _get_from_query(self, status):
        return dict(to_users__from_user=self.instance, to_users__status=status)

    def _get_to_query(self, status):
        return dict(from_users__to_user=self.instance, from_users__status=status)

    def get_relationships(self, status, symmetrical=False):
        """
        Returns a QuerySet of user objects with which the given user has
        established a relationship.
        """
        query = self._get_from_query(status)

        if symmetrical:
            query.update(self._get_to_query(status))

        return User.objects.filter(**query)

    def get_related_to(self, status):
        """
        Returns a QuerySet of user objects which have created a relationship to
        the given user.
        """
        return User.objects.filter(**self._get_to_query(status))

    def only_to(self, status):
        """
        Returns a QuerySet of user objects who have created a relationship to
        the given user, but which the given user has not reciprocated
        """
        from_relationships = self.get_relationships(status)
        to_relationships = self.get_related_to(status)
        return to_relationships.exclude(pk__in=from_relationships.values_list("pk"))

    def only_from(self, status):
        """
        Like :method:`only_to`, returns user objects with whom the given user
        has created a relationship, but which have not reciprocated
        """
        from_relationships = self.get_relationships(status)
        to_relationships = self.get_related_to(status)
        return from_relationships.exclude(pk__in=to_relationships.values_list("pk"))

    def exists(self, user, status=None, symmetrical=False):
        """
        Returns boolean whether or not a relationship exists between the given
        users.  An optional :class:`RelationshipStatus` instance can be specified.
        """
        query = dict(to_users__from_user=self.instance, to_users__to_user=user)

        if status:
            query.update(to_users__status=status)

        if symmetrical:
            query.update(from_users__to_user=self.instance, from_users__from_user=user)

            if status:
                query.update(from_users__status=status)

        return User.objects.filter(**query).exists()

    # some defaults
    def following(self):
        return self.get_relationships(RelationshipStatus.objects.following())

    def followers(self):
        return self.get_related_to(RelationshipStatus.objects.following())

    def blocking(self):
        return self.get_relationships(RelationshipStatus.objects.blocking())

    def blockers(self):
        return self.get_related_to(RelationshipStatus.objects.blocking())

    def friends(self):
        return self.get_relationships(RelationshipStatus.objects.following(), True)

    def search_relationships(self, status):
        return self.get_relationships(status)


fake_rel = ManyToManyRel(field=field, to=User, through=Relationship)

RelatedManager = create_forward_many_to_many_manager(
    RelationshipManager, fake_rel, reverse=False
)


class RelationshipsDescriptor(object):
    def __get__(self, instance, instance_type=None):
        manager = RelatedManager(instance=instance)
        return manager


field.contribute_to_class(User, "relationships")
setattr(User, "relationships", RelationshipsDescriptor())
