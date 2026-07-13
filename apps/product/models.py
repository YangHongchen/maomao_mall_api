"""基础电商商品模块模型。"""

from django.db import models
from django.db.models import Max, Min, Sum


class ProductCategory(models.Model):
    """商品分类，支持父子树。"""

    name = models.CharField(max_length=64, verbose_name="分类名称")
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
        verbose_name="上级分类",
    )
    level = models.PositiveSmallIntegerField(default=1, verbose_name="层级")
    sort = models.IntegerField(default=0, verbose_name="排序")
    icon = models.CharField(max_length=256, default="", blank=True, verbose_name="图标URL")
    is_active = models.BooleanField(default=True, verbose_name="启用")
    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_category"
        verbose_name = "商品分类"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        indexes = [
            models.Index(fields=["parent", "is_deleted", "is_active"]),
            models.Index(fields=["level", "sort"]),
        ]

    def __str__(self):
        return self.name


class ShippingTemplate(models.Model):
    """运费模板，保留基础计费字段，复杂区域规则后续再扩展。"""

    CHARGE_BY_QUANTITY = 1
    CHARGE_BY_WEIGHT = 2
    CHARGE_BY_VOLUME = 3
    CHARGE_CHOICES = [
        (CHARGE_BY_QUANTITY, "按件"),
        (CHARGE_BY_WEIGHT, "按重量"),
        (CHARGE_BY_VOLUME, "按体积"),
    ]

    name = models.CharField(max_length=64, verbose_name="模板名称")
    charge_type = models.PositiveSmallIntegerField(
        choices=CHARGE_CHOICES, default=CHARGE_BY_QUANTITY, verbose_name="计费方式"
    )
    first_unit = models.DecimalField(max_digits=10, decimal_places=2, default=1, verbose_name="首件/首重")
    first_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="首费")
    additional_unit = models.DecimalField(max_digits=10, decimal_places=2, default=1, verbose_name="续件/续重")
    additional_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="续费")
    free_threshold = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="包邮门槛"
    )
    is_default = models.BooleanField(default=False, verbose_name="默认模板")
    status = models.PositiveSmallIntegerField(default=1, verbose_name="状态(1启用/0禁用)")
    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_shipping_template"
        verbose_name = "运费模板"
        verbose_name_plural = verbose_name
        ordering = ["-is_default", "-id"]

    def __str__(self):
        return self.name


class ProductTag(models.Model):
    """商品标签，如新品、热卖、环保材质。"""

    name = models.CharField(max_length=32, unique=True, verbose_name="标签名称")
    color = models.CharField(max_length=16, default="#409EFF", blank=True, verbose_name="标签颜色")
    sort = models.IntegerField(default=0, verbose_name="排序")
    status = models.PositiveSmallIntegerField(default=1, verbose_name="状态(1启用/0禁用)")
    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_tag"
        verbose_name = "商品标签"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]

    def __str__(self):
        return self.name


class ProductCategorySpec(models.Model):
    """分类规格模板，商品选择分类后默认带入这些规格。"""

    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.CASCADE,
        related_name="spec_templates",
        verbose_name="商品分类",
    )
    name = models.CharField(max_length=64, verbose_name="规格名称")
    sort = models.IntegerField(default=0, verbose_name="排序")
    status = models.PositiveSmallIntegerField(default=1, verbose_name="状态(1启用/0禁用)")
    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_category_spec"
        verbose_name = "分类规格模板"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        unique_together = [("category", "name")]
        indexes = [
            models.Index(fields=["category", "status", "is_deleted"]),
        ]

    def __str__(self):
        return f"{self.category.name} - {self.name}"


class ProductCategorySpecValue(models.Model):
    """分类规格模板值，商品编辑时可自由删改。"""

    spec = models.ForeignKey(ProductCategorySpec, on_delete=models.CASCADE, related_name="values", verbose_name="规格")
    value = models.CharField(max_length=64, verbose_name="规格值")
    sort = models.IntegerField(default=0, verbose_name="排序")

    class Meta:
        db_table = "product_category_spec_value"
        verbose_name = "分类规格模板值"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        unique_together = [("spec", "value")]

    def __str__(self):
        return f"{self.spec.name}: {self.value}"


