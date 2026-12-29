from django import template

register = template.Library()


@register.filter
def duration_display(seconds):
    """Format a lesson length in seconds as a short human label."""
    try:
        total = int(seconds)
    except (TypeError, ValueError):
        return ""

    if total <= 0:
        return ""

    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)

    if hours:
        if minutes:
            return f"{hours} hr {minutes} min"
        return f"{hours} hr"
    if minutes:
        return f"{minutes} min"
    return f"{secs} sec"
