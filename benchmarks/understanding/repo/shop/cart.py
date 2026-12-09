from .coupons import validate_coupon


def apply(cart_total, code):
    return cart_total * 0.9 if validate_coupon(code) else cart_total