class Product(models.Model):
    """商品 SPU 主表。"""

    STATUS_DRAFT = 0
    STATUS_ONLINE = 1
    STATUS_OFFLINE = 2
    STATUS_CHOICES = [
        (STATUS_DRAFT, "草稿"),
        (STATUS_ONLINE, "上架"),
        (STATUS_OFFLINE, "下架"),
    ]

    spu_code = models.CharField(max_length=64, unique=True, null=True, blank=True, verbose_name="SPU编码")
    title = models.CharField(max_length=128, verbose_name="商品标题")
    subtitle = models.CharField(max_length=256, default="", blank=True, verbose_name="副标题")
    category = models.ForeignKey(
        ProductCategory,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name="商品分类",
    )
    brand_name = models.CharField(max_length=64, default="", blank=True, verbose_name="品牌名称")
    unit = models.CharField(max_length=16, default="件", verbose_name="计量单位")
    description = models.TextField(default="", blank=True, verbose_name="商品描述")
    main_image = models.CharField(max_length=512, default="", blank=True, verbose_name="商品主图URL")

    price_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="最低价")
    price_max = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="最高价")
    stock_total = models.PositiveIntegerField(default=0, verbose_name="总库存")
    sales_count = models.PositiveIntegerField(default=0, verbose_name="销量")

    status = models.PositiveSmallIntegerField(choices=STATUS_CHOICES, default=STATUS_DRAFT, verbose_name="状态")
    is_recommended = models.BooleanField(default=False, verbose_name="推荐")
    sort = models.IntegerField(default=0, verbose_name="排序")

    tags = models.ManyToManyField(ProductTag, through="ProductTagRelation", related_name="products", blank=True)
    shipping_template = models.ForeignKey(
        ShippingTemplate,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name="运费模板",
    )
    is_large_item = models.BooleanField(default=False, verbose_name="是否大件")
    need_install = models.BooleanField(default=False, verbose_name="是否需要安装")
    install_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name="安装费")
    warranty_months = models.PositiveIntegerField(default=0, verbose_name="质保月数")
    delivery_days = models.PositiveIntegerField(default=7, verbose_name="发货天数")

    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    create_by = models.BigIntegerField(null=True, blank=True, verbose_name="创建人")
    update_by = models.BigIntegerField(null=True, blank=True, verbose_name="更新人")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product"
        verbose_name = "商品"
        verbose_name_plural = verbose_name
        ordering = ["-sort", "-id"]
        indexes = [
            models.Index(fields=["category", "status", "is_deleted"]),
            models.Index(fields=["spu_code"]),
            models.Index(fields=["title"]),
        ]

    def __str__(self):
        return self.title

    def refresh_stats(self):
        """根据 SKU 刷新商品冗余价格和库存，列表查询不用重复聚合。"""
        agg = self.skus.aggregate(
            min_price=Min("price"),
            max_price=Max("price"),
            total_stock=Sum("stock"),
        )
        self.price_min = agg["min_price"]
        self.price_max = agg["max_price"]
        self.stock_total = agg["total_stock"] or 0
        self.save(update_fields=["price_min", "price_max", "stock_total", "updated_at"])


class ProductTagRelation(models.Model):
    """商品与标签关联。"""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="tag_relations")
    tag = models.ForeignKey(ProductTag, on_delete=models.CASCADE, related_name="product_relations")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")

    class Meta:
        db_table = "product_tag_relation"
        verbose_name = "商品标签关联"
        verbose_name_plural = verbose_name
        unique_together = [("product", "tag")]


class ProductSpec(models.Model):
    """商品规格名，如颜色、尺寸、材质。"""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="specs", verbose_name="商品")
    name = models.CharField(max_length=64, verbose_name="规格名称")
    sort = models.IntegerField(default=0, verbose_name="排序")

    class Meta:
        db_table = "product_spec"
        verbose_name = "商品规格"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        unique_together = [("product", "name")]

    def __str__(self):
        return f"{self.product.title} - {self.name}"


class ProductSpecValue(models.Model):
    """商品规格值，如黑色、1.8m。"""

    spec = models.ForeignKey(ProductSpec, on_delete=models.CASCADE, related_name="values", verbose_name="规格")
    value = models.CharField(max_length=64, verbose_name="规格值")
    sort = models.IntegerField(default=0, verbose_name="排序")

    class Meta:
        db_table = "product_spec_value"
        verbose_name = "规格值"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        unique_together = [("spec", "value")]

    def __str__(self):
        return f"{self.spec.name}: {self.value}"


