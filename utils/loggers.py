import inspect

from datetime import date
from collections import Counter, defaultdict

from celery.messaging import establish_connection


import logging

logger = logging.getLogger("metrics")


class MetricsConfigurationError(Exception):
    pass


class Message(dict):
    """A simple dictionary extension that adds some information"""

    def __init__(self, activity, *args, **kwargs):
        self.activity = activity
        super(Message, self).__init__(*args, **kwargs)


def metric(fn):
    """Boilerplate for generating a bunch of metrics"""

    def wrapper(self, *args, **kwargs):
        # Call the wrapped method
        data = fn(self, *args, **kwargs)

        # Do the actual recording
        metric = self.create_metric(fn.__name__, **data)
        return self.record(metric)

    # Mark as metric
    setattr(wrapper, "is_metric", True)
    return wrapper


class MetricLogger(object):
    """Helper that abstracts the grudge of sending data to the logging
    database.
    """

    __connection = None

    def __init__(self, request=None, user=None):
        """Stores invariants during the request/response cycle to speed up in
        the case we are creating more than one metric in the cycle"""

        params = {}

        super(MetricLogger, self).__init__()

    @classmethod
    def get_metric_model(cls):
        klass = getattr(cls, "__metric_model__", None)
        if not klass:
            raise MetricsConfigurationError(
                "Subclasses of MetricLogger must \
                    define a __metric_model__ member."
            )
        return klass

    def create_metric(self, name, **kwargs):
        """Creates a metric of the type defined by the subclass, prepopulates
        it with the invariants and returns"""

        # initialize with the known parameters
        metric = Message(name)
        # metric.update(self.invariants)
        metric.update(kwargs)

        return metric

    #
    # Utility methods
    #
    @classmethod
    def get_metric_names(cls):
        """Returns a list of the metrics defined by this logger"""

        # Filter the metric methods
        def is_metric(member):
            return getattr(member, "is_metric", False)

        names = [name for name, method in inspect.getmembers(cls, is_metric)]

        # Return just the names
        return names

    #
    # Asynchronous magic
    #
    @classmethod
    def create_connection(cls):
        return establish_connection()

    @classmethod
    def default_exchange(cls):
        return cls.__name__

    @classmethod
    def define_queue(cls, exchange, name):
        from kombu import Queue

        metric_name = "%s:%s" % (cls.default_exchange(), name)
        return Queue(metric_name, exchange=exchange, routing_key=name)

    @classmethod
    def setup(cls):
        """Creates the exchange and a queue for each kind of metric. Returns a
        tuple (connection, channel, exchange)."""
        from kombu import Exchange

        # Start the connection
        connection = cls.create_connection()
        channel = connection.channel()
        exchange = Exchange(cls.default_exchange(), "direct", durable=True)

        return (connection, channel, exchange)

    def record(self, data):
        """Send a message to the message broker"""
        # Establish the connection
        connection, channel, exchange = self.setup()

        # Declare the queue
        unbound_queue = self.define_queue(exchange, data.activity)
        unbound_queue(channel).declare()

        # Push the data
        with connection.Producer(
            exchange=exchange, routing_key=data.activity
        ) as producer:
            producer.publish(data)

        connection.close()

    @classmethod
    def consume_metric(cls, name):
        """Fetch all messages in the queue for the specified metric"""

        # Establish the connection
        connection, channel, exchange = cls.setup()

        # Create a bound queue
        unbound_queue = cls.define_queue(exchange, name)
        queue = unbound_queue(channel)

        queue.declare()

        # Add all messages to the same list
        messages = []
        message = queue.get()
        while message:
            messages.append(message)
            message = queue.get()

        return messages

    def process_messages(self):
        """Must be overriden by subclasses"""
        raise NotImplementedError()


class VisitLogger(MetricLogger):
    """Easy logging for user visits"""

    @metric
    def visited(self, msg):
        return msg

    @metric
    def last_seen(self, msg):
        return msg

    @classmethod
    def process_messages(cls):
        """Processes the visited logs and create db entries"""
        from generic.models import Comment
        from posts.models import Post, refresh_post_cache

        logger.info("Starting logger: VisitLogger")

        metrics = cls.get_metric_names()
        post_visits = {}
        comment_visits = {}

        # Do this for every type of metric
        for metric_name in metrics:
            # Iterate over the messages
            for message in cls.consume_metric(metric_name):
                if message.payload["content_type"] == "Post":
                    if message.payload["content_uid"] not in post_visits:
                        post_visits[message.payload["content_uid"]] = []
                    if (
                        message.payload["username"]
                        not in post_visits[message.payload["content_uid"]]
                    ):
                        post_visits[message.payload["content_uid"]].append(
                            message.payload["username"]
                        )
                elif message.payload["content_type"] == "Comment":
                    if message.payload["content_uid"] not in comment_visits:
                        comment_visits[message.payload["content_uid"]] = []
                    if (
                        message.payload["username"]
                        not in comment_visits[message.payload["content_uid"]]
                    ):
                        comment_visits[message.payload["content_uid"]].append(
                            message.payload["username"]
                        )
                message.ack()

        for post_id, user_ids in post_visits.items():
            visited_user_ids = Post.visited_users.through.objects.filter(
                post_id=post_id
            ).values_list("user_id", flat=True)
            data_list = []
            for user_id in user_ids:
                if user_id not in visited_user_ids:
                    data_list.append(
                        Post.visited_users.through(user_id=user_id, post_id=post_id)
                    )

            if len(data_list):
                post_visit_list = Post.visited_users.through.objects.bulk_create(
                    data_list
                )
                data_list = []
                for post_visit in post_visit_list.select_related("post"):
                    if post_visit.post.uid not in data_list:
                        refresh_post_cache(post_visit.post)
                    else:
                        data_list.append(post_visit.post.uid)

        for comment_id, user_ids in comment_visits.items():
            visited_user_ids = Comment.visited_users.through.objects.filter(
                comment_id=comment_id
            ).values_list("user_id", flat=True)
            data_list = []
            for user_id in user_ids:
                if user_id not in visited_user_ids:
                    data_list.append(
                        Comment.visited_users.through(
                            user_id=user_id, comment_id=comment_id
                        )
                    )

            if len(data_list):
                Comment.visited_users.through.objects.bulk_create(data_list)
