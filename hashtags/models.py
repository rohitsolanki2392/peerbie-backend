import uuid
from django.db import models

# from uuidfield.fields import UUIDField
# from cache.mixins import CacheableMixin


class HashTag(models.Model):

    uid = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=60)
    network = models.ForeignKey(
        "networks.Network",
        related_name="hashtags",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )

    def __str__(self):
        return self.name

    # @property
    # def summarized(self):
    #     return {'uid': self.uid, 'name': self.name}

    # @property
    # def summarized_for_details(self):
    #     return {'name': self.name,
    #             'uid': self.uid,
    #             'offers': self.tags_offers.all().count(),
    #             'events': self.tags_events.all().count(),
    #             'posts': self.tags_posts.all().count(),
    #             'questions': self.tags_questions.all().count()}

    @property
    def get_posts(self):
        from posts.models import Post
        from django.contrib.contenttypes.models import ContentType

        uids = list(self.tags_posts.all().values_list("uid", flat=True))
        uids.extend(
            list(
                self.tags_comments.filter(
                    content_type=ContentType.objects.get_for_model(Post)
                ).values_list("content_uid", flat=True)
            )
        )
        return Post.objects.filter(uid__in=uids).distinct().order_by("-created")

    @property
    def get_comments(self):
        from generic.models import Comment

        uids = list(self.tags_comments.all().values_list("uid", flat=True))
        return Comment.objects.filter(uid__in=uids).distinct().order_by("-created")

    @property
    def get_issues(self):
        from issues.models import Issue
        from django.contrib.contenttypes.models import ContentType

        uids = list(self.issue_set.all().values_list("uid", flat=True))
        uids.extend(
            list(
                self.tags_comments.filter(
                    content_type=ContentType.objects.get_for_model(Issue)
                ).values_list("content_uid", flat=True)
            )
        )
        return Issue.objects.filter(uid__in=uids).distinct().order_by("-created")

    @property
    def get_todos(self):
        from issues.models import ToDo
        from django.contrib.contenttypes.models import ContentType

        uids = list(
            self.todo_set.filter(type=ToDo.Types.TODO.value).values_list(
                "uid", flat=True
            )
        )
        uids.extend(
            list(
                self.tags_comments.filter(
                    content_type=ContentType.objects.get_for_model(ToDo)
                ).values_list("content_uid", flat=True)
            )
        )
        return ToDo.objects.filter(uid__in=uids).distinct().order_by("-created")

    @property
    def get_customers(self):
        from issues.models import Customer
        from django.contrib.contenttypes.models import ContentType

        uids = list(self.customer_set.values_list("uid", flat=True))
        uids.extend(
            list(
                self.tags_comments.filter(
                    content_type=ContentType.objects.get_for_model(Customer)
                ).values_list("content_uid", flat=True)
            )
        )
        return Customer.objects.filter(uid__in=uids).distinct().order_by("-created")

    # def get_contents(self, content):
    #     if content == 'offers':
    #         return self.tags_offers.all().order_by('-created')
    #     elif content == 'events':
    #         return self.tags_events.all().order_by('-created')
    #     elif content == 'posts':
    #         return self.tags_posts.all().order_by('-created')
    #     elif content == 'questions':
    #         return self.tags_questions.all().order_by('-created')
    #     elif content == 'comments':
    #         return self.tags_comments.all().order_by('-created')
    #     return []
