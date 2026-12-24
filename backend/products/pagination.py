
from rest_framework.pagination import PageNumberPagination


class ProductPagination(PageNumberPagination):

    # Number of products displayed on each page
    page_size = 5

    # Allows users to change page size using a query parameter
    page_size_query_param = 'page_size'

    # Maximum products allowed per page
    max_page_size = 20
