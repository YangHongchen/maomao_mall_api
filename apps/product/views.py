"""商品模块 API。"""

from decimal import Decimal, ROUND_CEILING

from django.db import transaction
from django.db.models import Count, Prefetch, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.viewsets import ViewSet

from core.openapi import page_resp, resp
from core.response import error, page_success, success
from core.viewsets import BaseModelViewSet

from .filters import (
    ProductCategoryFilter,
    ProductCategorySpecFilter,
    ProductFilter,
    ProductImageFilter,
    ProductImageLibraryFilter,
    ProductSKUFilter,
    ProductSpecFilter,
    ProductTagFilter,
    ShippingTemplateFilter,
)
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
from .serializers import (
    AppProductCategorySerializer,
    AppProductDetailSerializer,
    AppProductListSerializer,
    CategorySpecSerializer,
    CategorySpecWriteSerializer,
    ProductCategorySerializer,
    ProductCategoryWriteSerializer,
    ProductDetailSerializer,
    ProductImageLibrarySerializer,
    ProductImageSerializer,
    ProductImageWriteSerializer,
    ProductListSerializer,
    ProductTagSerializer,
    ProductWriteSerializer,
    SKUListSerializer,
    SKUWriteSerializer,
    ShippingCalculateSerializer,
    ShippingTemplateSerializer,
    SpecSerializer,
    SpecWriteSerializer,
    StockUpdateSerializer,
)


def _positive_int(value, default: int, max_value: int | None = None) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    if number < 1:
        number = default
    if max_value is not None:
        number = min(number, max_value)
    return number


def _category_descendant_ids(category: ProductCategory) -> list[int]:
    ids = [category.id]
    children = ProductCategory.objects.filter(parent=category, is_deleted=0, is_active=True).only("id")
    for child in children:
        ids.extend(_category_descendant_ids(child))
    return ids


class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.IntegerField(min_value=0, max_value=2)


@extend_schema(tags=["App商品"])
class AppProductCategoryViewSet(ViewSet):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(summary="App/小程序分类查询", responses=resp("AppProductCategoryTree", AppProductCategorySerializer(many=True)))
    def list(self, request, *args, **kwargs):
        roots = ProductCategory.objects.filter(
            is_deleted=0,
            is_active=True,
            parent__isnull=True,
        ).order_by("sort", "id")
        return success(AppProductCategorySerializer(roots, many=True).data)


@extend_schema(tags=["App商品"])
class AppProductViewSet(ViewSet):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Product.objects.filter(
            is_deleted=0,
            status=Product.STATUS_ONLINE,
            category__is_deleted=0,
            category__is_active=True,
        ).select_related("category", "shipping_template").prefetch_related("tags")

    @extend_schema(
        summary="App/小程序商品分页列表",
        parameters=[
            OpenApiParameter("category", int, OpenApiParameter.QUERY, description="分类ID，传父级分类时包含子分类商品"),
            OpenApiParameter("pageNum", int, OpenApiParameter.QUERY, description="页码，默认1"),
            OpenApiParameter("pageSize", int, OpenApiParameter.QUERY, description="每页数量，默认10，最大50"),
            OpenApiParameter("keywords", str, OpenApiParameter.QUERY, description="商品标题/SPU编码关键词"),
        ],
        responses=page_resp("AppProductPage", AppProductListSerializer(many=True)),
    )
    def list(self, request, *args, **kwargs):
        page_num = _positive_int(request.query_params.get("pageNum"), 1)
        page_size = _positive_int(request.query_params.get("pageSize"), 10, max_value=50)
        qs = self.get_queryset()

        category_id = request.query_params.get("category")
        if category_id:
            category = ProductCategory.objects.filter(id=category_id, is_deleted=0, is_active=True).first()
            if not category:
                return page_success([], 0, page_num, page_size)
            qs = qs.filter(category_id__in=_category_descendant_ids(category))

        keywords = (request.query_params.get("keywords") or "").strip()
        if keywords:
            qs = qs.filter(Q(title__icontains=keywords) | Q(spu_code__icontains=keywords))

        qs = qs.distinct().order_by("-sort", "-id")
        total = qs.count()
        start = (page_num - 1) * page_size
        items = qs[start:start + page_size]
        data = AppProductListSerializer(items, many=True).data
        return page_success(data, total, page_num, page_size)

    @extend_schema(summary="App/小程序商品详情", responses=resp("AppProductDetailResult", AppProductDetailSerializer()))
    def retrieve(self, request, pk=None, *args, **kwargs):
        product = self.get_queryset().prefetch_related(
            Prefetch("specs", queryset=ProductSpec.objects.prefetch_related("values")),
            Prefetch("skus", queryset=ProductSKU.objects.filter(status=ProductSKU.STATUS_ON).prefetch_related("spec_values__spec")),
            Prefetch("images", queryset=ProductImage.objects.select_related("sku", "library_image").order_by("image_type", "sort", "id")),
        ).filter(id=pk).first()
        if not product:
            return error("商品不存在或已下架", code="C0404", status=404)
        return success(AppProductDetailSerializer(product).data)


