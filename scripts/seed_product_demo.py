"""Seed product menus and demo mall data.

Run with:
    python manage.py shell -c "exec(open('scripts/seed_product_demo.py', encoding='utf-8').read())"
"""

from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.product.models import (
    Product,
    ProductCategory,
    ProductCategorySpec,
    ProductCategorySpecValue,
    ProductImage,
    ProductImageLibrary,
    ProductSKU,
    ProductSpec,
    ProductSpecValue,
    ProductTag,
    ShippingTemplate,
)
from apps.system.menus.models import Menu
from apps.system.roles.models import Role, RoleMenu


def save_menu(menu, **values):
    for key, value in values.items():
        setattr(menu, key, value)
    menu.update_time = timezone.now()
    menu.save()
    return menu


def upsert_menu(match, defaults):
    menu = Menu.objects.filter(**match).first()
    if menu:
        return save_menu(menu, **defaults)
    data = {**match, **defaults, "create_time": timezone.now(), "update_time": timezone.now()}
    return Menu.objects.create(**data)


def seed_menus():
    obsolete = Menu.objects.filter(
        Q(route_path__icontains="douyin")
        | Q(route_path__icontains="tiktok")
        | Q(component__icontains="douyin")
        | Q(component__icontains="tiktok")
        | Q(route_name__icontains="douyin")
        | Q(route_name__icontains="tiktok")
        | Q(name__icontains="抖音")
        | Q(name__icontains="TikTok")
        | Q(name__icontains="Tiktok")
    )
    obsolete_ids = list(obsolete.values_list("id", flat=True))
    if obsolete_ids:
        child_ids = list(Menu.objects.filter(parent_id__in=obsolete_ids).values_list("id", flat=True))
        all_ids = sorted(set(obsolete_ids + child_ids))
        RoleMenu.objects.filter(menu_id__in=all_ids).delete()
        Menu.objects.filter(id__in=all_ids).delete()

    mall = upsert_menu(
        {"route_name": "Mall"},
        {
            "parent_id": 0,
            "tree_path": "0",
            "name": "商城管理",
            "type": "C",
            "route_path": "/mall",
            "component": "Layout",
            "perm": None,
            "always_show": 1,
            "keep_alive": 0,
            "visible": 1,
            "sort": 3,
            "icon": "shopping",
            "redirect": "/mall/product",
            "params": None,
        },
    )

    product = upsert_menu(
        {"route_name": "ProductManage"},
        {
            "parent_id": mall.id,
            "tree_path": f"{mall.tree_path},{mall.id}",
            "name": "商品管理",
            "type": "M",
            "route_path": "product",
            "component": "product/index",
            "perm": None,
            "always_show": 0,
            "keep_alive": 1,
            "visible": 1,
            "sort": 1,
            "icon": "goods",
            "redirect": None,
            "params": None,
        },
    )

    meta_menus = []
    for route_name, name, route_path, menu_type, sort, icon in [
        ("ProductCategoryManage", "商品分类管理", "category", "category", 2, "tree"),
        ("ProductSpecManage", "商品规格管理", "spec", "spec", 3, "list"),
        ("ProductTagManage", "商品标签管理", "tag", "tag", 4, "tag"),
        ("ProductShippingManage", "运费模板管理", "shipping", "shipping", 5, "truck"),
        ("ProductSkuManage", "SKU库存管理", "sku", "sku", 6, "box"),
        ("ProductImageManage", "商品图片管理", "image", "image", 7, "picture"),
    ]:
        component = "product/ops" if menu_type in {"shipping", "sku", "image"} else "product/meta"
        meta_menus.append(
            upsert_menu(
                {"route_name": route_name},
                {
                    "parent_id": mall.id,
                    "tree_path": f"{mall.tree_path},{mall.id}",
                    "name": name,
                    "type": "M",
                    "route_path": route_path,
                    "component": component,
                    "perm": None,
                    "always_show": 0,
                    "keep_alive": 1,
                    "visible": 1,
                    "sort": sort,
                    "icon": icon,
                    "redirect": None,
                    "params": {"type": menu_type},
                },
            )
        )

    buttons = [
        ("商品查询", "product:product:list", 1),
        ("商品新增", "product:product:create", 2),
        ("商品编辑", "product:product:update", 3),
        ("商品删除", "product:product:delete", 4),
        ("商品上下架", "product:product:status", 5),
    ]
    button_menus = []
    for name, perm, sort in buttons:
        button_menus.append(
            upsert_menu(
                {"perm": perm},
                {
                    "parent_id": product.id,
                    "tree_path": f"{product.tree_path},{product.id}",
                    "name": name,
                    "type": "B",
                    "route_name": None,
                    "route_path": None,
                    "component": None,
                    "always_show": 0,
                    "keep_alive": 0,
                    "visible": 1,
                    "sort": sort,
                    "icon": None,
                    "redirect": None,
                    "params": None,
                },
            )
        )

    menu_ids = [mall.id, product.id, *[m.id for m in meta_menus], *[m.id for m in button_menus]]
    active_roles = Role.objects.filter(status=1, is_deleted=0)
    for role in active_roles:
        for menu_id in menu_ids:
            RoleMenu.objects.get_or_create(role=role, menu_id=menu_id)

    return {
        "removed_short_video_menus": obsolete_ids,
        "mall_menu_id": mall.id,
        "product_menu_id": product.id,
        "meta_menu_ids": [m.id for m in meta_menus],
        "button_menu_ids": [m.id for m in button_menus],
        "role_count": active_roles.count(),
    }


