from optparse import make_option

from django.core.management.base import BaseCommand, CommandError

from django.db.models import Q
from posts.feed_generator import FeedGenerator

from networks.models import Member, Network


class Command(BaseCommand):
    help = "Generate Post feed for active users and networks"
    option_list = (
        make_option(
            "--network",
            action="store",
            dest="timezone",
            help="Comma separated network uid",
        ),
        make_option(
            "--user",
            action="store",
            dest="user",
            default=None,
            help="Comma separated User id",
        ),
    )

    def handle(self, *args, **options):
        self.options = options
        self.members = None
        active_networks = Network.objects.filter(state=1).only(
            "uid", "admin", "pinned_post", "show_contents_from_period"
        )

        if self.options.get("network"):
            active_networks = active_networks.filter(
                uid__in=self.options.get("network").split(",")
            )

            if self.options.get("user"):
                self.members = Member.objects.filter(
                    user__pk__in=self.options.get("user").split(",")
                )

        for network in active_networks:
            plan = network.network_current_plan.first()
            if plan and plan.status in ["On Trial", "Paid"]:
                self._generate_feed_for_network(network)

    def _generate_feed_for_network(self, network):
        """Generate an cache post feeds for the given network"""
        feed_generator = FeedGenerator(network, members=self.members)
        feed_generator.generate()
