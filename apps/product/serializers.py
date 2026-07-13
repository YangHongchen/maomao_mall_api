"""商品模块序列化器。"""

from decimal import Decimal

from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.serializers import StandardModelSerializer

from .models import (
    Product,
    ProductCategory,
    ProductCategorySpec,
    ProductCategorySpecValue,
    ProductImage,
    ProductImageLibrary,
    ProductSKU,
    ProductSKUSpecValue,
    ProductSpec,
    ProductSpecValue,
    ProductTag,
    ShippingTemplate,
)


class ProductCategorySerializer(StandardModelSerializer):
    children = serializers.SerializerMethodField()

    class Meta:
        model = ProductCategory
        fields = [
            "id", "name", "parent", "level", "sort", "icon",
            "is_active", "children", "created_at", "updated_at",
        ]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_children(self, obj):
        if not hasattr(obj, "prefetched_children"):
            qs = obj.children.filter(is_deleted=0, is_active=True).order_by("sort", "id")
        else:
            qs = obj.prefetched_children
        return ProductCategorySerializer(qs, many=True, context=self.context).data


class AppProductCategorySerializer(StandardModelSerializer):
    children = serializers.SerializerMethodField()

    class Meta:
        model = ProductCategory
        fields = ["id", "name", "parent", "level", "sort", "icon", "children"]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_children(self, obj):
        qs = obj.children.filter(is_deleted=0, is_active=True).order_by("sort", "id")
        return AppProductCategorySerializer(qs, many=True, context=self.context).data


class ProductCategoryWriteSerializer(StandardModelSerializer):
    class Meta:
        model = ProductCategory
        fields = ["id", "name", "parent", "level", "sort", "icon", "is_active"]

    def validate(self, attrs):
        parent = attrs.get("parent") or getattr(self.instance, "parent", None)
        if parent and parent.level >= 3:
            raise serializers.ValidationError("分类最多支持三级")
        if parent and not attrs.get("level"):
            attrs["level"] = parent.level + 1
        return attrs


class ProductTagSerializer(StandardModelSerializer):
    class Meta:
        model = ProductTag
        fields = ["id", "name", "color", "sort", "status", "created_at", "updated_at"]


class CategorySpecValueSerializer(StandardModelSerializer):
    class Meta:
        model = ProductCategorySpecValue
        fields = ["id", "value", "sort"]