def category(name, parent=None, sort=0, icon=""):
    obj = ProductCategory.objects.filter(name=name, parent=parent, is_deleted=0).first()
    level = (parent.level + 1) if parent else 1
    if obj:
        obj.level = level
        obj.sort = sort
        obj.icon = icon
        obj.is_active = True
        obj.save(update_fields=["level", "sort", "icon", "is_active", "updated_at"])
        return obj
    return ProductCategory.objects.create(name=name, parent=parent, level=level, sort=sort, icon=icon)


def tag(name, color, sort):
    obj, _ = ProductTag.objects.update_or_create(
        name=name,
        defaults={"color": color, "sort": sort, "status": 1, "is_deleted": 0},
    )
    return obj


def shipping_template(name, defaults):
    obj, _ = ShippingTemplate.objects.update_or_create(
        name=name,
        defaults={**defaults, "status": 1, "is_deleted": 0},
    )
    return obj


def rebuild_category_specs(category_obj, specs):
    ProductCategorySpec.objects.filter(category=category_obj).delete()
    for spec_sort, (spec_name, values) in enumerate(specs.items(), start=1):
        spec = ProductCategorySpec.objects.create(
            category=category_obj,
            name=spec_name,
            sort=spec_sort,
            status=1,
            is_deleted=0,
        )
        for value_sort, value in enumerate(values, start=1):
            ProductCategorySpecValue.objects.create(spec=spec, value=value, sort=value_sort)


def rebuild_product_specs(product, specs):
    product.skus.all().delete()
    product.specs.all().delete()

    value_map = {}
    for spec_sort, (spec_name, values) in enumerate(specs.items(), start=1):
        spec = ProductSpec.objects.create(product=product, name=spec_name, sort=spec_sort)
        for value_sort, value in enumerate(values, start=1):
            value_map[(spec_name, value)] = ProductSpecValue.objects.create(
                spec=spec,
                value=value,
                sort=value_sort,
            )
    return value_map


def ensure_library_image(url):
    if not url:
        return None
    image, _ = ProductImageLibrary.objects.update_or_create(
        url=url,
        defaults={
            "name": url.rsplit("/", 1)[-1][:255],
            "source": ProductImageLibrary.SOURCE_PRODUCT,
            "is_deleted": 0,
        },
    )
    return image


