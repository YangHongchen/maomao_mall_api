# 商品模块后端 API 文档

> 适用后端：`maomao_api_python`  
> 基础路径：`/api/v1/product`  
> 响应格式：遵循项目现有规范 `{ "code": "00000", "msg": "成功", "data": ... }`  
> 分页参数：`pageNum`、`pageSize`  
> 路由格式：当前项目接口不带末尾 `/`，例如用 `/api/v1/product/products`

## 1. 后端需求范围

本次只实现基础电商商品能力，避免过度复杂化：

- 商品 SPU：基础信息、分类、品牌、单位、主图、价格区间、总库存、上下架、物流安装字段。
- SKU：规格组合、价格、库存、预警库存、重量、体积、SKU 图。
- 分类：父子树，最多三级。
- 标签：全局商品标签，商品可多标签。
- 分类规格模板：按商品分类维护默认规格名和规格值，如沙发分类默认颜色、尺寸。
- 商品规格：商品编辑时从分类规格模板带入，保存到商品自身规格；带入后规格值可自由修改。
- 图片：商品图片库、商品主图、详情图、SKU 图，以及图片与商品/SKU 的关系。
- 物流：运费模板和基础运费计算。

## 2. 数据表摘要

| 表名 | 说明 |
|---|---|
| `product_category` | 商品分类，支持父子树、启用和软删除 |
| `product_category_spec` | 分类规格模板 |
| `product_category_spec_value` | 分类规格模板值 |
| `product` | 商品 SPU 主表，保存冗余价格区间和总库存 |
| `product_sku` | 商品 SKU，保存规格快照、价格、库存、重量、体积 |
| `product_spec` | 商品规格名 |
| `product_spec_value` | 商品规格值 |
| `product_sku_spec_value` | SKU 与规格值关联 |
| `product_tag` | 商品标签 |
| `product_tag_relation` | 商品与标签关联 |
| `product_image_library` | 商品图片库，保存上传后的图片资产 |
| `product_image` | 商品图片关系，关联商品/SKU 与图片库记录 |
| `product_shipping_template` | 运费模板 |

## 3. 枚举

### 商品状态

| 值 | 说明 |
|---|---|
| `0` | 草稿 |
| `1` | 上架 |
| `2` | 下架 |

### SKU 状态

| 值 | 说明 |
|---|---|
| `1` | 启用 |
| `0` | 停用 |

### 图片类型

| 值 | 说明 |
|---|---|
| `1` | 主图 |
| `2` | 详情图 |
| `3` | SKU 图 |

### 运费计费方式

| 值 | 说明 |
|---|---|
| `1` | 按件 |
| `2` | 按重量 kg |
| `3` | 按体积 m3 |

## 4. 商品接口

### 4.0 App/小程序商品接口

以下接口面向 App/小程序，保持公开查询，不要求后台登录，不需要传 `Authorization` 请求头。只返回已启用分类和已上架商品。

#### 分类查询

`GET /api/v1/product/app/categories`

返回启用状态的分类树：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": [
    {
      "id": 1,
      "name": "家具",
      "parent": null,
      "level": 1,
      "sort": 1,
      "icon": "https://cdn.example.com/category.png",
      "children": [
        {
          "id": 2,
          "name": "沙发",
          "parent": 1,
          "level": 2,
          "sort": 1,
          "icon": "",
          "children": []
        }
      ]
    }
  ]
}
```

#### 根据分类查询商品列表

`GET /api/v1/product/app/products`

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `category` | int | 分类 ID；传父级分类时包含所有子分类商品 |
| `pageNum` | int | 页码，默认 `1` |
| `pageSize` | int | 每页数量，默认 `10`，最大 `50` |
| `keywords` | string | 商品标题 / SPU 编码模糊搜索 |

返回：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "list": [
      {
        "id": 1,
        "spu_code": "SPU-SOFA-001",
        "title": "北欧布艺沙发",
        "subtitle": "小户型客厅三人位",
        "category": 2,
        "category_name": "沙发",
        "brand_name": "Maomao",
        "unit": "件",
        "main_image": "https://cdn.example.com/sofa-main.jpg",
        "price_min": "1299.00",
        "price_max": "1999.00",
        "stock_total": 120,
        "sales_count": 0,
        "is_recommended": true,
        "is_large_item": true,
        "need_install": true,
        "delivery_days": 7,
        "tag_names": ["新品", "热卖"]
      }
    ],
    "total": 1
  }
}
```

