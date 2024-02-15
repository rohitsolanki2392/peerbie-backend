from django.utils.translation import ugettext as _
from django.db.models import Sum

from posts.models import Post, Vote, PostAttachment
from generic.models import Welcome, Reminder, Like, Section
from utils.cache.utils import cached
from network_settings.models import Role, Department
from geo.models import City
from users.models import get_user_full_name
from api.serializers import BaseModelSerializer
from issues.models import ToDo


class CategorySerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "serviceCategory": obj.service_category,
            "name": obj.name,
            "slug": obj.slug,
        }


class ChoiceSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    # @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "choice": obj.choice,
            "votes": obj.votes,
            "order": obj.order,
            "percentage": self.get_percentage(obj),
        }

    def get_percentage(self, obj):
        if obj.votes:
            sum_of_votes = obj.post.choices.aggregate(sum_votes=Sum("votes"))[
                "sum_votes"
            ]
            return (float(obj.votes) / float(sum_of_votes)) * 100
        return 0


class VoteSerializer(BaseModelSerializer):
    def _summarized(self, obj):
        data = self._simplified(obj)
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "user": obj.user_id,
            "created": obj.created,
            "choice": ChoiceSerializer(obj.choice).data,
        }


class PostSerializer(BaseModelSerializer):
    def _summarized(self, obj):

        data = {
            "my_relations": self.get_my_relations(obj),
            "new_post": self.check_new_post(obj),
        }

        data.update(obj.get_serialized_data)
        # data.update(self.get_members_info(obj))
        data.update(self.generic_info(obj))
        if not obj.summarized or "counts" not in obj.summarized:
            obj.update_related_counts
        if "todolist" in obj.summarized["counts"]:
            todolist = obj.summarized["counts"].pop("todolist")
            if "todolist" in data:
                data["todolist"].update(todolist)
        if "project" in obj.summarized["counts"]:
            project = obj.summarized["counts"].pop("project")
            if "project" in data:
                data["project"].update(project)
                count = 0
                section_projects = Section.objects.filter(
                    network=obj.network, project=obj.project
                )
                for section in section_projects:
                    if (
                        section.todos.count()
                        == section.todos.filter(status=ToDo.Status.CLOSED.value).count()
                    ):
                        count += 1
                data["project"]["section"] = {
                    "total": section_projects.count(),
                    "closed": count,
                }
        data.update(obj.summarized.get("counts", {}))
        if obj.section_id:
            data["section"] = {
                "uid": obj.section.uid,
                "name": obj.section.name,
                "closed": obj.section.todos.filter(
                    status=ToDo.Status.CLOSED.value
                ).count(),
                "total": obj.section.todos.count(),
            }
        if not data.get("attachment_details"):
            data["attachment_details"] = obj.attachment_details
        return data

    @cached(timeout=1800)
    def generic_info(self, obj):
        data = obj.get_serialized_data
        data["created"] = obj.created
        data["starts"] = obj.starts
        data["ends"] = obj.ends
        data["welcome_count"] = None
        if self.get_welcome_count(obj):
            data["welcome_count"] = self.get_welcome_count(obj)
        data["votes_formatted"] = self.get_votes_formatted(obj)
        data["likes_count"] = self.get_likes_count(obj)
        data["state"] = obj.States.to_slug(obj.state)
        data["view_count"] = obj.visited_users.all().count()
        if not obj.summarized or "counts" not in obj.summarized:
            obj.update_related_counts
        if "todolist" in obj.summarized["counts"]:
            todolist = obj.summarized["counts"].pop("todolist")
            if "todolist" in data:
                data["todolist"].update(todolist)
        if "project" in obj.summarized["counts"]:
            project = obj.summarized["counts"].pop("project")
            if "project" in data:
                data["project"].update(project)
        data.update(obj.summarized.get("counts", {}))
        return data

    @cached
    def _simplified(self, obj):
        return {
            "uid": obj.uid,
            "author": obj.get_author,
            "network": obj.network_id,
            "channel": obj.channel.simplified if obj.channel_id else None,
            "share_url": obj.share_url,
            "title": obj.title,
            "body": obj.body,
            "custom_privacy": obj.formatted_custom_privacy,
            "content_privacy": obj.content_privacy,
            "created": obj.created,
        }

    def check_new_post(self, obj):
        if (
            self.member
            and self.member.posts_last_seen
            and self.member.posts_last_seen < obj.modified
        ):
            return True
        return False
        # return True if getattr(obj, 'posts_last_seen', False) else False

    def get_welcome_count(self, obj):
        if obj.welcome_post:
            if obj.attachments.filter(
                type=PostAttachment.AttachmentTypes.MEMBER.value
            ).exists():

                if (
                    Welcome.objects.filter(
                        user=self.user,
                        content_uid__in=obj.attachments.filter(
                            type=PostAttachment.AttachmentTypes.MEMBER.value
                        ).values_list("member_id"),
                    )
                    .values("uid")
                    .first()
                ):
                    setattr(
                        obj,
                        "rel_welcome",
                        Welcome.objects.filter(
                            user=self.user,
                            content_uid__in=obj.attachments.filter(
                                type=PostAttachment.AttachmentTypes.MEMBER.value
                            ).values_list("member_id"),
                        )
                        .values("uid")
                        .first()["uid"],
                    )

                content = (
                    obj.attachments.filter(
                        type=PostAttachment.AttachmentTypes.MEMBER.value
                    )
                    .select_related("member")
                    .only("member__uid")
                    .first()
                )
                member = content.member
                rel_welcome = getattr(obj, "rel_welcome", None)
                if rel_welcome:
                    welcome = (
                        Welcome.for_content(member)
                        .exclude(uid=rel_welcome)
                        .select_related("user")
                        .only("user__username", "user__first_name", "user__last_name")
                        .first()
                    )
                    if welcome:
                        return {
                            "user": get_user_full_name(welcome.user),
                            "count": Welcome.for_content(member).count(),
                        }
                return {"count": Welcome.for_content(member).count()}
        return None

    def get_my_relations(self, obj):
        d = self.get_vote_and_choice(obj)
        if d:
            setattr(obj, "rel_vote", d["vote"])
            setattr(obj, "rel_choice", d["choice"])
        setattr(obj, "rel_reminder", self.get_reminder(obj))
        setattr(obj, "rel_like", self.get_like(obj))

        return {
            "rsvp": getattr(obj, "rel_rsvp", None),
            "like": getattr(obj, "rel_like", None),
            "flagged": getattr(obj, "rel_flagged", None),
            "attending": getattr(obj, "rel_rsvp_attend", None),
            "welcome": getattr(obj, "rel_welcome", None),
            "vote": getattr(obj, "rel_vote", None),
            "choice": getattr(obj, "rel_choice", None),
            "muted": getattr(obj, "rel_muted", None),
            "reminder": getattr(obj, "rel_reminder", None),
        }

    def get_vote_and_choice(self, obj):
        if obj.type == Post.Types.QUESTION.value:
            data = (
                Vote.objects.filter(user=self.user, choice__post=obj)
                .values("uid", "choice_id")
                .first()
            )
            if data:
                return {"vote": data["uid"], "choice": data["choice_id"]}
        return None

    def get_like(self, obj):
        if Like.objects.filter(user=self.user, post=obj).values("uid").first():
            return (
                Like.objects.filter(user=self.user, post=obj)
                .values("uid")
                .first()["uid"]
            )
        return None

    def get_reminder(self, obj):
        if Reminder.for_content(obj).filter(user=self.user).exists():
            return (
                Reminder.for_content(obj)
                .filter(user=self.user)
                .values("uid")
                .first()["uid"]
            )
        return None

    def get_likes_count(self, obj):
        if not obj.likes.count():
            return {"count": 0}
        rel_like = getattr(obj, "rel_like", None)
        if rel_like:
            like = (
                obj.likes.exclude(uid=rel_like)
                .select_related("user")
                .only("user__username", "user__first_name", "user__last_name")
                .first()
            )
            if like:
                return {
                    "user": get_user_full_name(like.user),
                    "count": obj.likes.count(),
                }
        else:
            like = (
                obj.likes.select_related("user")
                .only("user__username", "user__first_name", "user__last_name")
                .first()
            )
            if like:
                return {
                    "user": get_user_full_name(like.user),
                    "count": obj.likes.count(),
                }
        return {"count": obj.likes.count()}

    @cached
    def get_votes_formatted(self, obj):
        if obj.type == Post.Types.QUESTION.value:
            votes = obj.choices.aggregate(sum_votes=Sum("votes"))["sum_votes"]
            if votes == 1:
                formatted_value = _("%s Vote") % votes
            else:
                formatted_value = _("%s Votes") % votes
            if obj.content_privacy:
                content_privacy = obj.content_privacy
                if content_privacy.get("role"):
                    role = content_privacy.get("role")
                    if Role.objects.filter(slug=role).exists():
                        role = (
                            Role.objects.filter(slug=role)
                            .values("name")
                            .first()["name"]
                        )
                    else:
                        role = role.title()
                    formatted_value += _(" - Open to %s") % role
                elif content_privacy.get("department"):
                    department = (
                        Department.objects.filter(uid=content_privacy.get("department"))
                        .values("name")
                        .first()["name"]
                        if Department.objects.filter(
                            uid=content_privacy.get("department")
                        ).exists()
                        else None
                    )
                    formatted_value += _(" - Open to %s") % department
                elif content_privacy.get("classmates"):
                    year, *department = content_privacy.get("classmates").split("-")
                    department = "-".join(department)
                    department = (
                        Department.objects.filter(uid=department)
                        .values("name")
                        .first()["name"]
                        if Department.objects.filter(uid=department).exists()
                        else None
                    )
                    year_department = "%s-%s" % (year, department)
                    formatted_value += _(" - Open to %s") % year_department
                elif content_privacy.get("location"):
                    location_uid = content_privacy.get("location")
                    location = (
                        City.objects.filter(uid=location_uid)
                        .values("name")
                        .first()["name"]
                        if City.objects.filter(uid=location_uid).exists()
                        else None
                    )
                    formatted_value += _(" - Open to %s") % location
            elif obj.channel_id:
                formatted_value = _("%(vote)s Votes - Open to %(channel)s") % {
                    "vote": votes,
                    "channel": obj.channel.name,
                }
            else:
                if obj.custom_privacy:
                    formatted_value = _("%s Votes - Open to you") % votes
                else:
                    formatted_value = _("%s Votes - Open to everyone") % votes
            return formatted_value
        return None