class CategorySpecSerializer(StandardModelSerializer):
    values = CategorySpecValueSerializer(many=True, read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = ProductCategorySpec
        fields = [
            "id", "category", "category_name", "name", "sort", "status",
            "values", "created_at", "updated_at",
        ]


class CategorySpecWriteSerializer(StandardModelSerializer):
    values = serializers.ListField(child=serializers.JSONField(), required=False, default=list)

    class Meta:
        model = ProductCategorySpec
        fields = ["id", "category", "name", "sort", "status", "values"]

    def validate(self, attrs):
        category = attrs.get("category") or getattr(self.instance, "category", None)
        name = attrs.get("name") or getattr(self.instance, "name", "")
        qs = ProductCategorySpec.objects.filter(category=category, name=name, is_deleted=0)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if category and name and qs.exists():
            raise serializers.ValidationError("当前分类下规格名称已存在")
        return attrs

    def _replace_values(self, spec, values):
        spec.values.all().delete()
        for idx, item in enumerate(values or []):
            if isinstance(item, dict):
                value = item.get("value")
                sort = item.get("sort", idx)
            else:
                value = item
                sort = idx
            if value is not None and str(value).strip():
                ProductCategorySpecValue.objects.create(spec=spec, value=str(value).strip(), sort=sort)

    def create(self, validated_data):
        values = validated_data.pop("values", [])
        spec = ProductCategorySpec.objects.create(**validated_data)
        self._replace_values(spec, values)
        return spec

    def update(self, instance, validated_data):
        values = validated_data.pop("values", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if values is not None:
            self._replace_values(instance, values)
        return instance


class ShippingTemplateSerializer(StandardModelSerializer):
    class Meta:
        model = ShippingTemplate
        fields = [
            "id", "name", "charge_type", "first_unit", "first_fee",
            "additional_unit", "additional_fee", "free_threshold",
            "is_default", "status", "created_at", "updated_at",
        ]


class SpecValueSerializer(StandardModelSerializer):
    class Meta:
        model = ProductSpecValue
        fields = ["id", "value", "sort"]


class SpecSerializer(StandardModelSerializer):
    values = SpecValueSerializer(many=True, read_only=True)

    class Meta:
        model = ProductSpec
        fields = ["id", "product", "name", "sort", "values"]


class SpecWriteSerializer(serializers.Serializer):
    id = serializers.IntegerField(required=False)
    name = serializers.CharField(max_length=64)
    sort = serializers.IntegerField(required=False, default=0)
    values = serializers.ListField(child=serializers.JSONField(), required=False, default=list)


class ProductImageSerializer(StandardModelSerializer):
    library_image_url = serializers.CharField(source="library_image.url", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)

    class Meta:
        model = ProductImage
        fields = [
            "id", "product", "product_title", "sku", "library_image", "library_image_url",
            "image_type", "url", "sort", "is_cover", "created_at",
        ]


class ProductImageLibrarySerializer(StandardModelSerializer):
    relation_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProductImageLibrary
        fields = [
            "id", "url", "name", "source", "mime_type", "size",
            "relation_count", "created_at", "updated_at",
        ]


def ensure_image_library(url: str, *, name: str = "", source: str = ProductImageLibrary.SOURCE_PRODUCT) -> ProductImageLibrary | None:
    """确保 URL 进入图片库；商品保存和图片接口共用。"""
    if not url:
        return None
    image_name = (name or url.rsplit("/", 1)[-1])[:255]
    image, _ = ProductImageLibrary.objects.update_or_create(
        url=url,
        defaults={
            "name": image_name,
            "source": source,
            "is_deleted": 0,
        },
    )
    return image


def sync_sku_image_relation(sku: ProductSKU) -> None:
    """SKU 图片字段变更时，同步商品图片库和 SKU 图片关系。"""
    if not sku.image:
        ProductImage.objects.filter(sku=sku, image_type=ProductImage.TYPE_SKU).delete()
        return

    library_image = ensure_image_library(sku.image)
    qs = ProductImage.objects.filter(sku=sku, image_type=ProductImage.TYPE_SKU).order_by("id")
    image = qs.first()
    if image is None:
        ProductImage.objects.create(
            product=sku.product,
            library_image=library_image,
            url=sku.image,
            sort=sku.sort,
            is_cover=False,
            image_type=ProductImage.TYPE_SKU,
            sku=sku,
        )
        return

    image.product = sku.product
    image.library_image = library_image
    image.url = sku.image
    image.sort = sku.sort
    image.save(update_fields=["product", "library_image", "url", "sort"])
    qs.exclude(id=image.id).delete()


class ProductImageWriteSerializer(StandardModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "product", "sku", "library_image", "image_type", "url", "sort", "is_cover"]
        extra_kwargs = {"library_image": {"required": False, "allow_null": True}}

    def _attach_library_image(self, validated_data):
        library_image = ensure_image_library(validated_data.get("url", ""))
        if library_image:
            validated_data["library_image"] = library_image
        return validated_data

    def create(self, validated_data):
        return super().create(self._attach_library_image(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._attach_library_image(validated_data))


class SKUSpecValueSerializer(StandardModelSerializer):
    spec_id = serializers.IntegerField(source="spec.id", read_only=True)
    spec_name = serializers.CharField(source="spec.name", read_only=True)

    class Meta:
        model = ProductSpecValue
        fields = ["id", "spec_id", "spec_name", "value", "sort"]


class SKUListSerializer(StandardModelSerializer):
    product_title = serializers.CharField(source="product.title", read_only=True)
    spec_values = SKUSpecValueSerializer(many=True, read_only=True)

    class Meta:
        model = ProductSKU
        fields = [
            "id", "product", "product_title", "sku_code", "spec_snapshot",
            "spec_values", "price", "original_price", "cost_price",
            "stock", "stock_warning", "weight_kg", "volume_m3",
            "image", "status", "sort", "created_at", "updated_at",
        ]


def normalize_spec_values(spec_values: dict | None) -> dict[str, str]:
    """Normalize SKU spec snapshot for validation and comparison."""
    result: dict[str, str] = {}
    for spec_name, value in (spec_values or {}).items():
        name = str(spec_name).strip()
        text = "" if value is None else str(value).strip()
        if name and text:
            result[name] = text
    return result


class SKUWriteSerializer(StandardModelSerializer):
    spec_value_ids = serializers.ListField(child=serializers.IntegerField(), required=False, write_only=True)
    spec_values = serializers.DictField(required=False, write_only=True)

    class Meta:
        model = ProductSKU
        fields = [
            "id", "product", "sku_code", "spec_value_ids", "spec_values",
            "price", "original_price", "cost_price", "stock", "stock_warning",
            "weight_kg", "volume_m3", "image", "status", "sort",
        ]
        extra_kwargs = {"product": {"required": False}}

    def _product_specs(self, product):
        return list(product.specs.prefetch_related("values").all())

    def _resolve_spec_values(self, product, spec_values: dict | None) -> tuple[list[int], dict[str, str]]:
        snapshot = normalize_spec_values(spec_values)
        specs = self._product_specs(product)
        if not specs:
            if snapshot:
                raise serializers.ValidationError({"spec_values": "请先在商品规格中维护规格和值，再创建多规格SKU"})
            return [], {}

        spec_names = [spec.name for spec in specs]
        unknown_names = [name for name in snapshot if name not in spec_names]
        if unknown_names:
            raise serializers.ValidationError({"spec_values": f"规格不存在：{', '.join(unknown_names)}"})

        missing_names = [name for name in spec_names if not snapshot.get(name)]
        if missing_names:
            raise serializers.ValidationError({"spec_values": f"SKU必须选择完整规格：{', '.join(missing_names)}"})

        ids: list[int] = []
        normalized_snapshot: dict[str, str] = {}
        for spec in specs:
            value_text = snapshot[spec.name]
            spec_value = next((item for item in spec.values.all() if item.value == value_text), None)
            if spec_value is None:
                raise serializers.ValidationError({"spec_values": f"规格「{spec.name}」不存在值「{value_text}」"})
            ids.append(spec_value.id)
            normalized_snapshot[spec.name] = value_text
        return ids, normalized_snapshot

    def _resolve_spec_value_ids(self, product, spec_value_ids: list[int] | None) -> tuple[list[int], dict[str, str]]:
        ids = [int(item) for item in (spec_value_ids or [])]
        specs = self._product_specs(product)
        if not specs:
            if ids:
                raise serializers.ValidationError({"spec_value_ids": "该商品未维护规格，不能绑定规格值"})
            return [], {}
        if not ids:
            raise serializers.ValidationError({"spec_value_ids": "SKU必须选择完整规格"})

        values = list(ProductSpecValue.objects.select_related("spec").filter(id__in=ids, spec__product=product))
        if len(values) != len(set(ids)):
            raise serializers.ValidationError({"spec_value_ids": "规格值不存在或不属于该商品"})
        value_by_spec = {item.spec.name: item for item in values}
        missing_names = [spec.name for spec in specs if spec.name not in value_by_spec]
        if missing_names:
            raise serializers.ValidationError({"spec_value_ids": f"SKU必须选择完整规格：{', '.join(missing_names)}"})
        if len(value_by_spec) != len(values):
            raise serializers.ValidationError({"spec_value_ids": "同一个规格只能选择一个规格值"})
        ordered_values = [value_by_spec[spec.name] for spec in specs]
        return [item.id for item in ordered_values], {item.spec.name: item.value for item in ordered_values}

    def _check_duplicate_spec_combination(self, product, snapshot: dict[str, str], instance=None) -> None:
        if not snapshot:
            return
        normalized = normalize_spec_values(snapshot)
        qs = product.skus.all()
        if instance is not None:
            qs = qs.exclude(id=instance.id)
        for sku in qs.only("id", "sku_code", "spec_snapshot"):
            if normalize_spec_values(sku.spec_snapshot) == normalized:
                raise serializers.ValidationError({"spec_values": f"规格组合已存在于SKU「{sku.sku_code}」"})

    def create(self, validated_data):
        spec_value_ids = validated_data.pop("spec_value_ids", None)
        spec_values = validated_data.pop("spec_values", None)
        product = validated_data["product"]
        if spec_values is not None:
            spec_value_ids, spec_snapshot = self._resolve_spec_values(product, spec_values)
        else:
            spec_value_ids, spec_snapshot = self._resolve_spec_value_ids(product, spec_value_ids)
        validated_data["spec_snapshot"] = spec_snapshot
        self._check_duplicate_spec_combination(product, spec_snapshot)
        sku = ProductSKU.objects.create(**validated_data)
        if spec_value_ids:
            sku.spec_values.set(spec_value_ids)
        sync_sku_image_relation(sku)
        product.refresh_stats()
        return sku

    def update(self, instance, validated_data):
        spec_value_ids = validated_data.pop("spec_value_ids", None)
        spec_values = validated_data.pop("spec_values", None)
        product = validated_data.get("product", instance.product)
        if spec_values is not None:
            spec_value_ids, spec_snapshot = self._resolve_spec_values(product, spec_values)
            self._check_duplicate_spec_combination(product, spec_snapshot, instance=instance)
            instance.spec_snapshot = spec_snapshot
        elif spec_value_ids is not None:
            spec_value_ids, spec_snapshot = self._resolve_spec_value_ids(product, spec_value_ids)
            self._check_duplicate_spec_combination(product, spec_snapshot, instance=instance)
            instance.spec_snapshot = spec_snapshot
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if spec_value_ids is not None:
            instance.spec_values.set(spec_value_ids)
        sync_sku_image_relation(instance)
        instance.product.refresh_stats()
        return instance


class ProductListSerializer(StandardModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    tag_names = serializers.SerializerMethodField()
    sku_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "spu_code", "title", "subtitle", "category", "category_name",
            "brand_name", "unit", "main_image", "price_min", "price_max",
            "stock_total", "sales_count", "status", "is_recommended",
            "is_large_item", "need_install", "delivery_days", "sort",
            "tag_names", "sku_count", "created_at", "updated_at",
        ]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_tag_names(self, obj):
        return [tag.name for tag in obj.tags.all()]


class AppProductListSerializer(StandardModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    tag_names = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id", "spu_code", "title", "subtitle", "category", "category_name",
            "brand_name", "unit", "main_image", "price_min", "price_max",
            "stock_total", "sales_count", "is_recommended", "is_large_item",
            "need_install", "delivery_days", "tag_names",
        ]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_tag_names(self, obj):
        return [tag.name for tag in obj.tags.all()]


class ProductDetailSerializer(StandardModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    tags = ProductTagSerializer(many=True, read_only=True)
    specs = SpecSerializer(many=True, read_only=True)
    skus = SKUListSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    shipping_template_data = ShippingTemplateSerializer(source="shipping_template", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "spu_code", "title", "subtitle", "category", "category_name",
            "brand_name", "unit", "description", "main_image",
            "price_min", "price_max", "stock_total", "sales_count",
            "status", "is_recommended", "sort",
            "shipping_template", "shipping_template_data", "is_large_item",
            "need_install", "install_fee", "warranty_months", "delivery_days",
            "tags", "specs", "skus", "images", "created_at", "updated_at",
        ]


class AppProductDetailSerializer(StandardModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    tags = ProductTagSerializer(many=True, read_only=True)
    specs = SpecSerializer(many=True, read_only=True)
    skus = SKUListSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    shipping_template_data = ShippingTemplateSerializer(source="shipping_template", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "spu_code", "title", "subtitle", "category", "category_name",
            "brand_name", "unit", "description", "main_image",
            "price_min", "price_max", "stock_total", "sales_count",
            "is_recommended", "sort", "shipping_template_data", "is_large_item",
            "need_install", "install_fee", "warranty_months", "delivery_days",
            "tags", "specs", "skus", "images", "created_at", "updated_at",
        ]


class ProductWriteSerializer(StandardModelSerializer):
    tag_ids = serializers.ListField(child=serializers.IntegerField(), required=False, write_only=True)
    specs = SpecWriteSerializer(many=True, required=False, write_only=True)
    skus = serializers.ListField(child=serializers.DictField(), required=False, write_only=True)
    images = serializers.ListField(child=serializers.DictField(), required=False, write_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "spu_code", "title", "subtitle", "category", "brand_name",
            "unit", "description", "main_image", "status", "is_recommended",
            "sort", "shipping_template", "is_large_item", "need_install",
            "install_fee", "warranty_months", "delivery_days",
            "tag_ids", "specs", "skus", "images",
        ]

    def validate_spu_code(self, value):
        if not value:
            raise serializers.ValidationError("SPU编码不能为空")
        qs = Product.objects.filter(spu_code=value, is_deleted=0)
        if self.instance:
            qs = qs.exclude(id=self.instance.id)
        if qs.exists():
            raise serializers.ValidationError("SPU编码已存在")
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("spu_code"):
            raise serializers.ValidationError({"spu_code": "SPU编码不能为空"})
        return attrs

    def _replace_tags(self, product, tag_ids):
        if tag_ids is not None:
            product.tags.set(ProductTag.objects.filter(id__in=tag_ids, is_deleted=0, status=1))

    def _replace_specs(self, product, specs_data):
        if specs_data is None:
            return
        product.specs.all().delete()
        for spec_item in specs_data:
            values = spec_item.pop("values", [])
            spec = ProductSpec.objects.create(product=product, **spec_item)
            for idx, item in enumerate(values):
                if isinstance(item, dict):
                    value = item.get("value")
                    sort = item.get("sort", idx)
                else:
                    value = item
                    sort = idx
                if value is not None and str(value) != "":
                    ProductSpecValue.objects.create(spec=spec, value=str(value), sort=sort)

    def _replace_skus(self, product, skus_data):
        if skus_data is None:
            return
        product.skus.all().delete()
        for idx, sku_item in enumerate(skus_data):
            sku_item.setdefault("sort", idx)
            serializer = SKUWriteSerializer(data=sku_item)
            serializer.is_valid(raise_exception=True)
            serializer.save(product=product)

    def _replace_images(self, product, images_data):
        if images_data is None:
            return
        product.images.all().delete()
        first_cover = ""
        for idx, image_item in enumerate(images_data):
            image_item.setdefault("sort", idx)
            if "sku" in image_item and image_item.get("sku") is not None:
                image_item["sku_id"] = image_item.pop("sku")
            library_image = ensure_image_library(image_item.get("url", ""))
            if library_image:
                image_item["library_image"] = library_image
            image = ProductImage.objects.create(product=product, **image_item)
            if image.image_type == ProductImage.TYPE_MAIN and (image.is_cover or not first_cover):
                first_cover = image.url
        if first_cover and not product.main_image:
            product.main_image = first_cover
            product.save(update_fields=["main_image", "updated_at"])

    def _ensure_main_image_relation(self, product):
        """主图字段单独上传时，也同步图片库和商品图片关系。"""
        if not product.main_image:
            return
        library_image = ensure_image_library(product.main_image)
        qs = ProductImage.objects.filter(
            product=product,
            url=product.main_image,
            image_type=ProductImage.TYPE_MAIN,
        ).order_by("id")
        image = qs.first()
        if image is None:
            ProductImage.objects.create(
                product=product,
                library_image=library_image,
                image_type=ProductImage.TYPE_MAIN,
                url=product.main_image,
                sort=0,
                is_cover=True,
            )
            return
        image.library_image = library_image
        image.is_cover = True
        image.save(update_fields=["library_image", "is_cover"])
        qs.exclude(id=image.id).delete()

    def _sync_sku_image_relations(self, product):
        """商品整体保存后，按 SKU 图片字段补齐 SKU 图片关系。"""
        for sku in product.skus.all():
            sync_sku_image_relation(sku)

    @transaction.atomic
    def create(self, validated_data):
        tag_ids = validated_data.pop("tag_ids", None)
        specs_data = validated_data.pop("specs", None)
        skus_data = validated_data.pop("skus", None)
        images_data = validated_data.pop("images", None)
        product = Product.objects.create(**validated_data)
        self._replace_tags(product, tag_ids)
        self._replace_specs(product, specs_data)
        self._replace_skus(product, skus_data)
        self._replace_images(product, images_data)
        self._sync_sku_image_relations(product)
        self._ensure_main_image_relation(product)
        product.refresh_stats()
        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        tag_ids = validated_data.pop("tag_ids", None)
        specs_data = validated_data.pop("specs", None)
        skus_data = validated_data.pop("skus", None)
        images_data = validated_data.pop("images", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        self._replace_tags(instance, tag_ids)
        self._replace_specs(instance, specs_data)
        self._replace_skus(instance, skus_data)
        self._replace_images(instance, images_data)
        self._sync_sku_image_relations(instance)
        self._ensure_main_image_relation(instance)
        instance.refresh_stats()
        return instance


class StockUpdateSerializer(serializers.Serializer):
    operation = serializers.ChoiceField(choices=["set", "add", "subtract"], default="set")
    stock = serializers.IntegerField(min_value=0)


class ShippingCalculateSerializer(serializers.Serializer):
    sku_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, default=1)
    order_amount = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=Decimal("0"))
