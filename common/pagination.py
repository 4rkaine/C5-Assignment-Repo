from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    """Keyset pagination: constant cost at any depth, unlike offset pages."""
    ordering = ("-id",)  # id rises with created_at; cheaper than a two-column sort
    page_size_query_param = "page_size"
    max_page_size = 200
