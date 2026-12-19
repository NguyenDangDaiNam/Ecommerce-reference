from datetime import datetime, timedelta
from decimal import Decimal
import uuid

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Query, Session, joinedload

from app.core.constants import OrderStatus, ProductStatus, ReportStatus, RoleId
from app.core.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.core.slug import generate_unique_slug, slugify
from app.crud.base import CRUDBase
from app.models import Category, Order, OrderDetail, Product, ProductImage, ProductQuestion, ProductReport, Review, ReviewReply, SearchLog, User, WalletTransaction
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
            .options(joinedload(Product.product_images), joinedload(Product.seller))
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
                joinedload(Product.reviews).joinedload(Review.replies).joinedload(ReviewReply.sender),
                joinedload(Product.seller),
            )
            .filter(Product.product_id == product_id, Product.is_deleted == False)
            .first()
        )

    def get_by_slug(self, db: Session, slug: str) -> Product | None:
        return (
            db.query(Product)
            .options(
                joinedload(Product.product_images),
                joinedload(Product.reviews).joinedload(Review.reviewer),
                joinedload(Product.reviews).joinedload(Review.replies).joinedload(ReviewReply.sender),
                joinedload(Product.seller),
            )
            .filter(Product.slug == slug, Product.is_deleted == False)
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

        now = datetime.utcnow()
        active_boost_expr = case(
            (and_(Product.boost_type == 2, Product.boost_expires_at > now), 2),
            (and_(Product.boost_type == 1, Product.boost_expires_at > now), 1),
            else_=0,
        )
        default_order = (active_boost_expr.desc(), *NEWEST_FIRST)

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
                (active_boost_expr.desc(), func.similarity(norm_title, normalized_query).desc(), *NEWEST_FIRST)
                if sort_by == "created_at"
                else SORT_COLUMNS.get(sort_by, default_order)
            )
            return query, order_clause

        if sort_by == "created_at":
            return query, default_order
        return query, SORT_COLUMNS.get(sort_by, default_order)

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
        now = datetime.utcnow()
        payload = {**data}
        seller_id = payload.get("seller_id")
        is_pro = False
        if seller_id is not None:
            seller = db.query(User).filter(User.user_id == seller_id).first()
            if seller is not None:
                exp = seller.store_expires_at
                if exp is not None and exp.tzinfo is not None:
                    exp = exp.replace(tzinfo=None)
                is_pro = bool(seller.is_pro_store and (exp is None or exp > now))
                if not is_pro:
                    active_count = (
                        db.query(func.count(Product.product_id))
                        .filter(
                            Product.seller_id == seller_id,
                            Product.is_deleted == False,
                            Product.status.in_((ProductStatus.PENDING, ProductStatus.APPROVED)),
                        )
                        .scalar()
                        or 0
                    )
                    if active_count >= 5:
                        raise BadRequestError(
                            "Tài khoản Cá nhân chỉ được đăng tối đa 5 tin đang hoạt động. Nâng cấp lên Cửa hàng để đăng không giới hạn."
                        )
        if not payload.get("slug"):
            payload["slug"] = generate_unique_slug(db, Product, payload["title"], max_len=260)
        if not payload.get("expires_at"):
            payload["expires_at"] = now + timedelta(days=60 if is_pro else 30)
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

        # Refund base boost fee (excl. VAT) to seller's wallet if rejected on first moderation.
        if (
            status == ProductStatus.REJECTED
            and not product.first_moderation_done
            and Decimal(str(product.boost_fee_paid or 0)) > 0
        ):
            refund_amount = Decimal(str(product.boost_fee_paid))
            seller = db.query(User).filter(User.user_id == product.seller_id).with_for_update().first()
            if seller is not None:
                before = Decimal(str(seller.balance or 0))
                after = before + refund_amount
                seller.balance = after
                db.add(
                    WalletTransaction(
                        user_id=seller.user_id,
                        tx_type="REFUND_MOD_REJECT",
                        amount=refund_amount,
                        vat_amount=Decimal("0"),
                        balance_before=before,
                        balance_after=after,
                        status=1,
                        reference_code=f"RFD{product.product_id}_{uuid.uuid4().hex[:8].upper()}",
                        description=f"Hoàn phí dịch vụ do tin #{product.product_id} không đạt kiểm duyệt lần đầu",
                        product_id=product.product_id,
                    )
                )
            product.boost_type = 0
            product.boost_expires_at = None
            product.boost_fee_paid = Decimal("0")

        product.status = status
        product.reject_reason = reject_reason if status == ProductStatus.REJECTED else None
        if status != ProductStatus.PENDING:
            product.approved_by = moderator_id
            product.first_moderation_done = True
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

    # ---------- Search Autocomplete, Zero-Result Recovery & Analytics ----------

    def autocomplete(self, db: Session, q: str, limit: int = 8) -> list[dict]:
        cleaned = (q or "").strip()
        if not cleaned:
            return []
        normalized = slugify(cleaned).replace("-", " ").strip() or cleaned
        pattern = f"%{normalized}%"
        norm_title = func.immutable_unaccent(func.lower(Product.title))

        rows = (
            self._visible(db)
            .filter(Category.is_active == True)
            .options(joinedload(Product.category))
            .filter(norm_title.ilike(pattern) | (func.similarity(norm_title, normalized) > 0.2))
            .order_by(func.similarity(norm_title, normalized).desc(), *NEWEST_FIRST)
            .limit(limit)
            .all()
        )
        suggestions = []
        for p in rows:
            imgs = p.product_images or []
            primary = next((i for i in imgs if i.is_primary), imgs[0] if imgs else None)
            suggestions.append(
                {
                    "product_id": p.product_id,
                    "title": p.title,
                    "slug": p.slug,
                    "price": p.price,
                    "thumbnail_url": primary.image_url if primary else None,
                    "category_name": p.category.name if p.category else None,
                }
            )
        return suggestions

    def zero_result_recovery(self, db: Session, q: str, limit: int = 6) -> dict:
        popular_rows = (
            db.query(
                func.lower(SearchLog.query_text).label("q"),
                func.count(SearchLog.search_log_id).label("cnt"),
            )
            .filter(SearchLog.result_count > 0)
            .group_by(func.lower(SearchLog.query_text))
            .order_by(func.count(SearchLog.search_log_id).desc())
            .limit(6)
            .all()
        )
        popular_queries = [r.q for r in popular_rows if r.q]
        if len(popular_queries) < 4:
            cats = (
                db.query(Category.name)
                .filter(Category.is_active == True, Category.is_deleted == False)
                .order_by(Category.category_id.asc())
                .limit(6)
                .all()
            )
            for (cname,) in cats:
                if cname and cname.lower() not in [pq.lower() for pq in popular_queries]:
                    popular_queries.append(cname)
                if len(popular_queries) >= 6:
                    break

        suggested = (
            self._visible(db)
            .filter(Category.is_active == True)
            .order_by(Product.avg_rating.desc(), *NEWEST_FIRST)
            .limit(limit)
            .all()
        )
        return {
            "query": (q or "").strip(),
            "popular_queries": popular_queries,
            "suggested_products": suggested,
        }

    def get_search_analytics(self, db: Session, limit: int = 10) -> dict:
        total_searches = db.query(func.count(SearchLog.search_log_id)).scalar() or 0
        zero_result_searches = (
            db.query(func.count(SearchLog.search_log_id)).filter(SearchLog.result_count == 0).scalar() or 0
        )
        zero_rate = round((zero_result_searches / total_searches) * 100, 1) if total_searches > 0 else 0.0

        top_rows = (
            db.query(
                func.lower(SearchLog.query_text).label("q"),
                func.count(SearchLog.search_log_id).label("cnt"),
                func.avg(SearchLog.result_count).label("avg_res"),
                func.max(SearchLog.created_at).label("last_at"),
            )
            .group_by(func.lower(SearchLog.query_text))
            .order_by(func.count(SearchLog.search_log_id).desc())
            .limit(limit)
            .all()
        )
        zero_rows = (
            db.query(
                func.lower(SearchLog.query_text).label("q"),
                func.count(SearchLog.search_log_id).label("cnt"),
                func.avg(SearchLog.result_count).label("avg_res"),
                func.max(SearchLog.created_at).label("last_at"),
            )
            .filter(SearchLog.result_count == 0)
            .group_by(func.lower(SearchLog.query_text))
            .order_by(func.count(SearchLog.search_log_id).desc())
            .limit(limit)
            .all()
        )

        def _fmt(rows):
            return [
                {
                    "query_text": r.q,
                    "search_count": int(r.cnt),
                    "avg_results": round(float(r.avg_res or 0), 1),
                    "last_searched_at": r.last_at,
                }
                for r in rows
            ]

        return {
            "total_searches": int(total_searches),
            "zero_result_searches": int(zero_result_searches),
            "zero_result_rate": zero_rate,
            "top_queries": _fmt(top_rows),
            "zero_result_queries": _fmt(zero_rows),
        }

    # ---------- Public Product Q&A ----------

    def list_questions(self, db: Session, product_id: int) -> list[ProductQuestion]:
        rows = (
            db.query(ProductQuestion)
            .options(joinedload(ProductQuestion.asker), joinedload(ProductQuestion.answerer))
            .filter(ProductQuestion.product_id == product_id, ProductQuestion.is_deleted == False)
            .order_by(ProductQuestion.created_at.desc(), ProductQuestion.question_id.desc())
            .all()
        )
        for q in rows:
            q.asker_name = q.asker.full_name if q.asker else None
            q.answerer_name = q.answerer.full_name if q.answerer else None
        return rows

    def create_question(self, db: Session, product_id: int, asker_id: int, question_text: str) -> ProductQuestion:
        product = self.get_by_id(db, product_id)
        if not product or product.status != ProductStatus.APPROVED:
            raise NotFoundError("Không tìm thấy sản phẩm.")
        q = ProductQuestion(
            product_id=product_id,
            asker_id=asker_id,
            question_text=question_text.strip(),
        )
        db.add(q)
        db.commit()
        db.refresh(q)
        asker = db.get(User, asker_id)
        q.asker_name = asker.full_name if asker else None
        q.answerer_name = None
        return q

    def answer_question(
        self, db: Session, product_id: int, question_id: int, answerer: User, answer_text: str
    ) -> ProductQuestion:
        product = self.get_by_id(db, product_id)
        if not product:
            raise NotFoundError("Không tìm thấy sản phẩm.")
        if product.seller_id != answerer.user_id and not answerer.has_role(RoleId.ADMIN):
            raise ForbiddenError("Chỉ người bán sản phẩm hoặc Quản trị viên mới có thể trả lời câu hỏi này.")

        q = (
            db.query(ProductQuestion)
            .options(joinedload(ProductQuestion.asker))
            .filter(
                ProductQuestion.question_id == question_id,
                ProductQuestion.product_id == product_id,
                ProductQuestion.is_deleted == False,
            )
            .first()
        )
        if not q:
            raise NotFoundError("Không tìm thấy câu hỏi.")

        q.answer_text = answer_text.strip()
        q.answered_by = answerer.user_id
        q.answered_at = datetime.utcnow()
        db.commit()
        db.refresh(q)
        q.asker_name = q.asker.full_name if q.asker else None
        q.answerer_name = answerer.full_name
        return q

    def create_review_reply(self, db: Session, review_id: int, sender_id: int, content: str) -> dict:
        review = (
            db.query(Review)
            .options(joinedload(Review.product))
            .filter(Review.review_id == review_id, Review.is_deleted == False)
            .first()
        )
        if not review or not review.product:
            raise NotFoundError("Không tìm thấy đánh giá.")

        seller_id = review.product.seller_id
        if sender_id not in (review.buyer_id, seller_id):
            raise ForbiddenError("Chỉ người mua đã viết đánh giá này và người bán sản phẩm mới có thể phản hồi.")

        text = content.strip()
        if not text:
            raise BadRequestError("Nội dung phản hồi không được để trống.")

        reply = ReviewReply(review_id=review_id, sender_id=sender_id, content=text)
        db.add(reply)
        db.commit()
        db.refresh(reply)

        sender = db.get(User, sender_id)
        now = datetime.utcnow()
        sender_name = None
        if sender is not None:
            exp = sender.store_expires_at
            if exp is not None and exp.tzinfo is not None:
                exp = exp.replace(tzinfo=None)
            is_pro = bool(sender.is_pro_store and (exp is None or exp > now))
            sender_name = (sender.store_name if is_pro else None) or sender.full_name or sender.username

        return {
            "reply_id": reply.reply_id,
            "review_id": reply.review_id,
            "sender_id": reply.sender_id,
            "sender_name": sender_name,
            "is_seller": reply.sender_id == seller_id,
            "content": reply.content,
            "created_at": reply.created_at,
        }


crud_product = CRUDProduct(Product)