def create_sku(product, value_map, data):
    spec_snapshot = data["spec_snapshot"]
    sku = ProductSKU.objects.create(
        product=product,
        sku_code=data["sku_code"],
        spec_snapshot=spec_snapshot,
        price=data["price"],
        original_price=data.get("original_price"),
        cost_price=data.get("cost_price"),
        stock=data.get("stock", 0),
        stock_warning=data.get("stock_warning", 5),
        weight_kg=data.get("weight_kg", Decimal("0")),
        volume_m3=data.get("volume_m3", Decimal("0")),
        image=data.get("image", product.main_image),
        status=data.get("status", ProductSKU.STATUS_ON),
        sort=data.get("sort", 0),
    )
    sku.spec_values.set([value_map[(name, value)] for name, value in spec_snapshot.items()])
    return sku


def upsert_product(data):
    tag_objs = data.pop("tags")
    specs = data.pop("specs")
    skus = data.pop("skus")
    images = data.pop("images")
    spu_code = data.pop("spu_code")

    product, _ = Product.objects.update_or_create(
        spu_code=spu_code,
        defaults={**data, "is_deleted": 0},
    )
    product.tags.set(tag_objs)

    ProductImage.objects.filter(product=product).delete()
    value_map = rebuild_product_specs(product, specs)
    created_skus = [create_sku(product, value_map, sku_data) for sku_data in skus]

    for sort, image in enumerate(images, start=1):
        ProductImage.objects.create(
            product=product,
            sort=sort,
            library_image=ensure_library_image(image.get("url", "")),
            **image,
        )

    for sku in created_skus:
        if sku.image:
            ProductImage.objects.create(
                product=product,
                sku=sku,
                library_image=ensure_library_image(sku.image),
                image_type=ProductImage.TYPE_SKU,
                url=sku.image,
                sort=sku.sort,
                is_cover=False,
            )

    product.refresh_stats()
    return product


