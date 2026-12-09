from datetime import date
from .errors import ExpiredCouponError


def validate_coupon(code, today=None):
    """Check a coupon code against the active table; expired coupons raise."""
    today = today or date.today()
    expiry = ACTIVE.get(code)
    if expiry is None:
        return False
    if expiry < today:
        raise ExpiredCouponError(code)
    return True


ACTIVE = {"SPRING10": date(2099, 1, 1)}