说明：

- 下滑加载时前端递增 `pageNum` 即可。
- 返回列表为空且 `total=0` 表示没有更多数据或分类无商品。
- 列表只返回 `status=1` 的已上架商品。

#### 商品详情查询

`GET /api/v1/product/app/products/{id}`

返回商品基础信息、标签、规格、SKU、商品图片和物流字段：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "id": 1,
    "title": "北欧布艺沙发",
    "description": "<p>高密度海绵，稳固框架。</p>",
    "main_image": "https://cdn.example.com/sofa-main.jpg",
    "price_min": "1299.00",
    "price_max": "1999.00",
    "stock_total": 120,
    "tags": [],
    "specs": [],
    "skus": [],
    "images": []
  }
}
```

说明：如果商品不存在、已删除或已下架，返回 `404` 和 `code=C0404`。

### 4.1 商品分页列表

`GET /api/v1/product/products`

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `pageNum` | int | 页码 |
| `pageSize` | int | 每页数量 |
| `keywords` | string | 商品标题 / SPU 编码模糊搜索 |
| `category` | int | 分类 ID |
| `tag` | int | 标签 ID |
| `status` | int | 商品状态 |
| `price_min` | number | 最低价下限 |
| `price_max` | number | 最高价上限 |
| `is_recommended` | bool | 是否推荐 |
| `is_large_item` | bool | 是否大件 |
| `need_install` | bool | 是否需要安装 |

返回：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "list": [
      {
        "id": "1",
        "spu_code": "SPU-SOFA-001",
        "title": "北欧布艺沙发",
        "category": "3",
        "category_name": "沙发",
        "brand_name": "Maomao",
        "unit": "件",
        "main_image": "https://cdn.example.com/sofa.jpg",
        "price_min": "1299.00",
        "price_max": "1999.00",
        "stock_total": 120,
        "status": 1,
        "tag_names": ["新品", "热卖"],
        "sku_count": 4
      }
    ],
    "total": 1
  }
}
```

### 4.2 商品详情

`GET /api/v1/product/products/{id}`

返回商品基础信息、标签、规格、SKU、图片和运费模板。

### 4.3 创建商品

`POST /api/v1/product/products`

请求示例：

```json
{
  "spu_code": "SPU-SOFA-001",
  "title": "北欧布艺沙发",
  "subtitle": "小户型客厅三人位",
  "category": 3,
  "brand_name": "Maomao",
  "unit": "件",
  "description": "<p>高密度海绵，稳固框架。</p>",
  "main_image": "https://cdn.example.com/sofa-main.jpg",
  "status": 0,
  "is_recommended": true,
  "shipping_template": 1,
  "is_large_item": true,
  "need_install": true,
  "install_fee": "100.00",
  "warranty_months": 12,
  "delivery_days": 7,
  "tag_ids": [1, 2],
  "specs": [
    { "name": "颜色", "sort": 1, "values": ["灰色", "米色"] },
    { "name": "尺寸", "sort": 2, "values": ["双人位", "三人位"] }
  ],
  "skus": [
    {
      "sku_code": "SKU-SOFA-GRAY-2",
      "spec_values": { "颜色": "灰色", "尺寸": "双人位" },
      "price": "1299.00",
      "original_price": "1599.00",
      "stock": 50,
      "stock_warning": 5,
      "weight_kg": "35.000",
      "volume_m3": "1.2000",
      "image": "https://cdn.example.com/sofa-gray.jpg",
      "status": 1
    }
  ],
  "images": [
    {
      "image_type": 1,
      "url": "https://cdn.example.com/sofa-main.jpg",
      "sort": 1,
      "is_cover": true
    },
    {
      "image_type": 2,
      "url": "https://cdn.example.com/sofa-detail.jpg",
      "sort": 2
    }
  ]
}
```

