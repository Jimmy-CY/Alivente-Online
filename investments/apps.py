from django.apps import AppConfig


class InvestmentsConfig(AppConfig):
    """RB06, 21 Dec 2026 - Investments: the Share Tracker, under Compliance
    (its own INVESTMENTS tab) and in the Alivente app. Behind its own pair,
    can_access_investments / can_edit_investments."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'investments'
    verbose_name = 'Investments'
