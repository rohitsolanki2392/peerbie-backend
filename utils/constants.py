"""Module to contain constant strings."""

# Slugs
BONUS_REWARD_SLUG = "bonus-rewards"


def get_reminders_last_sent_default():
    """Default value for json field."""
    return {"task_email": None, "start_day": None, "end_day": None, "no_tasks": None}
