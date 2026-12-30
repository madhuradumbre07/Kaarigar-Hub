
from django.urls import path

from .views import (
    ProductDetailAPIView,
    ProductListCreateAPIView,
    CategoryListAPIView,
)

urlpatterns = [
    path(
        'categories/',
        CategoryListAPIView.as_view(),
        name='category-list'
    ),
    path(
        '',
        ProductListCreateAPIView.as_view(),
        name='product-list-create'
    ),
    path(
        '<int:pk>/',
        ProductDetailAPIView.as_view(),
        name='product-detail'
    ),
]
