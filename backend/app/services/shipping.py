"""Server-side shipping fee calculator for C2C orders (per-seller parcel)."""

import math
from decimal import Decimal

from app.core.slug import slugify
from app.models import Product

BASE_SAME_PROVINCE = Decimal("20000")
BASE_INTER_PROVINCE = Decimal("35000")
INCLUDED_WEIGHT_GRAMS = 1000
EXTRA_STEP_GRAMS = 500
EXTRA_STEP_FEE = Decimal("5000")
DEFAULT_ITEM_WEIGHT_GRAMS = 500
MAX_SHIPPING_FEE = Decimal("150000")

_PROVINCE_ALIASES = {
    "tp-hcm": "ho-chi-minh",
    "tphcm": "ho-chi-minh",
    "hcm": "ho-chi-minh",
    "tp-ho-chi-minh": "ho-chi-minh",
    "thanh-pho-ho-chi-minh": "ho-chi-minh",
    "sai-gon": "ho-chi-minh",
    "tp-ha-noi": "ha-noi",
    "hn": "ha-noi",
    "thanh-pho-ha-noi": "ha-noi",
    "tp-da-nang": "da-nang",
    "thanh-pho-da-nang": "da-nang",
    "tp-can-tho": "can-tho",
    "tp-hai-phong": "hai-phong",
}


def normalize_province(province: str | None) -> str:
    if not province or not province.strip():
        return ""
    key = slugify(province)
    return _PROVINCE_ALIASES.get(key, key)


def calculate_seller_shipping(
    items: list[tuple[Product, int]],
    shipping_province: str | None,
) -> dict:
    """Calculate shipping fee for one seller's parcel.

    - All items O2O meetup (`transfer_method == 2`): 0 VND.
    - Same province: 20,000 VND for first 1,000g.
    - Inter-province: 35,000 VND for first 1,000g.
    - Extra weight: +5,000 VND per 500g above 1,000g, capped at 150,000 VND.
    """
    shipped = [(p, qty) for p, qty in items if (p.transfer_method or 1) == 1]
    if not shipped:
        return {
            "shipping_fee": Decimal("0"),
            "weight_grams": 0,
            "is_o2o": True,
            "same_province": True,
            "label": "Gặp mặt trực tiếp (O2O) - Miễn phí",
        }

    src = normalize_province(next((p.pickup_province for p, _ in shipped if p.pickup_province), None))
    dst = normalize_province(shipping_province)
    same_province = bool(src and dst and src == dst)

    total_weight = sum((p.weight_grams or DEFAULT_ITEM_WEIGHT_GRAMS) * qty for p, qty in shipped)
    base_fee = BASE_SAME_PROVINCE if same_province else BASE_INTER_PROVINCE
    extra_units = math.ceil(max(0, total_weight - INCLUDED_WEIGHT_GRAMS) / EXTRA_STEP_GRAMS)
    fee = min(base_fee + Decimal(extra_units) * EXTRA_STEP_FEE, MAX_SHIPPING_FEE)

    route_label = "Nội tỉnh" if same_province else "Liên tỉnh"
    kg = total_weight / 1000
    return {
        "shipping_fee": fee,
        "weight_grams": total_weight,
        "is_o2o": False,
        "same_province": same_province,
        "label": f"{route_label} ({kg:.1f}kg)",
    }
