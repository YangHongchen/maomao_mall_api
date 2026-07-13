"""商品模块路由。"""

from rest_framework.routers import SimpleRouter

from .views import (
    AppProductCategoryViewSet,
    AppProductViewSet,
    ProductCategoryViewSet,
    ProductCategorySpecViewSet,
    ProductImageLibraryViewSet,
    ProductImageViewSet,
    ProductSKUViewSet,
    ProductSpecViewSet,
    ProductTagViewSet,
    ProductViewSet,
    ShippingTemplateViewSet,
)

router = SimpleRouter(trailing_slash=False)
router.register(r"app/categories", AppProductCategoryViewSet, basename="app_product_categories")
router.register(r"app/products", AppProductViewSet, basename="app_products")
router.register(r"categories", ProductCategoryViewSet, basename="product_categories")
router.register(r"category-specs", ProductCategorySpecViewSet, basename="product_category_specs")
router.register(r"products", ProductViewSet, basename="products")
router.register(r"skus", ProductSKUViewSet, basename="product_skus")
router.register(r"specs", ProductSpecViewSet, basename="product_specs")
router.register(r"tags", ProductTagViewSet, basename="product_tags")
router.register(r"images", ProductImageViewSet, basename="product_images")
router.register(r"image-library", ProductImageLibraryViewSet, basename="product_image_library")
router.register(r"shipping-templates", ShippingTemplateViewSet, basename="shipping_templates")

urlpatterns = router.urls
