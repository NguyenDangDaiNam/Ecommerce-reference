import math
import uuid
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session, joinedload

from app.api.deps import any_user, get_db
from app.core.config import settings
from app.core.constants import ProductStatus
from app.models import Category, Product, User, WalletTransaction
from app.schemas.catalog import ProductResponse
from app.services.vietqr import build_vietqr_image_url

router = APIRouter(prefix="/seller-services", tags=["seller-services"])

PERSONAL_LISTING_LIMIT = 5
VAT_RATE = Decimal("0.08")
PRO_BOOST_DISCOUNT = Decimal("0.80")  # Giảm 20% phí đẩy tin cho Cửa hàng

BOOST_PACKAGES: dict[str, dict] = {
    "push_1d": {
        "name": "Đẩy tin 1 ngày",
        "base_price": Decimal("5000"),
        "days": 1,
        "boost_type": 1,
    },
    "push_3d": {
        "name": "Đẩy tin 3 ngày",
        "base_price": Decimal("14000"),
        "days": 3,
        "boost_type": 1,
    },
    "push_7d": {
        "name": "Đẩy tin 7 ngày",
        "base_price": Decimal("32000"),
        "days": 7,
        "boost_type": 1,
    },
    "priority_7d": {
        "name": "Tin ưu tiên (Top đầu 7 ngày)",
        "base_price": Decimal("30000"),
        "days": 7,
        "boost_type": 2,
    },
}

STORE_PLANS: dict[str, dict] = {
    "1m": {"name": "Gói Cửa hàng 1 tháng", "base_price": Decimal("199000"), "days": 30},
    "3m": {"name": "Gói Cửa hàng 3 tháng", "base_price": Decimal("500000"), "days": 90},
    "6m": {"name": "Gói Cửa hàng 6 tháng", "base_price": Decimal("900000"), "days": 180},
}


def _naive_utcnow() -> datetime:
    return datetime.utcnow()


def _is_pro_active(user: User, now: datetime | None = None) -> bool:
    if not user.is_pro_store:
        return False
    ref = now or _naive_utcnow()
    exp = user.store_expires_at
    if exp is not None and exp.tzinfo is not None:
        exp = exp.replace(tzinfo=None)
    return exp is None or exp > ref


def _active_boost_rank(product: Product, now: datetime) -> int:
    exp = product.boost_expires_at
    if exp is not None and exp.tzinfo is not None:
        exp = exp.replace(tzinfo=None)
    if product.boost_type in (1, 2) and exp is not None and exp > now:
        return int(product.boost_type)
    return 0


def _serialize_wallet_tx(tx: WalletTransaction) -> dict:
    return {
        "wallet_tx_id": tx.wallet_tx_id,
        "tx_type": tx.tx_type,
        "amount": float(tx.amount or 0),
        "vat_amount": float(tx.vat_amount or 0),
        "balance_before": float(tx.balance_before or 0),
        "balance_after": float(tx.balance_after or 0),
        "status": tx.status,
        "reference_code": tx.reference_code,
        "description": tx.description,
        "product_id": tx.product_id,
        "created_at": tx.created_at.isoformat() if tx.created_at else None,
    }


# ---------- Schemas ----------


class TopupRequest(BaseModel):
    amount: Decimal = Field(..., ge=Decimal("10000"), le=Decimal("50000000"))


class BoostRequest(BaseModel):
    package_code: str = Field(..., pattern="^(push_1d|push_3d|push_7d|priority_7d)$")


class StoreSubscribeRequest(BaseModel):
    plan_code: str = Field(..., pattern="^(1m|3m|6m)$")
    store_name: str = Field(..., min_length=2, max_length=120)
    store_description: str | None = Field(None, max_length=1000)
    store_policies: list[str] = Field(default_factory=list, max_length=4)


class StoreProfileUpdateRequest(BaseModel):
    store_name: str = Field(..., min_length=2, max_length=120)
    store_description: str | None = Field(None, max_length=1000)
    store_policies: list[str] = Field(default_factory=list, max_length=4)


# ---------- Endpoints ----------


