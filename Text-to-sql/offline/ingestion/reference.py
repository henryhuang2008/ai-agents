"""Verify starter business questions against source-table reference queries."""

from datetime import date
import json
from pathlib import Path

from .database import ADMIN_ROLE, DELIVERY_ROLE, SALES_ROLE, LocalDatabase


PERIOD = (date(2018, 1, 1), date(2019, 1, 1))

CASES = (
    (
        "monthly_item_sales", SALES_ROLE, PERIOD,
        """
        SELECT date_trunc('month', purchased_at)::date, sum(price)
        FROM analytics.sales_items
        WHERE order_status = 'delivered' AND purchased_at >= %s AND purchased_at < %s
        GROUP BY 1 ORDER BY 1
        """,
        """
        SELECT date_trunc('month', o.order_purchase_timestamp)::date, sum(i.price)
        FROM commerce.orders o JOIN commerce.order_items i ON i.order_id = o.order_id
        WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= %s
              AND o.order_purchase_timestamp < %s
        GROUP BY 1 ORDER BY 1
        """,
    ),
    (
        "top_categories", SALES_ROLE, PERIOD,
        """
        SELECT coalesce(category, 'Unknown'), sum(price) AS sales
        FROM analytics.sales_items
        WHERE order_status = 'delivered' AND purchased_at >= %s AND purchased_at < %s
        GROUP BY 1 ORDER BY sales DESC, 1 LIMIT 5
        """,
        """
        SELECT coalesce(t.product_category_name_english, 'Unknown'), sum(i.price) AS sales
        FROM commerce.orders o JOIN commerce.order_items i ON i.order_id = o.order_id
        JOIN commerce.products p ON p.product_id = i.product_id
        LEFT JOIN commerce.category_translations t ON t.product_category_name = p.product_category_name
        WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= %s
              AND o.order_purchase_timestamp < %s
        GROUP BY 1 ORDER BY sales DESC, 1 LIMIT 5
        """,
    ),
    (
        "repeat_customer_rate", SALES_ROLE, PERIOD,
        """
        SELECT customers, repeat_customers, repeat_customer_rate
        FROM analytics.sales_customer_repeat_yearly
        WHERE purchase_year >= extract(year FROM %s::date)::integer
          AND purchase_year < extract(year FROM %s::date)::integer
        """,
        """
        WITH delivered_customers AS (
            SELECT c.customer_unique_id, count(DISTINCT o.order_id) AS orders
            FROM commerce.orders o JOIN commerce.customers c ON c.customer_id = o.customer_id
            WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= %s
                  AND o.order_purchase_timestamp < %s
            GROUP BY c.customer_unique_id
        )
        SELECT count(*), count(*) FILTER (WHERE orders > 1),
               count(*) FILTER (WHERE orders > 1)::numeric / nullif(count(*), 0)
        FROM delivered_customers
        """,
    ),
    (
        "late_delivery_rate", DELIVERY_ROLE, PERIOD,
        """
        SELECT count(late_delivery), count(*) FILTER (WHERE late_delivery),
               count(*) FILTER (WHERE late_delivery)::numeric / nullif(count(late_delivery), 0)
        FROM analytics.delivery_orders WHERE purchased_at >= %s AND purchased_at < %s
        """,
        """
        SELECT count(*), count(*) FILTER (WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date),
               count(*) FILTER (WHERE order_delivered_customer_date::date > order_estimated_delivery_date::date)::numeric / nullif(count(*), 0)
        FROM commerce.orders
        WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL
          AND order_estimated_delivery_date IS NOT NULL AND order_purchase_timestamp >= %s
          AND order_purchase_timestamp < %s
        """,
    ),
    (
        "top_seller_late_delivery_rate", DELIVERY_ROLE, PERIOD,
        """
        SELECT seller_id, count(late_delivery), count(*) FILTER (WHERE late_delivery),
               count(*) FILTER (WHERE late_delivery)::numeric / nullif(count(late_delivery), 0) AS rate
        FROM analytics.seller_delivery_orders WHERE purchased_at >= %s AND purchased_at < %s
        GROUP BY seller_id HAVING count(late_delivery) >= 50 ORDER BY rate DESC, seller_id LIMIT 10
        """,
        """
        WITH seller_orders AS (SELECT DISTINCT seller_id, order_id FROM commerce.order_items)
        SELECT s.seller_id, count(*),
               count(*) FILTER (WHERE o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date),
               count(*) FILTER (WHERE o.order_delivered_customer_date::date > o.order_estimated_delivery_date::date)::numeric / nullif(count(*), 0) AS rate
        FROM seller_orders s JOIN commerce.orders o ON o.order_id = s.order_id
        WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL
          AND o.order_estimated_delivery_date IS NOT NULL AND o.order_purchase_timestamp >= %s
          AND o.order_purchase_timestamp < %s
        GROUP BY s.seller_id HAVING count(*) >= 50 ORDER BY rate DESC, s.seller_id LIMIT 10
        """,
    ),
)


def verify_reference_results(config: LocalDatabase, report_path: Path) -> None:
    results = {}
    with config.connect(ADMIN_ROLE) as source, config.connect(SALES_ROLE) as sales, config.connect(DELIVERY_ROLE) as delivery:
        source.execute("SET TRANSACTION READ ONLY")
        profiles = {SALES_ROLE: sales, DELIVERY_ROLE: delivery}
        for name, role, parameters, view_query, source_query in CASES:
            actual = profiles[role].execute(view_query, parameters).fetchall()
            expected = source.execute(source_query, parameters).fetchall()
            if not actual or actual != expected:
                raise RuntimeError(f"Reporting view mismatch for reference question {name}.")
            results[name] = {"profile": role, "matched": True, "rows": actual}

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps({"date_range": PERIOD, "cases": results}, default=str, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(results)} business reference results against the source tables. See {report_path}.")