@extend_schema(tags=["商品分类"])
class ProductCategoryViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductCategory.objects.filter(is_deleted=0).order_by("sort", "id")
    filterset_class = ProductCategoryFilter

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return ProductCategoryWriteSerializer
        return ProductCategorySerializer

    @extend_schema(summary="分类分页列表", responses=page_resp("ProductCategoryPage", ProductCategorySerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="分类树", responses=resp("ProductCategoryTree", ProductCategorySerializer(many=True)))
    @action(methods=["get"], detail=False, url_path="tree")
    def tree(self, request, *args, **kwargs):
        roots = ProductCategory.objects.filter(is_deleted=0, is_active=True, parent__isnull=True).order_by("sort", "id")
        return success(ProductCategorySerializer(roots, many=True).data)

    @extend_schema(summary="新增分类", request=ProductCategoryWriteSerializer)
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @extend_schema(summary="更新分类", request=ProductCategoryWriteSerializer)
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)


@extend_schema(tags=["商品标签"])
class ProductTagViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductTag.objects.filter(is_deleted=0).order_by("sort", "id")
    serializer_class = ProductTagSerializer
    filterset_class = ProductTagFilter

    @extend_schema(summary="标签分页列表", responses=page_resp("ProductTagPage", ProductTagSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


@extend_schema(tags=["分类规格模板"])
class ProductCategorySpecViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductCategorySpec.objects.filter(is_deleted=0).select_related("category").prefetch_related("values")
    filterset_class = ProductCategorySpecFilter

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return CategorySpecWriteSerializer
        return CategorySpecSerializer

    @extend_schema(summary="分类规格模板分页列表", responses=page_resp("CategorySpecPage", CategorySpecSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="新增分类规格模板", request=CategorySpecWriteSerializer)
    def create(self, request, *args, **kwargs):
        serializer = CategorySpecWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        spec = serializer.save()
        return success(CategorySpecSerializer(spec).data, msg="分类规格创建成功")

    @extend_schema(summary="更新分类规格模板", request=CategorySpecWriteSerializer)
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        serializer = CategorySpecWriteSerializer(self.get_object(), data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        spec = serializer.save()
        return success(CategorySpecSerializer(spec).data, msg="分类规格更新成功")


@extend_schema(tags=["运费模板"])
class ShippingTemplateViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ShippingTemplate.objects.filter(is_deleted=0).order_by("-is_default", "-id")
    serializer_class = ShippingTemplateSerializer
    filterset_class = ShippingTemplateFilter

    @extend_schema(summary="运费模板分页列表", responses=page_resp("ShippingTemplatePage", ShippingTemplateSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="计算运费", request=ShippingCalculateSerializer)
    @action(methods=["post"], detail=False, url_path="calculate")
    def calculate(self, request, *args, **kwargs):
        serializer = ShippingCalculateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        sku = ProductSKU.objects.select_related("product__shipping_template").filter(id=data["sku_id"]).first()
        if not sku:
            return error("SKU不存在", code="C0404", status=404)

        template = sku.product.shipping_template or ShippingTemplate.objects.filter(is_default=True, is_deleted=0, status=1).first()
        if not template:
            return success({"shipping_fee": "0.00", "is_free_shipping": True, "template_id": None})

        order_amount = data.get("order_amount") or Decimal("0")
        if template.free_threshold is not None and order_amount >= template.free_threshold:
            return success({"shipping_fee": "0.00", "is_free_shipping": True, "template_id": template.id})

        quantity = Decimal(data["quantity"])
        if template.charge_type == ShippingTemplate.CHARGE_BY_WEIGHT:
            charge_units = sku.weight_kg * quantity
        elif template.charge_type == ShippingTemplate.CHARGE_BY_VOLUME:
            charge_units = sku.volume_m3 * quantity
        else:
            charge_units = quantity

        fee = template.first_fee
        extra = max(charge_units - template.first_unit, Decimal("0"))
        if extra > 0 and template.additional_unit > 0:
            steps = (extra / template.additional_unit).quantize(Decimal("1"), rounding=ROUND_CEILING)
            fee += steps * template.additional_fee

        return success({
            "shipping_fee": f"{fee:.2f}",
            "is_free_shipping": False,
            "template_id": template.id,
            "template_name": template.name,
            "charge_units": f"{charge_units:.4f}",
        })


@extend_schema(tags=["商品管理"])
class ProductViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = Product.objects.filter(is_deleted=0)
    filterset_class = ProductFilter

    def get_queryset(self):
        qs = super().get_queryset().select_related("category", "shipping_template").prefetch_related("tags")
        if self.action in ["retrieve", "page_detail"]:
            qs = qs.prefetch_related(
                Prefetch("specs", queryset=ProductSpec.objects.prefetch_related("values")),
                Prefetch("skus", queryset=ProductSKU.objects.prefetch_related("spec_values__spec")),
                "images",
            )
        if self.action == "list":
            qs = qs.annotate(sku_count=Count("skus", distinct=True))
        return qs.distinct().order_by("-sort", "-id")

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return ProductWriteSerializer
        if self.action == "list":
            return ProductListSerializer
        return ProductDetailSerializer

    @extend_schema(
        summary="商品分页列表",
        parameters=[
            OpenApiParameter("keywords", str, OpenApiParameter.QUERY, description="标题/SPU编码关键词"),
            OpenApiParameter("category", int, OpenApiParameter.QUERY, description="分类ID"),
            OpenApiParameter("tag", int, OpenApiParameter.QUERY, description="标签ID"),
            OpenApiParameter("status", int, OpenApiParameter.QUERY, description="0草稿/1上架/2下架"),
            OpenApiParameter("price_min", float, OpenApiParameter.QUERY),
            OpenApiParameter("price_max", float, OpenApiParameter.QUERY),
        ],
        responses=page_resp("ProductPage", ProductListSerializer(many=True)),
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="创建商品（可含规格、SKU、图片、标签）", request=ProductWriteSerializer)
    def create(self, request, *args, **kwargs):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        product = self.get_queryset().get(id=product.id)
        return success(ProductDetailSerializer(product).data, msg="商品创建成功")

    @extend_schema(summary="商品详情", responses=resp("ProductDetailResult", ProductDetailSerializer()))
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(summary="更新商品（传 specs/skus/images 时整体替换对应子资源）", request=ProductWriteSerializer)
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = ProductWriteSerializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()
        product = self.get_queryset().get(id=product.id)
        return success(ProductDetailSerializer(product).data, msg="商品更新成功")

    @extend_schema(summary="批量删除商品")
    @action(methods=["delete"], detail=False, url_path="batch")
    def batch_delete(self, request, *args, **kwargs):
        ids = request.data.get("ids", [])
        if not ids:
            return error("请选择要删除的商品", code="A0400", status=400)
        Product.objects.filter(id__in=ids, is_deleted=0).update(is_deleted=1)
        return success(None, msg=f"成功删除 {len(ids)} 个商品")

    @extend_schema(summary="更新商品状态", request=StatusUpdateSerializer)
    @action(methods=["patch"], detail=True, url_path="status")
    def update_status(self, request, *args, **kwargs):
        serializer = StatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = self.get_object()
        product.status = serializer.validated_data["status"]
        product.save(update_fields=["status", "updated_at"])
        return success({"id": product.id, "status": product.status}, msg="商品状态已更新")

    @extend_schema(summary="商品详情页数据", responses=resp("ProductPageDetailResult", ProductDetailSerializer()))
    @action(methods=["get"], detail=True, url_path="page-detail")
    def page_detail(self, request, *args, **kwargs):
        return self.retrieve(request, *args, **kwargs)


@extend_schema(tags=["商品SKU"])
class ProductSKUViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductSKU.objects.select_related("product").prefetch_related("spec_values__spec")
    serializer_class = SKUListSerializer
    filterset_class = ProductSKUFilter

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return SKUWriteSerializer
        return SKUListSerializer

    @extend_schema(summary="SKU分页列表", responses=page_resp("SKUPage", SKUListSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="新增SKU", request=SKUWriteSerializer)
    def create(self, request, *args, **kwargs):
        serializer = SKUWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sku = serializer.save()
        return success(SKUListSerializer(sku).data, msg="SKU创建成功")

    @extend_schema(summary="更新SKU", request=SKUWriteSerializer)
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        serializer = SKUWriteSerializer(self.get_object(), data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        sku = serializer.save()
        return success(SKUListSerializer(sku).data, msg="SKU更新成功")

    def destroy(self, request, *args, **kwargs):
        sku = self.get_object()
        product = sku.product
        sku.delete()
        product.refresh_stats()
        return success(None, msg="SKU已删除")

    @extend_schema(summary="更新SKU库存", request=StockUpdateSerializer)
    @action(methods=["patch"], detail=True, url_path="stock")
    def update_stock(self, request, *args, **kwargs):
        serializer = StockUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            sku = ProductSKU.objects.select_for_update().select_related("product").get(id=self.get_object().id)
            if data["operation"] == "set":
                sku.stock = data["stock"]
            elif data["operation"] == "add":
                sku.stock += data["stock"]
            else:
                if sku.stock < data["stock"]:
                    return error("库存不足，不能扣减为负数", code="A0400", status=400)
                sku.stock -= data["stock"]
            sku.save(update_fields=["stock", "updated_at"])
            sku.product.refresh_stats()
        return success(SKUListSerializer(sku).data, msg="库存已更新")


@extend_schema(tags=["商品规格"])
class ProductSpecViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductSpec.objects.prefetch_related("values").order_by("sort", "id")
    serializer_class = SpecSerializer
    filterset_class = ProductSpecFilter

    @extend_schema(summary="规格分页列表", responses=page_resp("SpecPage", SpecSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(summary="新增规格及规格值", request=SpecWriteSerializer)
    def create(self, request, *args, **kwargs):
        product_id = request.data.get("product")
        if not product_id:
            return error("缺少 product 参数", code="A0400", status=400)
        product = Product.objects.filter(id=product_id, is_deleted=0).first()
        if not product:
            return error("商品不存在", code="C0404", status=404)
        serializer = SpecWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        values = data.pop("values", [])
        spec = ProductSpec.objects.create(product=product, **data)
        for idx, item in enumerate(values):
            value = item.get("value") if isinstance(item, dict) else item
            if value:
                ProductSpecValue.objects.create(spec=spec, value=str(value), sort=idx)
        return success(SpecSerializer(spec).data, msg="规格创建成功")


@extend_schema(tags=["商品图片"])
class ProductImageViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductImage.objects.select_related("product", "sku", "library_image").order_by("image_type", "sort", "id")
    filterset_class = ProductImageFilter

    def get_serializer_class(self):
        if self.action in ["create", "update", "partial_update"]:
            return ProductImageWriteSerializer
        return ProductImageSerializer

    @extend_schema(summary="商品图片分页列表", responses=page_resp("ProductImagePage", ProductImageSerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


@extend_schema(tags=["商品图片库"])
class ProductImageLibraryViewSet(BaseModelViewSet):
    authentication_classes = []
    permission_classes = []
    queryset = ProductImageLibrary.objects.filter(is_deleted=0).order_by("-id")
    serializer_class = ProductImageLibrarySerializer
    filterset_class = ProductImageLibraryFilter

    def get_queryset(self):
        return super().get_queryset().annotate(relation_count=Count("product_relations", distinct=True))

    @extend_schema(summary="图片库分页列表", responses=page_resp("ProductImageLibraryPage", ProductImageLibrarySerializer(many=True)))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)
