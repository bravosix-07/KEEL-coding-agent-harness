def page_count(total_items, page_size):
    """Number of pages needed to show total_items."""
    return total_items // page_size


def get_page(items, page, page_size):
    """Return the items on a 1-based page."""
    start = page * page_size
    return items[start:start + page_size]
