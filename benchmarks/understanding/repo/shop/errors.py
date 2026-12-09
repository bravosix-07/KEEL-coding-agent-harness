class ExpiredCouponError(Exception):
    """Raised when a coupon is past its expiry date."""


class LegacyCouponError(Exception):
    """Old error type, no longer raised anywhere."""
