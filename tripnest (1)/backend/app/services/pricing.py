from datetime import date, timedelta

from ..config import settings


def night_price(base_price: int, night: date) -> int:
    """Friday and Saturday nights cost more."""
    if night.weekday() in (4, 5):
        return round(base_price * (1 + settings.weekend_surcharge))
    return base_price


def nights_between(check_in: date, check_out: date) -> list[date]:
    return [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]


def stay_total(base_price: int, check_in: date, check_out: date) -> int:
    return sum(night_price(base_price, n) for n in nights_between(check_in, check_out))
