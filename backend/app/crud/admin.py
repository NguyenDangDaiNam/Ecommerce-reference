import logging

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.constants import DisputeStatus, OrderStatus, PaymentStatus, ProductStatus, ReportStatus, RoleId
from app.core.exceptions import BadRequestError
from app.core.security import hash_password
from app.crud.stats import revenue_series
from app.crud.user import new_random_key
from app.models import Dispute, Order, Product, ProductReport, Role, SearchLog, ShoppingCartItem, SystemFeedback, User, Wishlist
from app.schemas import AdminDashboardStats, SystemFeedbackCreate, UserCreate

logger = logging.getLogger(__name__)


class CRUDAdmin:
    def get_stats(self, db: Session) -> AdminDashboardStats:
        recognised = (Order.order_status.in_((OrderStatus.DELIVERED, OrderStatus.COMPLETED)), Order.is_deleted == False)
        gmv = db.query(func.sum(Order.final_amount)).filter(*recognised).scalar() or 0
        return AdminDashboardStats(
            total_users=db.query(func.count(User.user_id))
            .filter(User.is_active == True, User.is_deleted == False)
            .scalar(),
            locked_users=db.query(func.count(User.user_id))
            .filter(User.is_active == False, User.is_deleted == False)
            .scalar(),
            total_orders=db.query(func.count(Order.order_id))
            .filter(Order.order_status != OrderStatus.CANCELLED, Order.is_deleted == False)
            .scalar(),
            pending_products=db.query(func.count(Product.product_id))
            .filter(Product.status == ProductStatus.PENDING, Product.is_deleted == False)
            .scalar(),
            pending_reports=db.query(func.count(ProductReport.report_id))
            .filter(ProductReport.status == ReportStatus.PENDING)
            .scalar(),
            pending_disputes=db.query(func.count(Dispute.dispute_id))
            .filter(Dispute.status == DisputeStatus.PENDING)
            .scalar(),
            total_revenue=gmv,
            gmv=gmv,
            platform_revenue=db.query(func.sum(Order.platform_fee)).filter(*recognised).scalar() or 0,
        )

    def get_revenue_series(self, db: Session, view: str):
        return revenue_series(db, view)

    def get_funnel_kpi(self, db: Session) -> dict:
        total_product_views = int(
            db.query(func.coalesce(func.sum(Product.view_count), 0)).filter(Product.is_deleted == False).scalar() or 0
        )
        total_searches = int(db.query(func.count(SearchLog.search_log_id)).scalar() or 0)
        total_wishlists = int(db.query(func.count(Wishlist.wishlist_id)).scalar() or 0)
        active_cart_items = int(db.query(func.count(ShoppingCartItem.cart_item_id)).scalar() or 0)
        total_orders = int(
            db.query(func.count(Order.order_id))
            .filter(Order.is_deleted == False)
            .scalar()
            or 0
        )
        paid_escrow_orders = int(
            db.query(func.count(Order.order_id))
            .filter(Order.payment_status >= PaymentStatus.PAID_ESCROW_HELD, Order.is_deleted == False)
            .scalar()
            or 0
        )
        completed_orders = int(
            db.query(func.count(Order.order_id))
            .filter(
                Order.order_status.in_((OrderStatus.DELIVERED, OrderStatus.COMPLETED)),
                Order.is_deleted == False,
            )
            .scalar()
            or 0
        )
        disputed_orders = int(db.query(func.count(Dispute.dispute_id)).scalar() or 0)
        denom_views = max(total_product_views, total_orders, 1)
        conversion_rate = round((total_orders / denom_views) * 100, 1)
        completion_rate = round((completed_orders / total_orders) * 100, 1) if total_orders > 0 else 0.0
        dispute_rate = round((disputed_orders / total_orders) * 100, 1) if total_orders > 0 else 0.0

        return {
            "total_product_views": total_product_views,
            "total_searches": total_searches,
            "total_wishlists": total_wishlists,
            "active_cart_items": active_cart_items,
            "total_orders": total_orders,
            "paid_escrow_orders": paid_escrow_orders,
            "completed_orders": completed_orders,
            "disputed_orders": disputed_orders,
            "conversion_rate": conversion_rate,
            "completion_rate": completion_rate,
            "dispute_rate": dispute_rate,
        }

    def list_users(self, db: Session, skip: int = 0, limit: int = 20) -> list[User]:
        return (
            db.query(User)
            .filter(User.is_deleted == False)
            .order_by(User.created_at.desc(), User.user_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def create_moderator(self, db: Session, data: UserCreate) -> User:
        role = db.get(Role, RoleId.MODERATOR)
        user = User(
            username=data.username,
            email=data.email,
            password_hash=hash_password(data.password),
            random_key=new_random_key(),
            full_name=data.full_name,
            phone_number=data.phone_number,
            address=data.address,
            is_active=True,
            is_deleted=False,
        )
        user.roles.append(role)
        db.add(user)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            # Map constraint errors to friendly messages without leaking the schema.
            error = str(exc.orig).lower()
            if "username" in error:
                raise BadRequestError("Tên đăng nhập đã tồn tại trong hệ thống.") from exc
            if "email" in error:
                raise BadRequestError("Email này đã được sử dụng.") from exc
            raise BadRequestError("Thông tin đăng ký không hợp lệ.") from exc
        db.refresh(user)
        logger.info("Moderator created", extra={"moderator_id": user.user_id})
        return user

    # ---------- feedback ----------

    def create_feedback(self, db: Session, feedback_in: SystemFeedbackCreate, user_id: int | None) -> SystemFeedback:
        feedback = SystemFeedback(**feedback_in.model_dump(), user_id=user_id)
        db.add(feedback)
        db.commit()
        db.refresh(feedback)
        return feedback

    def list_feedbacks(self, db: Session, skip: int = 0, limit: int = 100) -> list[SystemFeedback]:
        return db.query(SystemFeedback).order_by(SystemFeedback.created_at.desc()).offset(skip).limit(limit).all()

    def update_feedback_status(self, db: Session, feedback_id: int, status: int) -> SystemFeedback | None:
        feedback = db.get(SystemFeedback, feedback_id)
        if feedback:
            feedback.status = status
            db.commit()
            db.refresh(feedback)
        return feedback


crud_admin = CRUDAdmin()
