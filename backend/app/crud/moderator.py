from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased, joinedload

from app.core.constants import (
    DisputeStatus,
    ProductStatus,
    ReportStatus,
    RoleId,
    TRUST_PENALTY_PRODUCT_REMOVAL,
    TRUST_PENALTY_REVIEW_REMOVAL,
)
from app.core.exceptions import BadRequestError, NotFoundError
from app.models import Dispute, Product, ProductReport, Review, User, UserRole, ViolationLog
from app.schemas.moderation import ModeratorStats

TRUST_PENALTY = float(TRUST_PENALTY_PRODUCT_REMOVAL)


class CRUDModerator:
    def get_users_by_role(self, db: Session, role_id: int, include_deleted: bool = False) -> list[User]:
        query = db.query(User).join(UserRole).filter(UserRole.role_id == role_id)
        if not include_deleted:
            query = query.filter(User.is_deleted == False)
        return query.distinct().order_by(User.user_id.desc()).all()

    def get_stats(self, db: Session) -> ModeratorStats:
        users = db.query(User).join(UserRole).filter(UserRole.role_id == RoleId.USER, User.is_deleted == False)
        return ModeratorStats(
            pending_products=db.query(func.count(Product.product_id))
            .filter(Product.status == ProductStatus.PENDING, Product.is_deleted == False)
            .scalar(),
            pending_reports=db.query(func.count(ProductReport.report_id))
            .filter(ProductReport.status == ReportStatus.PENDING)
            .scalar(),
            pending_disputes=db.query(func.count(Dispute.dispute_id))
            .filter(Dispute.status == DisputeStatus.PENDING)
            .scalar(),
            manageable_users=users.count(),
            locked_users=users.filter(User.is_active == False).count(),
        )

    # ---------- reports (listing or review) ----------

    def get_product_reports(self, db: Session, status: int | None = None) -> list[ProductReport]:
        query = db.query(ProductReport).options(
            joinedload(ProductReport.product),
            joinedload(ProductReport.reporter),
            joinedload(ProductReport.review).joinedload(Review.reviewer),
        )
        if status is not None:
            query = query.filter(ProductReport.status == status)
        return query.order_by(ProductReport.created_at.desc(), ProductReport.report_id.desc()).all()

    def handle_product_report(
        self, db: Session, report_id: int, moderator_id: int, dismiss: bool = False
    ) -> ProductReport:
        """Dismiss a report, or act on it: take the listing down / hide the reported review."""
        report = db.query(ProductReport).filter(ProductReport.report_id == report_id).first()
        if not report:
            raise NotFoundError("Report not found")
        if report.status != ReportStatus.PENDING:
            raise BadRequestError("Report has already been handled")

        report.handled_by = moderator_id
        report.resolved_at = datetime.utcnow()
        if dismiss:
            report.status = ReportStatus.DISMISSED
        else:
            report.status = ReportStatus.RESOLVED
            if report.review_id is not None:
                self._remove_review(db, report, moderator_id)
            else:
                self._remove_product(db, report, moderator_id)

        db.commit()
        db.refresh(report)
        return report

    def _remove_product(self, db: Session, report: ProductReport, moderator_id: int) -> None:
        product = report.product
        product.status = ProductStatus.REJECTED
        product.reject_reason = f"Violation reported (#{report.report_id}): {report.reason}"
        self._penalize_seller(
            db,
            product.seller,
            f"Violation on product report {report.report_id} for product {product.product_id}",
            moderator_id,
        )

    @staticmethod
    def _remove_review(db: Session, report: ProductReport, moderator_id: int) -> None:
        review = report.review
        review.is_deleted = True  # the DB trigger recomputes product.avg_rating / review_count
        author = review.reviewer
        if author and author.has_role(RoleId.USER):
            author.trust_score = max(0.0, float(author.trust_score or 0) - float(TRUST_PENALTY_REVIEW_REMOVAL))
            if author.trust_score <= 0:
                author.is_active = False
                db.add(ViolationLog(user_id=author.user_id, reason="Trust score dropped to 0", action_taken="BAN"))
        db.add(
            ViolationLog(
                user_id=review.buyer_id,
                actor_id=moderator_id,
                reason=f"Review {review.review_id} hidden after report {report.report_id}: {report.reason}",
                action_taken="REVIEW_REMOVAL",
            )
        )

    @staticmethod
    def _penalize_seller(db: Session, seller: User, reason: str, moderator_id: int | None) -> None:
        if seller.has_role(RoleId.USER):
            seller.trust_score = max(0.0, float(seller.trust_score or 0) - TRUST_PENALTY)
            db.add(
                ViolationLog(
                    user_id=seller.user_id, actor_id=moderator_id, reason=reason, action_taken="PRODUCT_REMOVAL"
                )
            )
            if seller.trust_score <= 0:
                seller.is_active = False
                db.add(ViolationLog(user_id=seller.user_id, reason="Trust score dropped to 0", action_taken="BAN"))
        else:
            db.add(
                ViolationLog(
                    user_id=seller.user_id,
                    actor_id=moderator_id,
                    reason=f"{reason} (no trust score penalty - not a seller)",
                    action_taken="PRODUCT_REMOVAL",
                )
            )

    # ---------- logs ----------

    def get_violation_logs(self, db: Session, user_id: int | None = None, skip: int = 0, limit: int = 100):
        """Logs joined with the username of the sanctioned account and of the staff member who acted."""
        actor = aliased(User)
        query = (
            db.query(
                ViolationLog.log_id,
                ViolationLog.user_id,
                ViolationLog.actor_id,
                ViolationLog.reason,
                ViolationLog.action_taken,
                ViolationLog.created_at,
                User.username.label("username"),
                actor.username.label("actor_username"),
            )
            .join(User, ViolationLog.user_id == User.user_id)
            .outerjoin(actor, ViolationLog.actor_id == actor.user_id)
            .order_by(ViolationLog.created_at.desc(), ViolationLog.log_id.desc())
        )
        if user_id is not None:
            query = query.filter(ViolationLog.user_id == user_id)
        return query.offset(skip).limit(limit).all()

    def handle_violation_report(self, db: Session, review_id: int) -> Review:
        """Legacy: take the product behind a review down and penalise the seller (ban at 0)."""
        review = db.query(Review).filter(Review.review_id == review_id, Review.is_deleted == False).first()
        if not review:
            raise NotFoundError("Review not found")

        product, seller = review.product, review.product.seller
        product.status = ProductStatus.REJECTED
        product.reject_reason = f"Violation reported on review {review_id}"
        self._penalize_seller(db, seller, f"Violation on review {review_id} for product {product.product_id}", None)

        db.commit()
        db.refresh(review)
        return review

    def get_reported_reviews(self, db: Session) -> list[Review]:
        """Legacy endpoint kept empty after splitting reports into `product_report`."""
        return []

    # ---------- account status ----------

    def _set_active(
        self,
        db: Session,
        user_id: int,
        is_active: bool,
        reason: str,
        required_role: RoleId,
        actor_id: int | None,
        log_suffix: str = "",
    ) -> User:
        user = db.query(User).options(joinedload(User.roles)).filter(User.user_id == user_id).first()
        if not user:
            raise NotFoundError("User not found")
        if not user.has_role(required_role):
            raise BadRequestError(f"Can only change status for users with role_id={int(required_role)}")
        if user.is_active == is_active:
            raise BadRequestError(f"Account is already {'active' if is_active else 'inactive'}")

        user.is_active = is_active
        action = ("ACTIVATE" if is_active else "DEACTIVATE") + log_suffix
        db.add(ViolationLog(user_id=user_id, actor_id=actor_id, reason=reason, action_taken=action))
        return user

    def toggle_user_status(
        self, db: Session, user_id: int, is_active: bool, reason: str, actor_id: int | None = None
    ) -> User:
        user = self._set_active(db, user_id, is_active, reason, RoleId.USER, actor_id)
        db.commit()
        db.refresh(user)
        return user

    def toggle_moderator_status(
        self, db: Session, user_id: int, is_active: bool, reason: str, actor_id: int | None = None
    ) -> User:
        user = self._set_active(db, user_id, is_active, reason, RoleId.MODERATOR, actor_id, log_suffix="_MODERATOR")
        # A locked moderator is also hidden from the moderator list.
        user.is_deleted = not is_active
        db.commit()
        db.refresh(user)
        return user


crud_moderator = CRUDModerator()
