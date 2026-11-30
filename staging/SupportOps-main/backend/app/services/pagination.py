import math


MAX_PAGE_SIZE = 100


def normalize_pagination(
    page: int,
    page_size: int,
) -> tuple[int, int]:
    return max(page, 1), min(max(page_size, 1), MAX_PAGE_SIZE)


def total_pages(
    total: int,
    page_size: int,
) -> int:
    if total <= 0:
        return 0

    return math.ceil(total / page_size)
