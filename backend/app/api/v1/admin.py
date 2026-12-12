from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_db
from app.core.constants import PaymentStatus, RoleId
from app.crud.admin import crud_admin
from app.crud.moderator import crud_moderator
from app.crud.order import crud_order
from app.crud.product import crud_product
from app.models import User, Voucher
from app.schemas import (
    AdminDashboardStats,
    ManualReconcileRequest,
    ReconciliationDashboardResponse,
    RevenuePoint,
    SearchAnalyticsResponse,
    SystemFeedbackResponse,
    UserCreate,
    UserLockRequest,
    UserResponse,
    VietQRWebhookResponse,
    ViolationLogResponse,
    VoucherCreate,
    VoucherResponse,
    VoucherUpdate,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats", response_model=AdminDashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    return crud_admin.get_stats(db)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return crud_admin.list_users(db, skip=skip, limit=limit)


@router.get("/revenue-chart", response_model=list[RevenuePoint])
def get_revenue_chart(
    view: str = Query("year", pattern="^(year|month)$"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """GMV and platform fees per month (current year) or per day (current month)."""
    return crud_admin.get_revenue_series(db, view)


@router.get("/search-analytics", response_model=SearchAnalyticsResponse)
def get_search_analytics(
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Top search keywords and zero-result queries from search_log."""
    return crud_product.get_search_analytics(db, limit=limit)


@router.get("/funnel-kpi")
def get_funnel_kpi(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """E-commerce conversion funnel KPIs from views/searches to completed orders and disputes."""
    return crud_admin.get_funnel_kpi(db)


# ---------- feedback ----------


@router.get("/feedbacks", response_model=list[SystemFeedbackResponse])
def list_feedbacks(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return crud_admin.list_feedbacks(db, skip=skip, limit=limit)


@router.patch("/feedbacks/{feedback_id}", response_model=SystemFeedbackResponse)
def update_feedback(
    feedback_id: int,
    status_update: int = Query(..., ge=0, le=2),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    feedback = crud_admin.update_feedback_status(db, feedback_id, status_update)
    if not feedback:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback not found")
    return feedback


# ---------- moderators ----------


@router.get("/moderators", response_model=list[UserResponse])
def list_moderators(
    include_deleted: bool = Query(False), db: Session = Depends(get_db), admin: User = Depends(get_current_admin)
):
    return crud_moderator.get_users_by_role(db, RoleId.MODERATOR, include_deleted=include_deleted)


@router.post("/moderators", response_model=UserResponse)
def create_moderator(moderator_in: UserCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    return crud_admin.create_moderator(db, moderator_in)


@router.patch("/moderators/{user_id}/status", response_model=UserResponse)
def toggle_moderator_status(
    user_id: int,
    status_update: UserLockRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return crud_moderator.toggle_moderator_status(
        db, user_id, is_active=status_update.action == "unlock", reason=status_update.reason, actor_id=admin.user_id
    )


@router.get("/violation-logs", response_model=list[ViolationLogResponse])
def get_violation_logs(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    return crud_moderator.get_violation_logs(db, skip=skip, limit=limit)


# ---------- vouchers ----------


def _get_voucher(db: Session, voucher_id: int) -> Voucher:
    voucher = db.get(Voucher, voucher_id)
    if not voucher:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voucher không tồn tại.")
    return voucher


@router.get("/vouchers", response_model=list[VoucherResponse])
def list_all_vouchers(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """All vouchers, including expired and soft-deleted ones."""
    return db.query(Voucher).order_by(Voucher.created_at.desc(), Voucher.voucher_id.desc()).offset(skip).limit(limit).all()


@router.post("/vouchers", response_model=VoucherResponse)
def create_voucher(voucher_in: VoucherCreate, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    code = voucher_in.code.strip().upper()
    if db.query(Voucher).filter(Voucher.code == code).first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mã voucher này đã tồn tại.")
    voucher = Voucher(**voucher_in.model_dump(exclude={"code"}), code=code)
    db.add(voucher)
    db.commit()
    db.refresh(voucher)
    return voucher


@router.patch("/vouchers/{voucher_id}", response_model=VoucherResponse)
def update_voucher(
    voucher_id: int,
    voucher_update: VoucherUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    voucher = _get_voucher(db, voucher_id)
    for key, value in voucher_update.model_dump(exclude_unset=True).items():
        setattr(voucher, key, value)
    db.commit()
    db.refresh(voucher)
    return voucher


@router.delete("/vouchers/{voucher_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_voucher(voucher_id: int, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    voucher = _get_voucher(db, voucher_id)
    voucher.is_deleted = True
    voucher.is_active = False
    db.commit()


@router.delete("/vouchers/{voucher_id}/hard-delete", status_code=status.HTTP_204_NO_CONTENT)
def hard_delete_voucher(voucher_id: int, db: Session = Depends(get_db), admin: User = Depends(get_current_admin)):
    db.delete(_get_voucher(db, voucher_id))
    db.commit()


# ---------- payment reconciliation ----------


@router.get("/reconciliation", response_model=ReconciliationDashboardResponse)
def get_reconciliation_dashboard(
    filter_mode: str = Query("all", pattern="^(all|pending|overdue|escrow)$"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Overview of online/VietQR orders for payment reconciliation and timeout cleanup."""
    return crud_order.get_reconciliation_dashboard(db, filter_mode=filter_mode)


@router.post("/reconciliation/{order_id}/confirm-payment", response_model=VietQRWebhookResponse)
def manual_reconcile_payment(
    order_id: int,
    payload: ManualReconcileRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Manually confirm a pending/overdue online order when bank transfer succeeded but webhook missed."""
    order = crud_order.get_by_id(db, order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy đơn hàng.")

    idem_key = f"manual-reconcile-ord-{order.order_id}"
    orders, idempotent = crud_order.confirm_online_payment(
        db=db,
        order_id=order.order_id,
        amount=order.final_amount,
        idempotency_key=idem_key,
        provider_transaction_id=payload.provider_transaction_id or f"MANUAL-ADM-{order.order_id}",
        webhook_payload={
            "manual_reconcile": True,
            "admin_id": admin.user_id,
            "admin_username": admin.username,
            "note": payload.note,
            "provider_transaction_id": payload.provider_transaction_id,
        },
        allow_overdue=True,
        single_order_only=True,
    )
    return VietQRWebhookResponse(
        status="already_processed" if idempotent else "ok",
        idempotent=idempotent,
        order_ids=[o.order_id for o in orders],
        payment_status=orders[0].payment_status if orders else PaymentStatus.PAID_ESCROW_HELD,
        message=(
            "Đơn hàng đã được đối soát trước đó."
            if idempotent
            else f"Admin đã đối soát thủ công đơn #{order.order_id} và đưa tiền vào Escrow."
        ),
    )


@router.post("/reconciliation/expire-overdue")
def expire_overdue_orders(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Cancel all unpaid online orders past payment_expires_at (15m) and restore stock."""
    count = crud_order.expire_unpaid_orders(db)
    return {
        "expired_count": count,
        "message": (
            f"Đã tự động hủy {count} đơn hàng quá hạn thanh toán và hoàn lại tồn kho."
            if count > 0
            else "Không có đơn hàng quá hạn thanh toán nào cần xử lý."
        ),
    }
