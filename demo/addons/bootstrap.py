"""初始化全新数据库的演示数据。订单、商品和联系方式均为虚构。"""

from datetime import datetime, timedelta, timezone

from neo4j import GraphDatabase
from sqlalchemy import insert, select

from actions.db import engine
from actions.db_table_class import (
    Base,
    Logistics,
    LogisticsCompany,
    LogisticsComplaint,
    OrderDetail,
    OrderInfo,
    OrderStatus,
    PostsaleReason,
    PostsaleStatus,
    ProductCategory,
    ReceiveInfo,
    Region,
    SkuInfo,
    UserInfo,
    t_order_logistics,
)
from support_assistant.shared.config import EndpointsConfig


PRODUCTS = [
    {"id": "DEMO-SKU-01", "name": "示例轻量无线鼠标", "attribute": "静音按键", "price": 89},
    {"id": "DEMO-SKU-02", "name": "示例折叠电脑支架", "attribute": "六档高度", "price": 119},
    {"id": "DEMO-SKU-03", "name": "示例桌面收纳盒", "attribute": "分隔收纳", "price": 49},
    {"id": "DEMO-SKU-04", "name": "示例便携键盘", "attribute": "蓝牙连接", "price": 159},
]


def seed_mysql() -> None:
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    with engine.begin() as connection:
        if connection.scalar(select(UserInfo.user_id).where(UserInfo.user_id == "1001")):
            return

        connection.execute(insert(OrderStatus), [
            {"order_status": status, "status_code": code}
            for status, code in [
                ("待支付", 300), ("已取消", 305), ("待发货", 310), ("已发货", 320),
                ("已签收", 330), ("已完成", 340), ("售后中", 400),
            ]
        ])
        connection.execute(insert(PostsaleStatus), [
            {"postsale_status": "审核中", "status_code": 410, "is_refund": 1, "is_return": 1, "is_exchange": 1},
        ])
        connection.execute(insert(UserInfo), [{"user_id": "1001"}, {"user_id": "1002"}])
        connection.execute(insert(Region), [
            {"province": "示例省", "city": "示例市", "district": "演示区"},
            {"province": "示例省", "city": "示例市", "district": "测试区"},
        ])
        connection.execute(insert(ReceiveInfo), [
            {
                "receive_id": f"DEMO-ADDRESS-{index}", "user_id": user_id,
                "receiver_name": name, "receiver_phone": "000-0000-0000",
                "receive_province": "示例省", "receive_city": "示例市", "receive_district": district,
                "receive_street_address": "演示路 1 号（虚构）",
            }
            for index, (user_id, name, district) in enumerate([
                ("1001", "示例用户甲", "演示区"),
                ("1002", "示例用户乙", "测试区"),
            ], start=1)
        ])
        connection.execute(insert(ProductCategory), {"product_category": "桌面用品"})
        connection.execute(insert(SkuInfo), [
            {
                "sku_id": item["id"], "sku_name": item["name"], "sku_price": item["price"],
                "sku_category": "桌面用品", "sku_count": 50,
            }
            for item in PRODUCTS
        ])
        connection.execute(insert(PostsaleReason), [
            {"postsale_reason": "包装破损", "product_category": "桌面用品"},
            {"postsale_reason": "商品与描述不符", "product_category": "桌面用品"},
        ])
        connection.execute(insert(LogisticsCompany), [
            {"company_name": "示例快递"}, {"company_name": "演示配送"},
        ])
        connection.execute(insert(LogisticsComplaint), [
            {"logistics_status": "运输中", "logistics_complaint": "配送超时"},
            {"logistics_status": "已签收", "logistics_complaint": "签收异常"},
        ])

        for index, (item, status) in enumerate(zip(
            PRODUCTS, ("已签收", "已发货", "待发货", "已签收")
        ), start=1):
            first_user = index <= 3
            order_id = f"DEMO-ORDER-{index:02d}"
            created = now - timedelta(days=4, hours=index)
            delivered = now - timedelta(days=1) if status == "已签收" else None
            connection.execute(insert(OrderInfo), {
                "order_id": order_id, "order_status": status, "create_time": created,
                "user_id": "1001" if first_user else "1002",
                "receive_id": "DEMO-ADDRESS-1" if first_user else "DEMO-ADDRESS-2",
                "payment_time": created + timedelta(minutes=2), "delivered_time": delivered,
            })
            connection.execute(insert(OrderDetail), {
                "order_detail_id": f"DEMO-LINE-{index:02d}", "order_id": order_id,
                "sku_id": item["id"], "sku_name": item["name"], "sku_count": 1,
                "total_amount": item["price"], "final_amount": item["price"], "discount_amount": 0,
            })
            if status in {"已签收", "已发货"}:
                logistics_id = f"DEMO-SHIP-{index:02d}"
                milestone = "已签收" if delivered else "运输中"
                updated = delivered or (now - timedelta(hours=2))
                connection.execute(insert(Logistics), {
                    "logistics_id": logistics_id, "create_time": created + timedelta(hours=4),
                    "delivered_time": delivered,
                    "logistics_tracking": f"{updated:%Y-%m-%d %H:%M:%S} 示例市演示站 {milestone}",
                })
                connection.execute(insert(t_order_logistics), {
                    "order_id": order_id, "logistics_id": logistics_id,
                })


def seed_neo4j() -> None:
    store = EndpointsConfig.load().vector_store.to_connect_config()
    with GraphDatabase.driver(store["uri"], auth=(store["user"], store["password"])) as driver:
        driver.execute_query(
            """
            UNWIND $products AS row
            MERGE (c1:Category1 {category1_name: '办公用品'})
            MERGE (c2:Category2 {category2_name: '桌面用品'})
            MERGE (c3:Category3 {category3_name: '桌面配件'})
            MERGE (brand:Trademark {trademark_name: '演示品牌'})
            MERGE (spu:SPU {spu_name: row.name})
            MERGE (sku:SKU {sku_id: row.id})
            SET sku.sku_name = row.name, sku.price = row.price
            MERGE (attr:Attr {attr_value: row.attribute})
            MERGE (c1)-[:HAS_CATEGORY]->(c2)
            MERGE (c2)-[:HAS_CATEGORY]->(c3)
            MERGE (c3)-[:HAS_PRODUCT]->(spu)
            MERGE (spu)-[:HAS_VARIANT]->(sku)
            MERGE (spu)-[:OF_BRAND]->(brand)
            MERGE (sku)-[:HAS_ATTRIBUTE]->(attr)
            """,
            products=PRODUCTS,
        )


if __name__ == "__main__":
    seed_mysql()
    seed_neo4j()
    from runpy import run_module

    run_module("addons.create_indexing", run_name="__main__")