说明：

- `spu_code` 创建时必填且唯一。
- `specs` 和 `skus` 可一次提交。
- SKU 推荐使用 `spec_values` 对象写规格组合，后端会自动创建并关联商品级规格值。
- 商品表单选择分类后，前端应调用 `/api/v1/product/category-specs?category={categoryId}` 拉取分类规格模板，并填充到 `specs`；用户可在商品表单内自由修改规格值。
- `main_image` 会自动同步写入图片库，并生成一条商品主图关系。
- `skus[].image` 会自动同步写入图片库，并生成一条 SKU 图片关系。
- `images` 会自动同步写入图片库，并生成商品图片关系；商品图片关系会返回 `library_image`。
- 更新商品时传 `specs`、`skus`、`images` 会整体替换对应子资源；不传则保留原数据。

### 4.4 更新商品

`PUT /api/v1/product/products/{id}`

请求体同创建商品，支持部分字段更新。传入 `specs`、`skus`、`images` 时会整体替换。

### 4.5 删除商品

`DELETE /api/v1/product/products/{id}`

软删除商品。

### 4.6 批量删除商品

`DELETE /api/v1/product/products/batch`

```json
{
  "ids": [1, 2, 3]
}
```

### 4.7 更新商品状态

`PATCH /api/v1/product/products/{id}/status`

```json
{
  "status": 1
}
```

## 5. SKU 接口

### 5.1 SKU 分页列表

`GET /api/v1/product/skus`

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `product` | int | 商品 ID |
| `sku_code` | string | SKU 编码模糊搜索 |
| `status` | int | SKU 状态 |
| `price_min` | number | 售价下限 |
| `price_max` | number | 售价上限 |

### 5.2 新增 SKU

`POST /api/v1/product/skus`

```json
{
  "product": 1,
  "sku_code": "SKU-SOFA-BEIGE-3",
  "spec_values": { "颜色": "米色", "尺寸": "三人位" },
  "price": "1999.00",
  "original_price": "2299.00",
  "stock": 20,
  "stock_warning": 3,
  "weight_kg": "42.000",
  "volume_m3": "1.6000",
  "image": "https://cdn.example.com/sofa-beige.jpg",
  "status": 1
}
```

说明：

- `image` 会自动同步写入图片库，并生成/更新一条 `image_type=3` 的 SKU 图片关系。
- 如果更新 SKU 时把 `image` 置空，后端会删除该 SKU 的 SKU 图片关系。

### 5.3 更新 SKU

`PUT /api/v1/product/skus/{id}`

请求体同新增 SKU。

### 5.4 删除 SKU

`DELETE /api/v1/product/skus/{id}`

删除后会刷新商品价格区间和总库存。

### 5.5 更新 SKU 库存

`PATCH /api/v1/product/skus/{id}/stock`

```json
{
  "operation": "subtract",
  "stock": 2
}
```

`operation` 可选：

| 值 | 说明 |
|---|---|
| `set` | 设置为指定库存 |
| `add` | 增加库存 |
| `subtract` | 扣减库存，不能扣成负数 |

## 6. 分类接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/categories` | 分类分页列表 |
| `GET` | `/api/v1/product/categories/tree` | 分类树 |
| `POST` | `/api/v1/product/categories` | 新增分类 |
| `GET` | `/api/v1/product/categories/{id}` | 分类详情 |
| `PUT` | `/api/v1/product/categories/{id}` | 更新分类 |
| `DELETE` | `/api/v1/product/categories/{id}` | 删除分类 |

