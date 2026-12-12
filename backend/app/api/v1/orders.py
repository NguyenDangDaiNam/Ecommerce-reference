import json
import logging
import uuid
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import any_user, customer, get_current_admin, get_current_moderator, get_db
from app.core.config import settings
from app.core.constants import OrderStatus, PaymentStatus, RoleId, TransactionStatus
from app.crud.order import calculate_discount, crud_order
from app.crud.shopping_cart import crud_cart
from app.models import ContactInfo, Dispute, Order, PaymentMethod, Product, Transaction, User
from app.schemas import (
    DisputeCreate,
    DisputeResolve,
    DisputeResponse,
    OrderCreate,
    OrderResponse,
    OrderUpdate,
    OrderWithDetailsResponse,
    PaymentMethodResponse,
    ShippingEstimateRequest,
    ShippingEstimateResponse,
    VietQRInfoResponse,
    VietQRWebhookPayload,
    VietQRWebhookResponse,
    VoucherCheckResponse,
)
from app.services import paypal
from app.services.fraud_detection import issue_fraud_challenge, score_transaction, verify_fraud_challenge
from app.services.storage import save_image
from app.services.vietqr import (
    build_transfer_memo,
    build_vietqr_image_url,
    sign_webhook_payload,
    verify_webhook_signature,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


def _get_order_for(db: Session, order_id: int, user: User) -> tuple[Order, bool, bool]:
    """Return the order plus (is_admin, is_seller) flags; 403 if the user has nothing to do with it."""
    order = crud_order.get_by_id(db, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    is_admin = user.has_role(RoleId.ADMIN)
    is_seller = order.seller_id == user.user_id
    if not (is_admin or is_seller or order.buyer_id == user.user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    return order, is_admin, is_seller


def _get_own_contact(db: Session, contact_id: int, user: User) -> ContactInfo:
    contact = (
        db.query(ContactInfo)
        .filter(
            ContactInfo.contact_id == contact_id,
            ContactInfo.user_id == user.user_id,
            ContactInfo.is_deleted == False,
        )
        .first()
    )
    if not contact:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid contact information")
    return contact


def _validate_items(db: Session, order_in: OrderCreate, buyer: User) -> None:
    ids = [item.product_id for item in order_in.order_items]
    products = {p.product_id: p for p in db.query(Product).filter(Product.product_id.in_(ids)).all()}
    for product_id in ids:
        product = products.get(product_id)
        if not product or product.is_deleted:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Product {product_id} not found")
        if product.seller_id == buyer.user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"You cannot order your own product '{product.title}'"
            )


def _place_orders(db: Session, order_in: OrderCreate, buyer: User, contact: ContactInfo) -> list[Order]:
    return crud_order.create_orders(
        db=db,
        buyer_id=buyer.user_id,
        contact_id=order_in.contact_id,
        payment_method_id=order_in.payment_method_id,
        order_items=[item.model_dump() for item in order_in.order_items],
        shipping_fee=order_in.shipping_fee,
        voucher_code=order_in.voucher_code,
        notes=order_in.notes,
        shipping_address=order_in.shipping_address or contact.address,
        phone_number=order_in.phone_number or contact.phone_number,
        receiver_name=order_in.receiver_name or contact.full_name,
        shipping_province=order_in.shipping_province or contact.province,
    )


# ---------- lookups ----------


@router.get("/payment-methods", response_model=list[PaymentMethodResponse])
def get_payment_methods(db: Session = Depends(get_db)):
    return db.query(PaymentMethod).filter(PaymentMethod.is_deleted == False).all()


@router.get("/check-voucher/{code}", response_model=VoucherCheckResponse)
def check_voucher(
    code: str,
    order_amount: float = Query(..., description="Order subtotal, shipping excluded"),
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    amount = Decimal(str(order_amount))
    voucher = crud_order.get_valid_voucher(db, code, amount)
    return VoucherCheckResponse(
        voucher_id=voucher.voucher_id,
        code=voucher.code,
        discount_type=voucher.discount_type,
        discount_value=float(voucher.discount_value),
        calculated_discount=float(calculate_discount(voucher, amount)),
        description=voucher.description,
    )


@router.post("/estimate-shipping", response_model=ShippingEstimateResponse)
def estimate_shipping(
    payload: ShippingEstimateRequest,
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    """Calculate per-seller shipping fee server-side based on province, weight, and O2O mode."""
    province = payload.shipping_province
    if not province and payload.contact_id:
        contact = _get_own_contact(db, payload.contact_id, current_user)
        province = contact.province
    if not payload.order_items:
        return ShippingEstimateResponse(total_shipping_fee=Decimal("0"), parcels=[])
    return crud_order.estimate_shipping(
        db,
        [item.model_dump() for item in payload.order_items],
        shipping_province=province,
    )


@router.get("/seller", response_model=list[OrderResponse])
def get_seller_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    return crud_order.get_by_seller(db, seller_id=current_user.user_id, skip=skip, limit=limit)


@router.get("/group/{checkout_group_id}", response_model=list[OrderWithDetailsResponse])
def get_orders_by_group(
    checkout_group_id: UUID,
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    orders = crud_order.get_by_checkout_group(db, checkout_group_id, current_user.user_id)
    if not orders:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Checkout group not found")
    related_ids = [o.order_id for o in orders]
    for o in orders:
        o.related_order_ids = related_ids
    return orders


@router.post("/disputes/upload-evidence")
async def upload_dispute_evidence(
    files: list[UploadFile] = File(...),
    current_user: User = Depends(customer),
):
    """Upload up to 4 evidence images for a buyer dispute (stored in /media/disputes/)."""
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Vui lòng chọn ít nhất 1 ảnh minh chứng.")
    if len(files) > 4:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tối đa 4 ảnh minh chứng cho mỗi lần tải lên.")
    urls: list[str] = []
    for file in files:
        prefix = f"u{current_user.user_id}_{uuid.uuid4().hex[:8]}"
        url = await save_image(file, folder="disputes", prefix=prefix)
        urls.append(url)
    return {"urls": urls}


@router.get("/disputes", response_model=list[DisputeResponse])
def list_disputes(
    status_filter: int | None = Query(None, ge=0, le=2),
    moderator: User = Depends(get_current_moderator),
    db: Session = Depends(get_db),
):
    return crud_order.list_disputes_enriched(db, status_filter=status_filter)


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeResponse)
def resolve_dispute(
    dispute_id: int,
    payload: DisputeResolve,
    moderator: User = Depends(get_current_moderator),
    db: Session = Depends(get_db),
):
    return crud_order.resolve_dispute(
        db=db,
        dispute_id=dispute_id,
        resolver_id=moderator.user_id,
        resolution_status=payload.status,
        resolution_note=payload.resolution_note,
    )


@router.post("/webhooks/vietqr", response_model=VietQRWebhookResponse)
async def vietqr_webhook(
    request: Request,
    x_vietqr_signature: str | None = Header(default=None, alias="X-VietQR-Signature"),
    db: Session = Depends(get_db),
):
    """Receive bank transfer notifications secured with HMAC-SHA256 + idempotency_key."""
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, x_vietqr_signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Chữ ký webhook không hợp lệ (invalid X-VietQR-Signature).",
        )
    try:
        body_dict = json.loads(raw_body.decode("utf-8"))
        payload = VietQRWebhookPayload.model_validate(body_dict)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Payload webhook không hợp lệ: {exc}") from exc

    orders, idempotent = crud_order.confirm_online_payment(
        db=db,
        order_id=payload.order_id,
        amount=payload.amount,
        idempotency_key=payload.idempotency_key,
        provider_transaction_id=payload.provider_transaction_id,
        webhook_payload=body_dict,
    )
    order_ids = [o.order_id for o in orders]
    logger.info(
        "VietQR webhook processed",
        extra={"order_ids": order_ids, "idempotent": idempotent, "idempotency_key": payload.idempotency_key},
    )
    return VietQRWebhookResponse(
        status="already_processed" if idempotent else "ok",
        idempotent=idempotent,
        order_ids=order_ids,
        payment_status=orders[0].payment_status if orders else PaymentStatus.PAID_ESCROW_HELD,
        message=(
            "Giao dịch đã được ghi nhận trước đó (idempotent)."
            if idempotent
            else "Đã xác nhận thanh toán VietQR và đưa tiền vào ví Escrow đảm bảo."
        ),
    )


@router.get("", response_model=list[OrderResponse])
def list_orders(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    status_filter: int | None = Query(None),
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    return crud_order.get_by_buyer(db, current_user.user_id, status=status_filter, skip=skip, limit=limit)


@router.get("/{order_id}/vietqr", response_model=VietQRInfoResponse)
def get_vietqr_info(
    order_id: int,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    order, is_admin, _ = _get_order_for(db, order_id, current_user)
    if not (is_admin or order.buyer_id == current_user.user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    group_orders = crud_order.get_group_orders_for_payment(db, order)
    primary_id = group_orders[0].order_id
    total_amount = sum((Decimal(str(o.final_amount)) for o in group_orders), Decimal("0"))
    memo = build_transfer_memo(primary_id)
    now = datetime.utcnow()
    is_expired = bool(
        order.order_status == OrderStatus.PENDING
        and order.payment_status == PaymentStatus.UNPAID
        and order.payment_expires_at
        and order.payment_expires_at < now
    )
    return VietQRInfoResponse(
        order_id=primary_id,
        related_order_ids=[o.order_id for o in group_orders],
        bank_bin=settings.VIETQR_BANK_BIN,
        bank_name=settings.VIETQR_BANK_NAME,
        account_no=settings.VIETQR_ACCOUNT_NO,
        account_name=settings.VIETQR_ACCOUNT_NAME,
        amount=total_amount,
        transfer_memo=memo,
        qr_image_url=build_vietqr_image_url(total_amount, memo),
        order_status=order.order_status,
        payment_status=order.payment_status,
        payment_expires_at=order.payment_expires_at,
        is_expired=is_expired,
        sandbox_mode=settings.VIETQR_SANDBOX_MODE,
    )


@router.post("/{order_id}/vietqr/simulate-payment", response_model=VietQRWebhookResponse)
def simulate_vietqr_payment(
    order_id: int,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    """Sandbox helper: builds a signed VietQR webhook payload and runs the exact webhook pipeline."""
    if not settings.VIETQR_SANDBOX_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chế độ mô phỏng Sandbox đang tắt ở môi trường này.",
        )
    order, is_admin, _ = _get_order_for(db, order_id, current_user)
    if not (is_admin or order.buyer_id == current_user.user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    group_orders = crud_order.get_group_orders_for_payment(db, order)
    primary_id = group_orders[0].order_id
    total_amount = sum((Decimal(str(o.final_amount)) for o in group_orders), Decimal("0"))
    memo = build_transfer_memo(primary_id)

    payload_dict = {
        "idempotency_key": f"vietqr-sandbox-ord-{primary_id}",
        "order_id": primary_id,
        "amount": float(total_amount),
        "provider_transaction_id": f"FT-SANDBOX-{primary_id}",
        "transfer_memo": memo,
        "paid_at": datetime.utcnow().isoformat() + "Z",
        "sandbox_simulated": True,
    }
    raw_bytes = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
    sig = sign_webhook_payload(raw_bytes)
    if not verify_webhook_signature(raw_bytes, sig):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Sandbox HMAC verification failed")

    orders, idempotent = crud_order.confirm_online_payment(
        db=db,
        order_id=primary_id,
        amount=total_amount,
        idempotency_key=payload_dict["idempotency_key"],
        provider_transaction_id=payload_dict["provider_transaction_id"],
        webhook_payload={**payload_dict, "hmac_signature": sig},
    )
    return VietQRWebhookResponse(
        status="already_processed" if idempotent else "ok",
        idempotent=idempotent,
        order_ids=[o.order_id for o in orders],
        payment_status=orders[0].payment_status if orders else PaymentStatus.PAID_ESCROW_HELD,
        message=(
            "Giao dịch Sandbox này đã được xác nhận trước đó (idempotent)."
            if idempotent
            else "Mô phỏng ngân hàng báo có thành công! Tiền đã vào ví Escrow và đơn hàng đã được xác nhận."
        ),
    )


@router.get("/{order_id}", response_model=OrderWithDetailsResponse)
def get_order(order_id: int, current_user: User = Depends(any_user), db: Session = Depends(get_db)):
    order, _, _ = _get_order_for(db, order_id, current_user)
    return order


# ---------- COD checkout & lifecycle ----------


@router.post("", response_model=OrderWithDetailsResponse, status_code=status.HTTP_201_CREATED)
def create_order(order_in: OrderCreate, current_user: User = Depends(customer), db: Session = Depends(get_db)):
    contact = _get_own_contact(db, order_in.contact_id, current_user)
    if not db.query(PaymentMethod).filter_by(payment_method_id=order_in.payment_method_id, is_deleted=False).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid payment method")
    _validate_items(db, order_in, current_user)

    orders = _place_orders(db, order_in, current_user, contact)
    crud_cart.remove_ordered_products(db, current_user.user_id, [i.product_id for i in order_in.order_items])
    primary = orders[0]
    primary.related_order_ids = [o.order_id for o in orders]
    logger.info(
        "Order placed",
        extra={"order_id": primary.order_id, "split_count": len(orders), "amount": str(primary.final_amount)},
    )
    return primary


@router.put("/{order_id}", response_model=OrderResponse)
def update_order(
    order_id: int,
    order_update: OrderUpdate,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    order, is_admin, is_seller = _get_order_for(db, order_id, current_user)
    new_status = order_update.order_status if order_update.order_status is not None else order.order_status

    if new_status in (OrderStatus.CONFIRMED, OrderStatus.SHIPPING, OrderStatus.DELIVERED) and not (
        is_admin or is_seller
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only seller/admin can confirm/ship orders")
    if new_status == OrderStatus.COMPLETED:
        if not (is_admin or order.buyer_id == current_user.user_id):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only buyer or admin can complete order")
        if order.order_status != OrderStatus.DELIVERED:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order must be delivered first")
    if new_status == OrderStatus.CANCELLED and order.order_status == OrderStatus.CANCELLED:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Order is already cancelled")

    return crud_order.update_status(db, order, new_status, tracking_number=order_update.tracking_number)


@router.post("/{order_id}/disputes", response_model=DisputeResponse, status_code=status.HTTP_201_CREATED)
def open_dispute(
    order_id: int,
    dispute_in: DisputeCreate,
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    order = crud_order.get_by_id(db, order_id)
    if not order or order.buyer_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return crud_order.create_dispute(
        db=db,
        order=order,
        buyer_id=current_user.user_id,
        reason=dispute_in.reason,
        description=dispute_in.description,
        evidence_urls=dispute_in.evidence_urls,
    )


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(order_id: int, admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    order = crud_order.get_by_id(db, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    crud_order.soft_delete(db, order)


# ---------- PayPal checkout ----------


@router.post("/create-paypal-order")
async def create_paypal_order(
    order_in: OrderCreate,
    fraud_token: str | None = Query(
        None, description="Server-signed challenge token returned by a previous 429 response after cooldown"
    ),
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    _validate_items(db, order_in, current_user)

    contact = _get_own_contact(db, order_in.contact_id, current_user)
    shipping_province = order_in.shipping_province or contact.province

    # Risk is assessed before anything else so a blocked buyer learns nothing about the rest of the payload.
    estimate = crud_order.estimate_total(
        db, [i.model_dump() for i in order_in.order_items], shipping_province=shipping_province
    )
    risk = score_transaction(estimate, current_user.balance)
    if risk.is_fraud:
        logger.warning("Checkout blocked by fraud check", extra={"user_id": current_user.user_id, "score": risk.score})
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Giao dịch bị từ chối do rủi ro quá cao.")
    if risk.is_suspicious:
        valid, retry_after, reason = verify_fraud_challenge(fraud_token, current_user.user_id, estimate)
        if not valid:
            token_to_return = fraud_token if reason == "cooldown_active" else None
            if token_to_return is None:
                token_to_return, retry_after = issue_fraud_challenge(current_user.user_id, estimate)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "message": f"Phát hiện hành vi bất thường. Vui lòng xác thực lại sau {retry_after} giây.",
                    "retry_after": retry_after,
                    "fraud_token": token_to_return,
                },
            )

    # A voucher changes the amount, so only voucher-less retries may reuse a recent pending order.
    order = None
    if not order_in.voucher_code:
        order = crud_order.find_reusable_paypal_order(db, current_user.user_id, order_in.payment_method_id)
    order = order or _place_orders(db, order_in, current_user, contact)[0]

    paypal_order = await paypal.create_order(order.order_id, order.final_amount)
    return {"paypal": paypal_order, "internal_order_id": order.order_id}


@router.post("/{order_id}/capture-paypal")
async def capture_paypal_payment(
    order_id: int,
    paypal_order_id: str = Query(...),
    current_user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    order = crud_order.get_by_id(db, order_id)
    if not order or order.buyer_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    result = await paypal.capture_order(paypal_order_id)
    if result.get("status") != "COMPLETED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PayPal Capture failed")

    db.refresh(current_user)
    risk = score_transaction(order.final_amount, current_user.balance)
    crud_cart.remove_ordered_products(db, current_user.user_id, [d.product_id for d in order.order_details])

    transaction = db.query(Transaction).filter(Transaction.order_id == order_id).first()
    if risk.is_fraud:
        order.order_status = OrderStatus.PENDING
        message = "Giao dịch bị tạm giữ do rủi ro cao."
    else:
        order.order_status = OrderStatus.CONFIRMED
        order.payment_status = PaymentStatus.PAID_ESCROW_HELD
        message = "Thanh toán thành công."
    if transaction:
        transaction.fraud_score = risk.score
        transaction.provider_transaction_id = paypal_order_id
        transaction.paid_at = datetime.utcnow()
        transaction.transaction_status = TransactionStatus.FLAGGED if risk.is_fraud else TransactionStatus.SUCCESS
    db.commit()

    logger.info("PayPal payment captured", extra={"order_id": order_id, "fraud": risk.is_fraud})
    return {"status": "success", "fraud_detected": risk.is_fraud, "detail": message}
