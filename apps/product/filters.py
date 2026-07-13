"""商品模块过滤器。"""

from django.db.models import Q
from django_filters import rest_framework as filters

from .models import (
    Product,
    ProductCategory,
    ProductCategorySpec,
    ProductImage,
    ProductImageLibrary,
    ProductSKU,
    ProductSpec,
    ProductTag,
    ShippingTemplate,
)


class ProductCategoryFilter(filters.FilterSet):
    name = filters.CharFilter(lookup_expr="icontains")
    level = filters.NumberFilter()
    is_active = filters.BooleanFilter()

    class Meta:
        model = ProductCategory
        fields = ["name", "level", "is_active", "parent"]


class ProductFilter(filters.FilterSet):
    keywords = filters.CharFilter(method="filter_keywords")
    category = filters.NumberFilter(field_name="category_id")
    status = filters.NumberFilter()
    tag = filters.NumberFilter(field_name="tags__id")
    is_recommended = filters.BooleanFilter()
    is_large_item = filters.BooleanFilter()
    need_install = filters.BooleanFilter()
    price_min = filters.NumberFilter(field_name="price_min", lookup_expr="gte")
    price_max = filters.NumberFilter(field_name="price_max", lookup_expr="lte")

    class Meta:
        model = Product
        fields = ["keywords", "category", "status", "tag", "is_recommended", "is_large_item", "need_install"]

    def filter_keywords(self, queryset, name, value):
        return queryset.filter(Q(title__icontains=value) | Q(spu_code__icontains=value))


class ProductSKUFilter(filters.FilterSet):
    product = filters.NumberFilter(field_name="product_id")
    status = filters.NumberFilter()
    sku_code = filters.CharFilter(lookup_expr="icontains")
    price_min = filters.NumberFilter(field_name="price", lookup_expr="gte")
    price_max = filters.NumberFilter(field_name="price", lookup_expr="lte")

    class Meta:
        model = ProductSKU
        fields = ["product", "status", "sku_code"]


class ProductTagFilter(filters.FilterSet):
    name = filters.CharFilter(lookup_expr="icontains")
    status = filters.NumberFilter()

    class Meta:
        model = ProductTag
        fields = ["name", "status"]


class ProductCategorySpecFilter(filters.FilterSet):
    category = filters.NumberFilter(field_name="category_id")
    name = filters.CharFilter(lookup_expr="icontains")
    status = filters.NumberFilter()

    class Meta:
        model = ProductCategorySpec
        fields = ["category", "name", "status"]


class ProductSpecFilter(filters.FilterSet):
    product = filters.NumberFilter(field_name="product_id")
    name = filters.CharFilter(lookup_expr="icontains")

    class Meta:
        model = ProductSpec
        fields = ["product", "name"]


class ProductImageFilter(filters.FilterSet):
    product = filters.NumberFilter(field_name="product_id")
    sku = filters.NumberFilter(field_name="sku_id")
    image_type = filters.NumberFilter()

    class Meta:
        model = ProductImage
        fields = ["product", "sku", "image_type"]


class ProductImageLibraryFilter(filters.FilterSet):
    keywords = filters.CharFilter(method="filter_keywords")
    source = filters.CharFilter()

    class Meta:
        model = ProductImageLibrary
        fields = ["keywords", "source"]

    def filter_keywords(self, queryset, name, value):
        return queryset.filter(Q(name__icontains=value) | Q(url__icontains=value))


class ShippingTemplateFilter(filters.FilterSet):
    name = filters.CharFilter(lookup_expr="icontains")
    status = filters.NumberFilter()
    charge_type = filters.NumberFilter()

    class Meta:
        model = ShippingTemplate
        fields = ["name", "status", "charge_type", "is_default"]
