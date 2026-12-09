def check_coupon_format(code):
    """Only checks the shape of a code (length and characters); never expiry."""
    return len(code) == 8 and code.isalnum()