分类请求字段：

```json
{
  "name": "沙发",
  "parent": 1,
  "level": 2,
  "sort": 10,
  "icon": "https://cdn.example.com/icon.png",
  "is_active": true
}
```

## 7. 标签接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/tags` | 标签分页列表 |
| `POST` | `/api/v1/product/tags` | 新增标签 |
| `GET` | `/api/v1/product/tags/{id}` | 标签详情 |
| `PUT` | `/api/v1/product/tags/{id}` | 更新标签 |
| `DELETE` | `/api/v1/product/tags/{id}` | 删除标签 |

请求示例：

```json
{
  "name": "热卖",
  "color": "#F56C6C",
  "sort": 1,
  "status": 1
}
```

## 8. 规格接口

### 8.1 分类规格模板接口

分类规格模板用于维护“某个分类默认有哪些规格名和候选值”。商品选择分类后，前端用该接口带入默认规格，最终保存商品时仍提交到商品 `specs` 字段。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/category-specs?category=1` | 查询分类规格模板 |
| `POST` | `/api/v1/product/category-specs` | 新增分类规格模板 |
| `GET` | `/api/v1/product/category-specs/{id}` | 分类规格模板详情 |
| `PUT` | `/api/v1/product/category-specs/{id}` | 更新分类规格模板，`values` 整体替换 |
| `DELETE` | `/api/v1/product/category-specs/{id}` | 删除分类规格模板 |

新增/更新示例：

```json
{
  "category": 3,
  "name": "颜色",
  "sort": 1,
  "status": 1,
  "values": ["灰色", "米色", "蓝色"]
}
```

返回示例：

```json
{
  "id": 1,
  "category": 3,
  "category_name": "沙发",
  "name": "颜色",
  "sort": 1,
  "status": 1,
  "values": [
    { "id": 1, "value": "灰色", "sort": 1 },
    { "id": 2, "value": "米色", "sort": 2 }
  ]
}
```

### 8.2 商品规格接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/specs?product=1` | 查询商品规格 |
| `POST` | `/api/v1/product/specs` | 新增规格及规格值 |
| `GET` | `/api/v1/product/specs/{id}` | 规格详情 |
| `DELETE` | `/api/v1/product/specs/{id}` | 删除规格 |

新增规格：

```json
{
  "product": 1,
  "name": "材质",
  "sort": 3,
  "values": ["科技布", "棉麻"]
}
```

说明：商品规格是最终落到商品上的规格快照；分类规格模板只作为商品编辑时的默认带入数据。

## 9. 图片与图片库接口

### 9.1 文件上传

`POST /api/v1/files`

请求类型：`multipart/form-data`

| 字段 | 类型 | 说明 |
|---|---|---|
| `file` | file | 上传文件 |

