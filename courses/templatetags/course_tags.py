from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def price_display(value):
    """Format a course price for display, using whole dollars when possible."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return value

    if amount == 0:
        return "Free"
    if amount == amount.to_integral_value():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"
