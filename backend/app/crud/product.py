from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Query, Session, joinedload

from app.core.constants import OrderStatus, ProductStatus, ReportStatus
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.slug import generate_unique_slug, slugify
from app.crud.base import CRUDBase
from app.models import Category, Order, OrderDetail, Product, ProductImage, ProductReport, Review, SearchLog
from app.schemas import ProductReportCreate, ReviewCreate

NEWEST_FIRST = (Product.created_at.desc(), Product.product_id.desc())

SORT_COLUMNS = {
    "created_at": NEWEST_FIRST,
    "price": (Product.price.asc(), Product.product_id.desc()),
    "price_asc": (Product.price.asc(), Product.product_id.desc()),
    "price_desc": (Product.price.desc(), Product.product_id.desc()),
    "condition_desc": (Product.condition_rating.desc().nullslast(), *NEWEST_FIRST),
    "rating": (Product.avg_rating.desc(), *NEWEST_FIRST),
}


class CRUDProduct(CRUDBase[Product]):
    def _visible(self, db: Session) -> Query:
        """Approved, not deleted, and in a live category."""
        return (
            db.query(Product)
            .join(Category, Product.category_id == Category.category_id)
            .options(joinedload(Product.product_images))
            .filter(
                Product.status == ProductStatus.APPROVED,
                Product.is_deleted == False,
                Category.is_deleted == False,
            )
        )

    def get_by_id(self, db: Session, product_id: int) -> Product | None:
        return (
            db.query(Product)
            .options(
                joinedload(Product.product_images),
                joinedload(Product.reviews).joinedload(Review.reviewer),
                joinedload(Product.seller),
            )
            .filter(Product.product_id == product_id, Product.is_deleted == False)
            .first()
        )

    @staticmethod
    def _expand_category_ids(db: Session, category_id: int) -> list[int]:
        """Return `category_id` together with all non-deleted descendant category IDs."""
        collected = [category_id]
        frontier = [category_id]
        while frontier:
            children = (
                db.query(Category.category_id)
                .filter(Category.parent_id.in_(frontier), Category.is_deleted == False)
                .all()
            )
            next_level = [cid for (cid,) in children if cid not in collected]
            collected.extend(next_level)
            frontier = next_level
        return collected

    def _build_filtered_query(
        self,
        db: Session,
        *,
        category_id: int | None = None,
        search: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_condition: int | None = None,
        min_rating: Decimal | None = None,
        pickup_province: str | None = None,
        transfer_method: int | None = None,
        has_warranty: bool = False,
        sort_by: str = "created_at",
    ) -> tuple[Query, tuple]:
        query = self._visible(db).filter(Category.is_active == True)

        if category_id is not None:
            cat_ids = self._expand_category_ids(db, category_id)
            query = query.filter(Product.category_id.in_(cat_ids))
        if min_price is not None:
            query = query.filter(Product.price >= min_price)
        if max_price is not None:
            query = query.filter(Product.price <= max_price)
        if min_condition is not None:
            query = query.filter(Product.condition_rating >= min_condition)
        if min_rating is not None:
            query = query.filter(Product.avg_rating >= min_rating)
        if pickup_province and pickup_province.strip():
            norm_prov = slugify(pickup_province).replace("-", " ").strip()
            query = query.filter(
                func.immutable_unaccent(func.lower(func.coalesce(Product.pickup_province, ""))).ilike(f"%{norm_prov}%")
            )
        if transfer_method is not None:
            query = query.filter(Product.transfer_method == transfer_method)
        if has_warranty:
            query = query.filter(Product.warranty_months > 0)

        if search and search.strip():
            normalized_query = slugify(search).replace("-", " ").strip() or search.strip()
            pattern = f"%{normalized_query}%"
            norm_title = func.immutable_unaccent(func.lower(Product.title))
            norm_desc = func.immutable_unaccent(func.lower(func.coalesce(Product.description, "")))
            query = query.filter(
                norm_title.ilike(pattern)
                | norm_desc.ilike(pattern)
                | (func.similarity(norm_title, normalized_query) > 0.2)
            )
            order_clause = (
                (func.similarity(norm_title, normalized_query).desc(), *NEWEST_FIRST)
                if sort_by == "created_at"
                else SORT_COLUMNS.get(sort_by, NEWEST_FIRST)
            )
            return query, order_clause

        return query, SORT_COLUMNS.get(sort_by, NEWEST_FIRST)

    def get_category_counts(self, db: Session) -> dict[int, int]:
        rows = (
            db.query(Product.category_id, func.count(Product.product_id))
            .join(Category, Product.category_id == Category.category_id)
            .filter(
                Product.status == ProductStatus.APPROVED,
                Product.is_deleted == False,
                Category.is_deleted == False,
                Category.is_active == True,
            )
            .group_by(Product.category_id)
            .all()
        )
        return {int(cid): int(cnt) for cid, cnt in rows}

    def list_filtered(
        self,
        db: Session,
        *,
        skip: int = 0,
        limit: int = 100,
        category_id: int | None = None,
        search: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_condition: int | None = None,
        min_rating: Decimal | None = None,
        pickup_province: str | None = None,
        transfer_method: int | None = None,
        has_warranty: bool = False,
        sort_by: str = "created_at",
        user_id: int | None = None,
    ) -> list[Product]:
        """Unified server-side catalogue filter & sort for second-hand goods."""
        query, order_clause = self._build_filtered_query(
            db,
            category_id=category_id,
            search=search,
            min_price=min_price,
            max_price=max_price,
            min_condition=min_condition,
            min_rating=min_rating,
            pickup_province=pickup_province,
            transfer_method=transfer_method,
            has_warranty=has_warranty,
            sort_by=sort_by,
        )
        results = query.order_by(*order_clause).offset(skip).limit(limit).all()
        if search and search.strip():
            db.add(SearchLog(user_id=user_id, query_text=search.strip()[:255], result_count=len(results)))
            db.commit()
        return results

    def list_filtered_paginated(
        self,
        db: Session,
        *,
        page: int = 1,
        page_size: int = 9,
        category_id: int | None = None,
        search: str | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        min_condition: int | None = None,
        min_rating: Decimal | None = None,
        pickup_province: str | None = None,
        transfer_method: int | None = None,
        has_warranty: bool = False,
        sort_by: str = "created_at",
        user_id: int | None = None,
    ) -> dict:
        query, order_clause = self._build_filtered_query(
            db,
            category_id=category_id,
            search=search,
            min_price=min_price,
            max_price=max_price,
            min_condition=min_condition,
            min_rating=min_rating,
            pickup_province=pickup_province,
            transfer_method=transfer_method,
            has_warranty=has_warranty,
            sort_by=sort_by,
        )
        total = query.order_by(None).count()
        total_pages = max(1, (total + page_size - 1) // page_size)
        safe_page = min(page, total_pages)
        items = query.order_by(*order_clause).offset((safe_page - 1) * page_size).limit(page_size).all()
        if search and search.strip():
            db.add(SearchLog(user_id=user_id, query_text=search.strip()[:255], result_count=total))
            db.commit()
        return {
            "items": items,
            "total": total,
            "page": safe_page,
            "page_size": page_size,
            "total_pages": total_pages,
            "category_counts": self.get_category_counts(db),
        }

    def get_approved(self, db: Session, skip: int = 0, limit: int = 100, order_by: str = "created_at") -> list[Product]:
        return (
            self._visible(db)
            .filter(Category.is_active == True)
            .order_by(*SORT_COLUMNS.get(order_by, SORT_COLUMNS["created_at"]))
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_by_category(self, db: Session, category_id: int, skip: int = 0, limit: int = 100) -> list[Product]:
        return (
            self._visible(db)
            .filter(Product.category_id == category_id)
            .order_by(*NEWEST_FIRST)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def search(
        self, db: Session, query_str: str, skip: int = 0, limit: int = 100, user_id: int | None = None
    ) -> list[Product]:
        """Accent-insensitive Vietnamese search using PostgreSQL unaccent + pg_trgm, with search logging."""
        normalized_query = slugify(query_str).replace("-", " ").strip() or query_str.strip()
        pattern = f"%{normalized_query}%"
        norm_title = func.immutable_unaccent(func.lower(Product.title))
        norm_desc = func.immutable_unaccent(func.lower(func.coalesce(Product.description, "")))

        results = (
            self._visible(db)
            .options(joinedload(Product.seller))
            .filter(
                norm_title.ilike(pattern)
                | norm_desc.ilike(pattern)
                | (func.similarity(norm_title, normalized_query) > 0.2)
            )
            .order_by(func.similarity(norm_title, normalized_query).desc(), *NEWEST_FIRST)
            .offset(skip)
            .limit(limit)
            .all()
        )

        db.add(SearchLog(user_id=user_id, query_text=query_str.strip()[:255], result_count=len(results)))
        db.commit()
        return results

    def get_by_seller(self, db: Session, seller_id: int, skip: int = 0, limit: int = 100) -> list[Product]:
        return (
            db.query(Product)
            .options(joinedload(Product.product_images))
            .filter(Product.seller_id == seller_id, Product.is_deleted == False)
            .order_by(*NEWEST_FIRST)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_by_status(self, db: Session, status: int, skip: int = 0, limit: int = 100) -> list[Product]:
        return (
            db.query(Product)
            .options(joinedload(Product.product_images))
            .filter(Product.status == status, Product.is_deleted == False)
            .order_by(*NEWEST_FIRST)
            .offset(skip)
            .limit(limit)
            .all()
        )

    def add_pending(self, db: Session, data: dict) -> Product:
        """Insert a product awaiting moderation with an auto-generated unique slug. Flushes only."""
        payload = {**data}
        if not payload.get("slug"):
            payload["slug"] = generate_unique_slug(db, Product, payload["title"], max_len=260)
        product = Product(**payload, status=ProductStatus.PENDING)
        db.add(product)
        db.flush()
        return product

    def add_images(self, db: Session, product: Product, image_urls: list[str]) -> None:
        for order, url in enumerate(image_urls, start=1):
            db.add(
                ProductImage(
                    product_id=product.product_id,
                    image_url=url,
                    alt_text=f"{product.title} - Image {order}",
                    is_primary=order == 1,
                    display_order=order,
                )
            )

    def increment_view_count(self, db: Session, product: Product) -> None:
        product.view_count = (product.view_count or 0) + 1
        db.commit()

    def moderate(
        self, db: Session, product: Product, status: int, moderator_id: int, reject_reason: str | None = None
    ) -> Product:
        if status not in (ProductStatus.PENDING, ProductStatus.APPROVED, ProductStatus.REJECTED):
            raise BadRequestError("Invalid status value")
        if status == ProductStatus.REJECTED and not reject_reason:
            raise BadRequestError("Cần lý do khi từ chối sản phẩm")

        product.status = status
        product.reject_reason = reject_reason if status == ProductStatus.REJECTED else None
        if status != ProductStatus.PENDING:
            product.approved_by = moderator_id
        db.commit()
        db.refresh(product)
        return product

    def get_for_moderation(self, db: Session, product_id: int) -> Product:
        product = self.get_by_id(db, product_id)
        if not product:
            raise NotFoundError("Product not found")
        return product

    def create_review(self, db: Session, product_id: int, review_in: ReviewCreate, buyer_id: int) -> Review:
        if not db.query(Product.product_id).filter(Product.product_id == product_id, Product.is_deleted == False).first():
            raise NotFoundError("Product not found")

        eligible_orders = (
            db.query(Order.order_id)
            .join(OrderDetail, OrderDetail.order_id == Order.order_id)
            .filter(
                Order.buyer_id == buyer_id,
                Order.is_deleted == False,
                Order.order_status.in_((OrderStatus.DELIVERED, OrderStatus.COMPLETED)),
                OrderDetail.product_id == product_id,
            )
            .order_by(Order.order_date.desc())
        )
        if review_in.order_id is not None:
            eligible_orders = eligible_orders.filter(Order.order_id == review_in.order_id)

        candidate_ids = [row[0] for row in eligible_orders.all()]
        if not candidate_ids:
            raise BadRequestError("Bạn chỉ có thể đánh giá sản phẩm sau khi đơn hàng đã được giao hoặc hoàn tất.")

        already_reviewed_ids = {
            row[0]
            for row in db.query(Review.order_id)
            .filter(
                Review.order_id.in_(candidate_ids),
                Review.product_id == product_id,
                Review.buyer_id == buyer_id,
                Review.is_deleted == False,
            )
            .all()
        }
        target_order_id = next((oid for oid in candidate_ids if oid not in already_reviewed_ids), None)
        if target_order_id is None:
            raise BadRequestError("Bạn đã đánh giá sản phẩm này cho đơn hàng tương ứng rồi.")

        review = Review(
            order_id=target_order_id,
            product_id=product_id,
            buyer_id=buyer_id,
            rating=review_in.rating,
            title=review_in.title,
            content=review_in.content,
            is_verified_purchase=True,
        )
        db.add(review)
        db.commit()
        db.refresh(review)
        return review

    def create_report(
        self, db: Session, product_id: int, reporter_id: int, report_in: ProductReportCreate
    ) -> ProductReport:
        """Report a listing, or one of its reviews when `review_id` is given."""
        product = db.query(Product).filter(Product.product_id == product_id, Product.is_deleted == False).first()
        if not product:
            raise NotFoundError("Product not found")

        if report_in.review_id is not None:
            review = (
                db.query(Review)
                .filter(
                    Review.review_id == report_in.review_id,
                    Review.product_id == product_id,
                    Review.is_deleted == False,
                )
                .first()
            )
            if not review:
                raise NotFoundError("Review not found")
            if review.buyer_id == reporter_id:
                raise BadRequestError("Bạn không thể báo cáo đánh giá của chính mình.")
        elif product.seller_id == reporter_id:
            raise BadRequestError("Bạn không thể báo cáo sản phẩm của chính mình.")

        already_reported = (
            db.query(ProductReport.report_id)
            .filter(
                ProductReport.product_id == product_id,
                ProductReport.reporter_id == reporter_id,
                ProductReport.status == ReportStatus.PENDING,
                ProductReport.review_id.is_(None)
                if report_in.review_id is None
                else ProductReport.review_id == report_in.review_id,
            )
            .first()
        )
        if already_reported:
            raise BadRequestError("Bạn đã gửi báo cáo cho nội dung này và đang chờ kiểm duyệt viên xử lý.")

        report = ProductReport(
            product_id=product_id,
            review_id=report_in.review_id,
            reporter_id=reporter_id,
            reason=report_in.reason,
            description=report_in.description,
            evidence_url=report_in.evidence_url,
        )
        db.add(report)
        db.commit()
        db.refresh(report)
        return report


crud_product = CRUDProduct(Product)