def seed_product_data():
    root = category("家具", sort=1, icon="https://dummyimage.com/120x120/2f80ed/ffffff&text=Jiaju")
    sofa_cat = category("沙发", root, sort=1)
    table_cat = category("餐桌", root, sort=2)
    bed_cat = category("床", root, sort=3)
    rebuild_category_specs(sofa_cat, {"颜色": ["灰色", "米色"], "尺寸": ["双人位", "三人位"]})
    rebuild_category_specs(table_cat, {"颜色": ["原木色", "胡桃色"], "尺寸": ["1.4米", "1.6米"]})
    rebuild_category_specs(bed_cat, {"颜色": ["灰色", "原木色"], "尺寸": ["1.5米", "1.8米"]})

    tags = {
        "new": tag("新品", "#67C23A", 1),
        "hot": tag("热卖", "#F56C6C", 2),
        "large": tag("大件家具", "#E6A23C", 3),
        "install": tag("支持安装", "#409EFF", 4),
    }

    common_shipping = shipping_template(
        "普通包邮模板",
        {
            "charge_type": ShippingTemplate.CHARGE_BY_QUANTITY,
            "first_unit": Decimal("1"),
            "first_fee": Decimal("0"),
            "additional_unit": Decimal("1"),
            "additional_fee": Decimal("0"),
            "free_threshold": Decimal("0"),
            "is_default": True,
        },
    )
    large_shipping = shipping_template(
        "大件家具运费模板",
        {
            "charge_type": ShippingTemplate.CHARGE_BY_VOLUME,
            "first_unit": Decimal("0.50"),
            "first_fee": Decimal("80"),
            "additional_unit": Decimal("0.10"),
            "additional_fee": Decimal("12"),
            "free_threshold": Decimal("3000"),
            "is_default": False,
        },
    )

    products = [
        {
            "spu_code": "SPU-SOFA-001",
            "title": "北欧布艺三人沙发",
            "subtitle": "高回弹海绵，可拆洗布套，适合客厅日常使用",
            "category": sofa_cat,
            "brand_name": "猫猫家居",
            "unit": "套",
            "description": "简洁北欧风格，坐感偏软，支持同城安装服务。",
            "main_image": "https://dummyimage.com/800x800/4f8a8b/ffffff&text=Sofa",
            "status": Product.STATUS_ONLINE,
            "is_recommended": True,
            "sort": 100,
            "shipping_template": large_shipping,
            "is_large_item": True,
            "need_install": True,
            "install_fee": Decimal("120"),
            "warranty_months": 24,
            "delivery_days": 5,
            "tags": [tags["new"], tags["hot"], tags["large"], tags["install"]],
            "specs": {"颜色": ["云灰色", "奶茶色"], "尺寸": ["2.1米", "2.4米"]},
            "skus": [
                {
                    "sku_code": "SKU-SOFA-001-GRAY-210",
                    "spec_snapshot": {"颜色": "云灰色", "尺寸": "2.1米"},
                    "price": Decimal("2599.00"),
                    "original_price": Decimal("3199.00"),
                    "cost_price": Decimal("1680.00"),
                    "stock": 28,
                    "weight_kg": Decimal("68.000"),
                    "volume_m3": Decimal("1.2000"),
                    "image": "https://dummyimage.com/800x800/7f8c8d/ffffff&text=Gray+Sofa",
                    "sort": 1,
                },
                {
                    "sku_code": "SKU-SOFA-001-BEIGE-240",
                    "spec_snapshot": {"颜色": "奶茶色", "尺寸": "2.4米"},
                    "price": Decimal("2999.00"),
                    "original_price": Decimal("3599.00"),
                    "cost_price": Decimal("1980.00"),
                    "stock": 18,
                    "weight_kg": Decimal("76.000"),
                    "volume_m3": Decimal("1.4500"),
                    "image": "https://dummyimage.com/800x800/c9a66b/ffffff&text=Beige+Sofa",
                    "sort": 2,
                },
            ],
            "images": [
                {
                    "image_type": ProductImage.TYPE_MAIN,
                    "url": "https://dummyimage.com/800x800/4f8a8b/ffffff&text=Sofa",
                    "is_cover": True,
                },
                {
                    "image_type": ProductImage.TYPE_DETAIL,
                    "url": "https://dummyimage.com/1200x600/e7e2d6/333333&text=Sofa+Detail",
                    "is_cover": False,
                },
            ],
        },
        {
            "spu_code": "SPU-TABLE-001",
            "title": "实木岩板餐桌",
            "subtitle": "耐磨岩板桌面，适合四到六人家庭",
            "category": table_cat,
            "brand_name": "猫猫家居",
            "unit": "张",
            "description": "稳固实木桌腿，桌面易清洁，日常用餐和办公都适用。",
            "main_image": "https://dummyimage.com/800x800/8d6e63/ffffff&text=Dining+Table",
            "status": Product.STATUS_ONLINE,
            "is_recommended": False,
            "sort": 90,
            "shipping_template": large_shipping,
            "is_large_item": True,
            "need_install": True,
            "install_fee": Decimal("80"),
            "warranty_months": 18,
            "delivery_days": 7,
            "tags": [tags["hot"], tags["large"], tags["install"]],
            "specs": {"材质": ["白色岩板", "灰色岩板"], "尺寸": ["1.4米", "1.6米"]},
            "skus": [
                {
                    "sku_code": "SKU-TABLE-001-WHITE-140",
                    "spec_snapshot": {"材质": "白色岩板", "尺寸": "1.4米"},
                    "price": Decimal("1399.00"),
                    "original_price": Decimal("1699.00"),
                    "cost_price": Decimal("880.00"),
                    "stock": 35,
                    "weight_kg": Decimal("52.000"),
                    "volume_m3": Decimal("0.6000"),
                    "image": "https://dummyimage.com/800x800/e9ecef/333333&text=White+Table",
                    "sort": 1,
                },
                {
                    "sku_code": "SKU-TABLE-001-GRAY-160",
                    "spec_snapshot": {"材质": "灰色岩板", "尺寸": "1.6米"},
                    "price": Decimal("1699.00"),
                    "original_price": Decimal("1999.00"),
                    "cost_price": Decimal("1080.00"),
                    "stock": 22,
                    "weight_kg": Decimal("60.000"),
                    "volume_m3": Decimal("0.7500"),
                    "image": "https://dummyimage.com/800x800/909399/ffffff&text=Gray+Table",
                    "sort": 2,
                },
            ],
            "images": [
                {
                    "image_type": ProductImage.TYPE_MAIN,
                    "url": "https://dummyimage.com/800x800/8d6e63/ffffff&text=Dining+Table",
                    "is_cover": True,
                }
            ],
        },
        {
            "spu_code": "SPU-BED-001",
            "title": "现代软包双人床",
            "subtitle": "亲肤软靠背，静音排骨架，卧室整装优选",
            "category": bed_cat,
            "brand_name": "猫猫家居",
            "unit": "张",
            "description": "适配主流床垫规格，软包靠背便于睡前阅读。",
            "main_image": "https://dummyimage.com/800x800/5c6f82/ffffff&text=Bed",
            "status": Product.STATUS_OFFLINE,
            "is_recommended": True,
            "sort": 80,
            "shipping_template": common_shipping,
            "is_large_item": True,
            "need_install": True,
            "install_fee": Decimal("100"),
            "warranty_months": 24,
            "delivery_days": 10,
            "tags": [tags["new"], tags["large"], tags["install"]],
            "specs": {"颜色": ["米白色", "浅灰色"], "尺寸": ["1.5米", "1.8米"]},
            "skus": [
                {
                    "sku_code": "SKU-BED-001-IVORY-150",
                    "spec_snapshot": {"颜色": "米白色", "尺寸": "1.5米"},
                    "price": Decimal("1899.00"),
                    "original_price": Decimal("2299.00"),
                    "cost_price": Decimal("1190.00"),
                    "stock": 16,
                    "weight_kg": Decimal("72.000"),
                    "volume_m3": Decimal("1.0000"),
                    "image": "https://dummyimage.com/800x800/f2f0e6/333333&text=Ivory+Bed",
                    "sort": 1,
                },
                {
                    "sku_code": "SKU-BED-001-GRAY-180",
                    "spec_snapshot": {"颜色": "浅灰色", "尺寸": "1.8米"},
                    "price": Decimal("2199.00"),
                    "original_price": Decimal("2699.00"),
                    "cost_price": Decimal("1380.00"),
                    "stock": 12,
                    "weight_kg": Decimal("82.000"),
                    "volume_m3": Decimal("1.1800"),
                    "image": "https://dummyimage.com/800x800/b0b8c1/ffffff&text=Gray+Bed",
                    "sort": 2,
                },
            ],
            "images": [
                {
                    "image_type": ProductImage.TYPE_MAIN,
                    "url": "https://dummyimage.com/800x800/5c6f82/ffffff&text=Bed",
                    "is_cover": True,
                }
            ],
        },
    ]

    seeded = [upsert_product(product_data) for product_data in products]
    return {
        "category_count": ProductCategory.objects.filter(is_deleted=0).count(),
        "tag_count": ProductTag.objects.filter(is_deleted=0).count(),
        "shipping_template_count": ShippingTemplate.objects.filter(is_deleted=0).count(),
        "seeded_products": [p.spu_code for p in seeded],
        "sku_count": ProductSKU.objects.filter(product__in=seeded).count(),
    }


with transaction.atomic():
    menu_summary = seed_menus()
    product_summary = seed_product_data()

print({"menus": menu_summary, "products": product_summary})
