
from rest_framework import generics
from rest_framework.filters import SearchFilter
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.permissions import AllowAny
from .models import Product, Category
from .serializers import ProductSerializer, CategorySerializer
from .permissions import IsArtisanOrReadOnly
from .pagination import ProductPagination


# API to list all products and create new products
class ProductListCreateAPIView(generics.ListCreateAPIView):

    queryset = Product.objects.all().order_by('-created_at', '-id')
    serializer_class = ProductSerializer
    permission_classes = [IsArtisanOrReadOnly]

    # Search and filtering
    filter_backends = [SearchFilter, DjangoFilterBackend]
    search_fields = ['name', 'description']
    filterset_fields = ['category']

    # Enable pagination
    pagination_class = ProductPagination

    # Automatically assign the logged-in artisan as product owner
    def perform_create(self, serializer):
        serializer.save(artisan=self.request.user.profile)


# API to retrieve, update and delete individual products
class ProductDetailAPIView(generics.RetrieveUpdateDestroyAPIView):

    queryset = Product.objects.all().order_by('-created_at', '-id')
    serializer_class = ProductSerializer
    permission_classes = [IsArtisanOrReadOnly]



# API to list all product categories
class CategoryListAPIView(generics.ListAPIView):

    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
