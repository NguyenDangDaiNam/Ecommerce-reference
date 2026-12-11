"""Revenue time series shared by the admin and seller dashboards."""

import calendar
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import extract, func
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus
from app.models import Order
from app.schemas.moderation import RevenuePoint

VN_OFFSET = timedelta(hours=7)  # timestamps are stored in UTC; buckets follow Vietnam local time
RECOGNISED_STATUSES = (OrderStatus.DELIVERED, OrderStatus.COMPLETED)


def revenue_series(db: Session, view: str, seller_id: int | None = None) -> list[RevenuePoint]:
    """Per-month (view="year") or per-day (view="month") figures for delivered/completed orders.

    Seller charts report goods value + seller payout; the admin chart reports GMV + platform fee.
    """
    now = datetime.utcnow() + VN_OFFSET
    recognised_at = func.coalesce(Order.completed_at, Order.delivered_at, Order.order_date) + VN_OFFSET
    by_seller = seller_id is not None

    bucket = extract("month" if view == "year" else "day", recognised_at)
    query = (
        db.query(
            bucket.label("bucket"),
            func.coalesce(func.sum(Order.total_amount if by_seller else Order.final_amount), 0),
            func.coalesce(func.sum(Order.seller_payout if by_seller else Order.platform_fee), 0),
            func.count(Order.order_id),
        )
        .filter(
            Order.order_status.in_(RECOGNISED_STATUSES),
            Order.is_deleted == False,
            extract("year", recognised_at) == now.year,
        )
        .group_by("bucket")
    )
    if view == "month":
        query = query.filter(extract("month", recognised_at) == now.month)
    if by_seller:
        query = query.filter(Order.seller_id == seller_id)

    found = {int(b): (gmv, revenue, count) for b, gmv, revenue, count in query.all()}

    if view == "year":
        keys = range(1, 13)
        label = "T{}".format
    else:
        keys = range(1, calendar.monthrange(now.year, now.month)[1] + 1)
        label = "Ngày {}".format
    zero = (Decimal("0"), Decimal("0"), 0)
    return [
        RevenuePoint(label=label(k), gmv=found.get(k, zero)[0], revenue=found.get(k, zero)[1], orders=found.get(k, zero)[2])
        for k in keys
    ]