返回：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "name": "sofa-main.jpg",
    "url": "https://cdn.example.com/uploads/a/b/xxx__safe__sofa-main.jpg"
  }
}
```

图片上传规则：

- 后端按 `OSS_TYPE` 选择存储，`aliyun` 使用阿里云 OSS，`minio` 使用 MinIO。
- 当上传文件 MIME 为 `image/*` 时，后端默认写入 `product_image_library`。
- 文件上传只负责生成图片库记录；如果要把图片挂到商品上，前端需要在商品保存时把 URL 写入 `main_image` 或 `images`。
- 商品编辑页上传主图时：把返回 URL 写入商品 `main_image`，保存商品后会同步生成商品主图关系。
- 商品编辑页上传轮播/详情图时：把返回 URL 加入商品 `images`，保存商品后会同步生成商品图片关系。
- SKU 图上传时：把返回 URL 写入 `skus[].image` 或 SKU 接口的 `image` 字段，保存后会同步生成 SKU 图片关系。

### 9.2 图片库分页列表

`GET /api/v1/product/image-library`

查询参数：

| 参数 | 类型 | 说明 |
|---|---|---|
| `pageNum` | int | 页码 |
| `pageSize` | int | 每页数量 |
| `keywords` | string | 图片名称 / URL 模糊搜索 |
| `source` | string | 来源，`upload` 上传、`product` 商品保存 |

返回：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "list": [
      {
        "id": 1,
        "url": "https://cdn.example.com/sofa-main.jpg",
        "name": "sofa-main.jpg",
        "source": "upload",
        "mime_type": "image/jpeg",
        "size": 102400,
        "relation_count": 2,
        "created_at": "2026-07-12T10:00:00+08:00",
        "updated_at": "2026-07-12T10:00:00+08:00"
      }
    ],
    "total": 1
  }
}
```

### 9.3 商品图片关系列表

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/images?product=1` | 图片分页列表 |
| `POST` | `/api/v1/product/images` | 新增图片记录 |
| `PUT` | `/api/v1/product/images/{id}` | 更新图片 |
| `DELETE` | `/api/v1/product/images/{id}` | 删除图片 |

新增图片：

```json
{
  "product": 1,
  "sku": 2,
  "library_image": 1,
  "image_type": 3,
  "url": "https://cdn.example.com/sku-image.jpg",
  "sort": 1,
  "is_cover": false
}
```

说明：

- `library_image` 可不传，后端会根据 `url` 自动查找或创建图片库记录。
- 返回字段包含 `library_image` 和 `library_image_url`，用于前端确认图片库关联。
- 商品 `main_image` 单独变更时，也会自动写入图片库并生成商品主图关系。

## 10. 运费模板接口

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/v1/product/shipping-templates` | 运费模板分页列表 |
| `POST` | `/api/v1/product/shipping-templates` | 新增运费模板 |
| `GET` | `/api/v1/product/shipping-templates/{id}` | 运费模板详情 |
| `PUT` | `/api/v1/product/shipping-templates/{id}` | 更新运费模板 |
| `DELETE` | `/api/v1/product/shipping-templates/{id}` | 删除运费模板 |
| `POST` | `/api/v1/product/shipping-templates/calculate` | 计算运费 |

新增模板：

```json
{
  "name": "大件家具运费",
  "charge_type": 2,
  "first_unit": "10.00",
  "first_fee": "60.00",
  "additional_unit": "5.00",
  "additional_fee": "20.00",
  "free_threshold": "3000.00",
  "is_default": true,
  "status": 1
}
```

计算运费：

```json
{
  "sku_id": 1,
  "quantity": 2,
  "order_amount": "2598.00"
}
```

返回：

```json
{
  "code": "00000",
  "msg": "成功",
  "data": {
    "shipping_fee": "160.00",
    "is_free_shipping": false,
    "template_id": 1,
    "template_name": "大件家具运费",
    "charge_units": "70.0000"
  }
}
```

## 11. 前端联调注意点

- 商品列表用 `pageNum/pageSize`，不是 `page/page_size`。
- 商品创建时最省调用次数的方式是一次提交 `specs + skus + images + tag_ids`。
- SKU 的 `spec_values` 是对象，如 `{ "颜色": "灰色", "尺寸": "三人位" }`。
- 商品更新如果不想替换 SKU，不要传 `skus` 字段。
- 商品选择分类后，先拉 `/api/v1/product/category-specs?category={categoryId}&pageSize=100`，把模板转为 `specs` 表格；后续用户改值只影响当前商品。
- 商品更新如果不想替换商品图片关系，不要传 `images` 字段。
- 上传组件拿到 `/api/v1/files` 返回的 `url` 后，主图写 `main_image`，多图写 `images[].url`。
- 图片库页面使用 `/api/v1/product/image-library`；商品图片关系页面使用 `/api/v1/product/images`。
- 运费计算只做基础模板计费，不含区域差异价。
- 当前商品接口未强制登录，保持了原商品模块的开放联调方式；后续要上权限时再统一接入项目鉴权。
