def page_count(total_items, page_size):
    return -(-total_items // page_size)


def get_page(items, page, page_size):
    start = (page - 1) * page_size
    return items[start:start + page_size]
