from django import template
from datetime import datetime

register = template.Library()

@register.filter
def timestamp(ts):
    """Format a UNIX timestamp (seconds) to 'Mon DD, YYYY'."""
    if not ts:
        return ''
    try:
        return datetime.fromtimestamp(ts).strftime('%b %d, %Y')
    except Exception:
        return ''

@register.filter
def money(cents):
    """Format cents as dollars with two decimals."""
    if cents is None:
        return ''
    try:
        return '{:.2f}'.format(cents / 100)
    except Exception:
        return ''