@router.get("/wallet/me")
def get_my_wallet(
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    now = _naive_utcnow()
    user = db.query(User).filter(User.user_id == current_user.user_id).first()
    is_pro = _is_pro_active(user, now)
    active_count = (
        db.query(func.count(Product.product_id))
        .filter(
            Product.seller_id == user.user_id,
            Product.is_deleted == False,
            Product.status.in_((ProductStatus.PENDING, ProductStatus.APPROVED)),
        )
        .scalar()
        or 0
    )
    txs = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.user_id == user.user_id)
        .order_by(WalletTransaction.created_at.desc(), WalletTransaction.wallet_tx_id.desc())
        .limit(20)
        .all()
    )
    return {
        "user_id": user.user_id,
        "balance": float(user.balance or 0),
        "is_pro_store": is_pro,
        "store_name": user.store_name if is_pro else None,
        "store_description": user.store_description,
        "store_expires_at": user.store_expires_at.isoformat() if user.store_expires_at else None,
        "store_policies": list(user.store_policies or []),
        "active_listing_count": int(active_count),
        "listing_limit": None if is_pro else PERSONAL_LISTING_LIMIT,
        "transactions": [_serialize_wallet_tx(t) for t in txs],
    }


@router.post("/wallet/topup")
def create_wallet_topup(
    body: TopupRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    amount = body.amount.quantize(Decimal("1"))
    ref_code = f"NAP{current_user.user_id}_{uuid.uuid4().hex[:8].upper()}"
    memo = f"OLDSHOP {ref_code}"

    tx = WalletTransaction(
        user_id=current_user.user_id,
        tx_type="TOPUP",
        amount=amount,
        vat_amount=Decimal("0"),
        balance_before=Decimal(str(current_user.balance or 0)),
        balance_after=Decimal(str(current_user.balance or 0)),
        status=0,
        reference_code=ref_code,
        description=f"Nạp Ví OldShop ({int(amount):,}đ)",
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)

    qr_url = build_vietqr_image_url(amount, memo)
    return {
        "wallet_tx_id": tx.wallet_tx_id,
        "reference_code": ref_code,
        "amount": float(amount),
        "transfer_memo": memo,
        "qr_url": qr_url,
        "bank_name": settings.VIETQR_BANK_NAME,
        "account_no": settings.VIETQR_ACCOUNT_NO,
        "account_name": settings.VIETQR_ACCOUNT_NAME,
        "status": tx.status,
    }


@router.post("/wallet/topup/{reference_code}/confirm-demo")
def confirm_wallet_topup_demo(
    reference_code: str,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    tx = (
        db.query(WalletTransaction)
        .filter(
            WalletTransaction.reference_code == reference_code,
            WalletTransaction.user_id == current_user.user_id,
            WalletTransaction.tx_type == "TOPUP",
        )
        .with_for_update()
        .first()
    )
    if not tx:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giao dịch nạp tiền.")

    if tx.status == 1:
        user = db.query(User).filter(User.user_id == current_user.user_id).first()
        return {
            "message": "Giao dịch nạp tiền đã được xác nhận trước đó.",
            "balance": float(user.balance or 0),
            "reference_code": reference_code,
        }

    user = db.query(User).filter(User.user_id == current_user.user_id).with_for_update().first()
    before = Decimal(str(user.balance or 0))
    after = before + Decimal(str(tx.amount))
    user.balance = after
    tx.balance_before = before
    tx.balance_after = after
    tx.status = 1
    db.commit()

    return {
        "message": f"Đã nạp thành công {int(tx.amount):,}đ vào Ví OldShop!",
        "balance": float(after),
        "reference_code": reference_code,
    }


@router.post("/boost/{product_id}")
def boost_product(
    product_id: int,
    body: BoostRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    pkg = BOOST_PACKAGES.get(body.package_code)
    if not pkg:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Gói đẩy tin không hợp lệ.")

    now = _naive_utcnow()
    product = (
        db.query(Product)
        .filter(Product.product_id == product_id, Product.is_deleted == False)
        .with_for_update()
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm.")
    if product.seller_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn chỉ có thể đẩy tin do mình đăng.")
    if product.status not in (ProductStatus.PENDING, ProductStatus.APPROVED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chỉ có thể đẩy tin đang chờ duyệt hoặc đang hiển thị.",
        )

    user = db.query(User).filter(User.user_id == current_user.user_id).with_for_update().first()
    is_pro = _is_pro_active(user, now)
    base_fee = pkg["base_price"]
    if is_pro:
        base_fee = (base_fee * PRO_BOOST_DISCOUNT).quantize(Decimal("1"))
    vat_amount = (base_fee * VAT_RATE).quantize(Decimal("1"))
    total_amount = base_fee + vat_amount

    before = Decimal(str(user.balance or 0))
    if before < total_amount:
        missing = int(total_amount - before)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Số dư Ví OldShop không đủ. Bạn còn thiếu {missing:,}đ, vui lòng nạp thêm ví.",
        )

    after = before - total_amount
    user.balance = after

    product.boost_type = pkg["boost_type"]
    current_exp = product.boost_expires_at
    if current_exp is not None and current_exp.tzinfo is not None:
        current_exp = current_exp.replace(tzinfo=None)
    start_from = current_exp if (current_exp is not None and current_exp > now) else now
    product.boost_expires_at = start_from + timedelta(days=pkg["days"])
    product.boost_fee_paid = Decimal(str(product.boost_fee_paid or 0)) + base_fee

    ref_code = f"BST{product_id}_{uuid.uuid4().hex[:8].upper()}"
    discount_note = " (giảm 20% Cửa hàng)" if is_pro else ""
    db.add(
        WalletTransaction(
            user_id=user.user_id,
            tx_type="BOOST",
            amount=total_amount,
            vat_amount=vat_amount,
            balance_before=before,
            balance_after=after,
            status=1,
            reference_code=ref_code,
            description=f"{pkg['name']} cho tin #{product_id}{discount_note}",
            product_id=product_id,
        )
    )
    db.commit()

    return {
        "message": f"Đã kích hoạt {pkg['name']} thành công!",
        "product_id": product_id,
        "boost_type": product.boost_type,
        "boost_expires_at": product.boost_expires_at.isoformat(),
        "base_fee": float(base_fee),
        "vat_amount": float(vat_amount),
        "total_paid": float(total_amount),
        "balance": float(after),
        "is_pro_discount": is_pro,
    }


@router.get("/listing-positions")
def get_listing_positions(
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    now = _naive_utcnow()
    my_products = (
        db.query(Product, Category.name.label("category_name"))
        .join(Category, Product.category_id == Category.category_id)
        .filter(
            Product.seller_id == current_user.user_id,
            Product.status == ProductStatus.APPROVED,
            Product.is_deleted == False,
        )
        .all()
    )

    page_size = 12
    results = []
    for prod, category_name in my_products:
        group_q = (
            db.query(Product.product_id, Product.boost_type, Product.boost_expires_at, Product.created_at)
            .filter(
                Product.category_id == prod.category_id,
                Product.status == ProductStatus.APPROVED,
                Product.is_deleted == False,
            )
        )
        if prod.pickup_province:
            group_q = group_q.filter(Product.pickup_province == prod.pickup_province)

        peers = group_q.all()
        active_boost_expr = case(
            (and_(Product.boost_type == 2, Product.boost_expires_at > now), 2),
            (and_(Product.boost_type == 1, Product.boost_expires_at > now), 1),
            else_=0,
        )
        ordered = (
            group_q.order_by(active_boost_expr.desc(), Product.created_at.desc(), Product.product_id.desc()).all()
        )
        rank = 1
        for idx, row in enumerate(ordered, start=1):
            if row.product_id == prod.product_id:
                rank = idx
                break
        total = max(1, len(peers))
        page_number = math.ceil(rank / page_size)
        total_pages = math.ceil(total / page_size)

        results.append(
            {
                "product_id": prod.product_id,
                "rank": rank,
                "total_in_group": total,
                "page_number": page_number,
                "total_pages": total_pages,
                "category_name": category_name,
                "province": prod.pickup_province or "Toàn quốc",
                "boost_type": _active_boost_rank(prod, now),
                "boost_expires_at": prod.boost_expires_at.isoformat() if prod.boost_expires_at else None,
                "expires_at": prod.expires_at.isoformat() if prod.expires_at else None,
            }
        )
    return results


@router.post("/store/subscribe")
def subscribe_store(
    body: StoreSubscribeRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    plan = STORE_PLANS.get(body.plan_code)
    if not plan:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Gói Cửa hàng không hợp lệ.")

    now = _naive_utcnow()
    base_price = plan["base_price"]
    vat_amount = (base_price * VAT_RATE).quantize(Decimal("1"))
    total_amount = base_price + vat_amount

    user = db.query(User).filter(User.user_id == current_user.user_id).with_for_update().first()
    before = Decimal(str(user.balance or 0))
    if before < total_amount:
        missing = int(total_amount - before)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Số dư Ví OldShop không đủ. Bạn còn thiếu {missing:,}đ, vui lòng nạp thêm ví.",
        )

    after = before - total_amount
    user.balance = after
    user.is_pro_store = True
    user.store_name = body.store_name.strip()
    user.store_description = (body.store_description or "").strip() or None
    user.store_policies = [p.strip() for p in body.store_policies if p.strip()][:4]

    current_exp = user.store_expires_at
    if current_exp is not None and current_exp.tzinfo is not None:
        current_exp = current_exp.replace(tzinfo=None)
    start_from = current_exp if (current_exp is not None and current_exp > now) else now
    user.store_expires_at = start_from + timedelta(days=plan["days"])

    ref_code = f"STR{user.user_id}_{uuid.uuid4().hex[:8].upper()}"
    db.add(
        WalletTransaction(
            user_id=user.user_id,
            tx_type="STORE_PRO",
            amount=total_amount,
            vat_amount=vat_amount,
            balance_before=before,
            balance_after=after,
            status=1,
            reference_code=ref_code,
            description=f"{plan['name']} — {user.store_name}",
        )
    )
    db.commit()

    return {
        "message": f"Chúc mừng! Bạn đã kích hoạt {plan['name']} thành công.",
        "is_pro_store": True,
        "store_name": user.store_name,
        "store_description": user.store_description,
        "store_policies": list(user.store_policies or []),
        "store_expires_at": user.store_expires_at.isoformat(),
        "balance": float(after),
        "base_price": float(base_price),
        "vat_amount": float(vat_amount),
        "total_paid": float(total_amount),
    }


@router.put("/store/profile")
def update_store_profile(
    body: StoreProfileUpdateRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.user_id == current_user.user_id).first()
    if not _is_pro_active(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vui lòng nâng cấp lên tài khoản Cửa hàng để cập nhật thông tin gian hàng.",
        )
    user.store_name = body.store_name.strip()
    user.store_description = (body.store_description or "").strip() or None
    user.store_policies = [p.strip() for p in body.store_policies if p.strip()][:4]
    db.commit()

    return {
        "message": "Đã cập nhật thông tin cửa hàng!",
        "store_name": user.store_name,
        "store_description": user.store_description,
        "store_policies": list(user.store_policies or []),
    }


@router.get("/store/{seller_id}")
def get_public_store(seller_id: int, db: Session = Depends(get_db)):
    seller = (
        db.query(User)
        .filter(User.user_id == seller_id, User.is_deleted == False)
        .first()
    )
    if not seller:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người bán.")

    now = _naive_utcnow()
    is_pro = _is_pro_active(seller, now)
    active_boost_expr = case(
        (and_(Product.boost_type == 2, Product.boost_expires_at > now), 2),
        (and_(Product.boost_type == 1, Product.boost_expires_at > now), 1),
        else_=0,
    )
    products = (
        db.query(Product)
        .join(Category, Product.category_id == Category.category_id)
        .options(joinedload(Product.product_images), joinedload(Product.seller))
        .filter(
            Product.seller_id == seller_id,
            Product.status == ProductStatus.APPROVED,
            Product.is_deleted == False,
            Category.is_deleted == False,
        )
        .order_by(active_boost_expr.desc(), Product.created_at.desc(), Product.product_id.desc())
        .all()
    )

    return {
        "seller_id": seller.user_id,
        "username": seller.username,
        "full_name": seller.full_name,
        "avatar_url": seller.avatar_url,
        "trust_score": float(seller.trust_score or 0),
        "is_pro_store": is_pro,
        "store_name": seller.store_name if is_pro else None,
        "store_description": seller.store_description if is_pro else None,
        "store_policies": list(seller.store_policies or []) if is_pro else [],
        "created_at": seller.created_at.isoformat() if seller.created_at else None,
        "total_products": len(products),
        "products": [ProductResponse.model_validate(p).model_dump() for p in products],
    }
