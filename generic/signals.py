from concurrent.futures import ThreadPoolExecutor
from django.db.models.signals import m2m_changed
from django.dispatch import receiver
from .models import Comment
from personal_ai.task import CommentMentionProcessor

# processing_lock = threading.Lock()
executor = ThreadPoolExecutor(max_workers=4)
processed_comments = set()

def process_mentions_async(comment):
    try:
        if comment in processed_comments:
            return
        processed_comments.add(comment) 
        processor = CommentMentionProcessor(comment)
        processor.process_mentions()
    except Exception as e:
        print(f" Error in CommentMentionProcessor: {str(e)}")

@receiver(m2m_changed, sender=Comment.mentioned_users.through)
def handle_mentioned_users_change(sender, instance, action, **kwargs):
    if action == "post_add":
        if instance not in processed_comments:
           executor.submit(process_mentions_async, instance)