class ProductSKU(models.Model):
    """SKU，保存规格组合、价格和库存。"""

    STATUS_ON = 1
    STATUS_OFF = 0
    STATUS_CHOICES = [(STATUS_ON, "启用"), (STATUS_OFF, "停用")]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="skus", verbose_name="商品")
    sku_code = models.CharField(max_length=64, unique=True, verbose_name="SKU编码")
    spec_values = models.ManyToManyField(
        ProductSpecValue,
        through="ProductSKUSpecValue",
        related_name="skus",
        blank=True,
        verbose_name="规格值组合",
    )
    spec_snapshot = models.JSONField(default=dict, blank=True, verbose_name="规格快照")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="售价")
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="原价")
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="成本价")
    stock = models.PositiveIntegerField(default=0, verbose_name="库存")
    stock_warning = models.PositiveIntegerField(default=0, verbose_name="预警库存")
    weight_kg = models.DecimalField(max_digits=10, decimal_places=3, default=0, verbose_name="重量kg")
    volume_m3 = models.DecimalField(max_digits=10, decimal_places=4, default=0, verbose_name="体积m3")
    image = models.CharField(max_length=512, default="", blank=True, verbose_name="SKU图片URL")
    status = models.PositiveSmallIntegerField(choices=STATUS_CHOICES, default=STATUS_ON, verbose_name="状态")
    sort = models.IntegerField(default=0, verbose_name="排序")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_sku"
        verbose_name = "商品SKU"
        verbose_name_plural = verbose_name
        ordering = ["sort", "id"]
        indexes = [
            models.Index(fields=["product", "status"]),
            models.Index(fields=["sku_code"]),
        ]

    def __str__(self):
        return f"{self.product.title} - {self.sku_code}"


class ProductSKUSpecValue(models.Model):
    """SKU 与规格值关联。"""

    sku = models.ForeignKey(ProductSKU, on_delete=models.CASCADE, verbose_name="SKU")
    spec_value = models.ForeignKey(ProductSpecValue, on_delete=models.CASCADE, verbose_name="规格值")

    class Meta:
        db_table = "product_sku_spec_value"
        verbose_name = "SKU规格值关联"
        verbose_name_plural = verbose_name
        unique_together = [("sku", "spec_value")]


class ProductImageLibrary(models.Model):
    """商品图片库，保存上传后的图片资产。"""

    SOURCE_UPLOAD = "upload"
    SOURCE_PRODUCT = "product"
    SOURCE_CHOICES = [
        (SOURCE_UPLOAD, "上传"),
        (SOURCE_PRODUCT, "商品"),
    ]

    url = models.CharField(max_length=512, unique=True, verbose_name="图片URL")
    name = models.CharField(max_length=255, default="", blank=True, verbose_name="图片名称")
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES, default=SOURCE_UPLOAD, verbose_name="来源")
    mime_type = models.CharField(max_length=100, default="", blank=True, verbose_name="MIME类型")
    size = models.PositiveIntegerField(default=0, verbose_name="文件大小")
    is_deleted = models.PositiveSmallIntegerField(default=0, verbose_name="软删除")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="更新时间")

    class Meta:
        db_table = "product_image_library"
        verbose_name = "商品图片库"
        verbose_name_plural = verbose_name
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["url"], name="product_ima_url_7e06e9_idx"),
            models.Index(fields=["source", "is_deleted"], name="product_ima_source_01c85a_idx"),
        ]

    def __str__(self):
        return self.name or self.url


class ProductImage(models.Model):
    """商品图片关系，覆盖主图、详情图、SKU图。"""

    TYPE_MAIN = 1
    TYPE_DETAIL = 2
    TYPE_SKU = 3
    TYPE_CHOICES = [(TYPE_MAIN, "主图"), (TYPE_DETAIL, "详情图"), (TYPE_SKU, "SKU图")]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images", verbose_name="商品")
    sku = models.ForeignKey(ProductSKU, null=True, blank=True, on_delete=models.CASCADE, related_name="images")
    library_image = models.ForeignKey(
        ProductImageLibrary,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="product_relations",
        verbose_name="图片库记录",
    )
    image_type = models.PositiveSmallIntegerField(choices=TYPE_CHOICES, default=TYPE_MAIN, verbose_name="图片类型")
    url = models.CharField(max_length=512, verbose_name="图片URL")
    sort = models.IntegerField(default=0, verbose_name="排序")
    is_cover = models.BooleanField(default=False, verbose_name="是否封面")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="创建时间")

    class Meta:
        db_table = "product_image"
        verbose_name = "商品图片"
        verbose_name_plural = verbose_name
        ordering = ["image_type", "sort", "id"]
        indexes = [
            models.Index(fields=["product", "image_type"]),
            models.Index(fields=["sku"]),
        ]
