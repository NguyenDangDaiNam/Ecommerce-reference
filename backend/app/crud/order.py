import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session, joinedload

from app.core.constants import (
    DEFAULT_TRUST_SCORE,
    MIN_COD_TRUST_SCORE,
    PAYMENT_TIMEOUT_MINUTES,
    PLATFORM_FEE_RATE,
    TRUST_PENALTY_DISPUTE_REFUND,
    TRUST_REWARD_ORDER_COMPLETED,
    DiscountType,
    DisputeStatus,
    OrderStatus,
    PaymentMethodId,
    PaymentStatus,
    ProductStatus,
    RoleId,
    TransactionStatus,
    TransactionType,
)
from app.core.exceptions import BadRequestError, NotFoundError
from app.crud.base import CRUDBase
from app.models import Dispute, Order, OrderDetail, PaymentMethod, Product, Transaction, User, ViolationLog, Voucher
from app.services.fraud_detection import score_transaction
from app.services.shipping import calculate_seller_shipping


def calculate_discount(voucher: Voucher, order_amount: Decimal) -> Decimal:
    if voucher.discount_type == DiscountType.FIXED:
        discount = voucher.discount_value
    else:
        discount = order_amount * (voucher.discount_value / Decimal("100"))
    return min(discount, order_amount)


def _split_amount_proportionally(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split a monetary amount proportionally across sub-orders with remainder on the last slice."""
    if not weights or total <= 0:
        return [Decimal("0")] * len(weights)
    if len(weights) == 1:
        return [total]
    grand_weight = sum(weights, Decimal("0"))
    if grand_weight <= 0:
        return [Decimal("0")] * (len(weights) - 1) + [total]

    parts: list[Decimal] = []
    allocated = Decimal("0")
    for w in weights[:-1]:
        share = (total * w / grand_weight).quantize(Decimal("0.01"))
        parts.append(share)
        allocated += share
    parts.append(total - allocated)
    return parts


class CRUDOrder(CRUDBase[Order]):
    def get_by_id(self, db: Session, order_id: int) -> Order | None:
        return (
            db.query(Order)
            .options(
                joinedload(Order.buyer),
                joinedload(Order.seller),
                joinedload(Order.payment_method),
                joinedload(Order.order_details).joinedload(OrderDetail.product).joinedload(Product.product_images),
                joinedload(Order.transactions),
                joinedload(Order.disputes),
            )
            .filter(Order.order_id == order_id, Order.is_deleted == False)
            .first()
        )

    def get_seller_ids(self, db: Session, order_id: int) -> set[int]:
        order = self.get_by_id(db, order_id)
        return {order.seller_id} if order else set()

    def get_by_buyer(
        self, db: Session, buyer_id: int, status: int | None = None, skip: int = 0, limit: int = 100
    ) -> list[Order]:
        query = db.query(Order).filter(Order.buyer_id == buyer_id, Order.is_deleted == False)
        if status is not None:
            query = query.filter(Order.order_status == status)
        return query.order_by(Order.order_date.desc(), Order.order_id.desc()).offset(skip).limit(limit).all()

    def get_by_seller(self, db: Session, seller_id: int, skip: int = 0, limit: int = 100) -> list[Order]:
        return (
            db.query(Order)
            .filter(Order.seller_id == seller_id, Order.is_deleted == False)
            .order_by(Order.order_date.desc(), Order.order_id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def get_by_checkout_group(self, db: Session, checkout_group_id: uuid.UUID, buyer_id: int) -> list[Order]:
        return (
            db.query(Order)
            .filter(
                Order.checkout_group_id == checkout_group_id,
                Order.buyer_id == buyer_id,
                Order.is_deleted == False,
            )
            .order_by(Order.order_id.asc())
            .all()
        )

    def find_reusable_paypal_order(self, db: Session, buyer_id: int, payment_method_id: int) -> Order | None:
        """A pending PayPal order created < 5 minutes ago is reused when the buyer retries checkout."""
        order = (
            db.query(Order)
            .filter(
                Order.buyer_id == buyer_id,
                Order.order_status == OrderStatus.PENDING,
                Order.payment_method_id == payment_method_id,
                Order.is_deleted == False,
            )
            .order_by(Order.order_date.desc(), Order.order_id.desc())
            .first()
        )
        if order and (datetime.utcnow() - order.order_date).total_seconds() < 300:
            return order
        return None

    # ---------- vouchers ----------

    def get_valid_voucher(self, db: Session, code: str, order_amount: Decimal) -> Voucher:
        now = datetime.utcnow()
        voucher = (
            db.query(Voucher)
            .filter(Voucher.code == code.strip().upper(), Voucher.is_active == True, Voucher.is_deleted == False)
            .first()
        )
        if not voucher:
            raise NotFoundError("Mã giảm giá không tồn tại hoặc đã bị khóa.")
        if voucher.valid_from > now:
            raise BadRequestError("Mã giảm giá chưa đến thời gian sử dụng.")
        if voucher.valid_to < now:
            raise BadRequestError("Mã giảm giá đã hết hạn.")
        if voucher.max_usage is not None and voucher.usage_count >= voucher.max_usage:
            raise BadRequestError("Mã giảm giá đã hết lượt sử dụng.")
        if voucher.min_order_amount and order_amount < voucher.min_order_amount:
            raise BadRequestError(f"Đơn hàng tối thiểu {voucher.min_order_amount:,.0f}đ để dùng mã này.")
        return voucher

    # ---------- checkout ----------

    def estimate_shipping(self, db: Session, items: list[dict], shipping_province: str | None) -> dict:
        """Compute per-seller shipping breakdown from live product weight, transfer method, and province."""
        products = self._load_products(db, items)
        qty_by_pid: dict[int, int] = defaultdict(int)
        for item in items:
            qty_by_pid[item["product_id"]] += int(item["quantity"])

        items_by_seller: dict[int, list[tuple[Product, int]]] = defaultdict(list)
        for pid, qty in qty_by_pid.items():
            prod = products[pid]
            items_by_seller[prod.seller_id].append((prod, qty))

        seller_ids = list(items_by_seller.keys())
        sellers = {
            u.user_id: u.full_name
            for u in db.query(User).filter(User.user_id.in_(seller_ids)).all()
        }

        parcels = []
        total_shipping = Decimal("0")
        for sid in seller_ids:
            group = items_by_seller[sid]
            subtotal = sum((p.price * Decimal(q) for p, q in group), Decimal("0"))
            calc = calculate_seller_shipping(group, shipping_province)
            total_shipping += calc["shipping_fee"]
            parcels.append(
                {
                    "seller_id": sid,
                    "seller_name": sellers.get(sid, f"Người bán #{sid}"),
                    "subtotal": subtotal,
                    "shipping_fee": calc["shipping_fee"],
                    "weight_grams": calc["weight_grams"],
                    "is_o2o": calc["is_o2o"],
                    "same_province": calc["same_province"],
                    "label": calc["label"],
                }
            )
        return {"total_shipping_fee": total_shipping, "parcels": parcels}

    def estimate_total(
        self, db: Session, items: list[dict], shipping_province: str | None = None
    ) -> Decimal:
        prices = self._load_products(db, items)
        subtotal = sum((prices[i["product_id"]].price * i["quantity"] for i in items), Decimal("0"))
        shipping = self.estimate_shipping(db, items, shipping_province)["total_shipping_fee"]
        return subtotal + shipping

    def _load_products(self, db: Session, items: list[dict]) -> dict[int, Product]:
        ids = {item["product_id"] for item in items}
        products = {p.product_id: p for p in db.query(Product).filter(Product.product_id.in_(ids)).all()}
        missing = ids - products.keys()
        if missing:
            raise BadRequestError(f"Product {min(missing)} not found")
        return products

    def create_orders(
        self,
        db: Session,
        buyer_id: int,
        contact_id: int | None,
        payment_method_id: int,
        order_items: list[dict],
        shipping_fee: Decimal = Decimal("0"),
        voucher_code: str | None = None,
        notes: str | None = None,
        shipping_address: str | None = None,
        phone_number: str | None = None,
        receiver_name: str | None = None,
        shipping_province: str | None = None,
    ) -> list[Order]:
        """Split checkout items by seller_id, lock/deduct stock atomically, and create one Order per seller."""
        qty_by_pid: dict[int, int] = defaultdict(int)
        for item in order_items:
            qty_by_pid[item["product_id"]] += int(item["quantity"])

        # Lock product rows in sorted ID order to prevent race conditions and deadlocks.
        sorted_pids = sorted(qty_by_pid.keys())
        locked_products = (
            db.query(Product)
            .filter(Product.product_id.in_(sorted_pids))
            .order_by(Product.product_id.asc())
            .with_for_update()
            .all()
        )
        products = {p.product_id: p for p in locked_products}

        for pid in sorted_pids:
            product = products.get(pid)
            if not product or product.is_deleted:
                raise BadRequestError(f"Product {pid} not found")
            if product.status != ProductStatus.APPROVED:
                raise BadRequestError(f"Sản phẩm '{product.title}' hiện không khả dụng để đặt hàng.")
            if product.seller_id == buyer_id:
                raise BadRequestError(f"You cannot order your own product '{product.title}'")
            req_qty = qty_by_pid[pid]
            if product.quantity < req_qty:
                raise BadRequestError(
                    f"Sản phẩm '{product.title}' hiện chỉ còn {product.quantity} món. Vui lòng giảm số lượng!"
                )

        # Deduct stock atomically at checkout.
        now = datetime.utcnow()
        for pid in sorted_pids:
            product = products[pid]
            product.quantity -= qty_by_pid[pid]
            if product.quantity == 0:
                product.status = ProductStatus.SOLD_OUT
                product.sold_at = now

        # Group items by seller_id.
        items_by_seller: dict[int, list[tuple[Product, int]]] = defaultdict(list)
        for pid in sorted_pids:
            product = products[pid]
            items_by_seller[product.seller_id].append((product, qty_by_pid[pid]))

        seller_ids = list(items_by_seller.keys())
        seller_subtotals = [
            sum((prod.price * Decimal(qty) for prod, qty in items_by_seller[sid]), Decimal("0"))
            for sid in seller_ids
        ]
        grand_subtotal = sum(seller_subtotals, Decimal("0"))

        voucher = self.get_valid_voucher(db, voucher_code, grand_subtotal) if voucher_code else None
        grand_discount = calculate_discount(voucher, grand_subtotal) if voucher else Decimal("0")
        if voucher:
            voucher.usage_count += 1

        discounts = _split_amount_proportionally(grand_discount, seller_subtotals)
        shipping_fees = [
            calculate_seller_shipping(items_by_seller[sid], shipping_province)["shipping_fee"]
            for sid in seller_ids
        ]

        payment_method = db.get(PaymentMethod, payment_method_id)
        expires_at = (
            now + timedelta(minutes=PAYMENT_TIMEOUT_MINUTES)
            if payment_method and payment_method.is_online
            else None
        )
        checkout_group_id = uuid.uuid4()

        buyer = db.get(User, buyer_id)
        if (
            payment_method_id == PaymentMethodId.COD
            and buyer
            and buyer.trust_score is not None
            and Decimal(str(buyer.trust_score)) < MIN_COD_TRUST_SCORE
        ):
            raise BadRequestError(
                f"Điểm uy tín của bạn ({float(buyer.trust_score):.0f}/100) dưới {int(MIN_COD_TRUST_SCORE)} điểm. "
                "Vui lòng chọn phương thức thanh toán trực tuyến thay cho COD."
            )
        balance = buyer.balance if buyer else Decimal("0")
        safe_receiver_name = receiver_name or (buyer.full_name if buyer else "Khách hàng")
        safe_receiver_phone = phone_number or (buyer.phone_number if buyer and buyer.phone_number else "")

        created_orders: list[Order] = []
        for idx, seller_id in enumerate(seller_ids):
            sub_total = seller_subtotals[idx]
            sub_discount = discounts[idx]
            sub_shipping = shipping_fees[idx]
            sub_final = max(Decimal("0"), sub_total - sub_discount + sub_shipping)
            platform_fee = (sub_total * PLATFORM_FEE_RATE).quantize(Decimal("0.01"))
            seller_payout = max(Decimal("0"), sub_total - platform_fee)

            order = Order(
                buyer_id=buyer_id,
                seller_id=seller_id,
                checkout_group_id=checkout_group_id,
                contact_id=contact_id,
                payment_method_id=payment_method_id,
                voucher_id=voucher.voucher_id if voucher else None,
                total_amount=sub_total,
                shipping_fee=sub_shipping,
                discount_amount=sub_discount,
                final_amount=sub_final,
                platform_fee=platform_fee,
                seller_payout=seller_payout,
                order_status=OrderStatus.PENDING,
                payment_status=PaymentStatus.UNPAID,
                receiver_name=safe_receiver_name,
                receiver_phone=safe_receiver_phone,
                shipping_province=shipping_province,
                shipping_address=shipping_address,
                tracking_number=None,
                notes=notes,
                payment_expires_at=expires_at,
            )
            db.add(order)
            db.flush()

            risk = score_transaction(sub_final, balance)
            db.add(
                Transaction(
                    order_id=order.order_id,
                    user_id=buyer_id,
                    payment_method_id=payment_method_id,
                    transaction_type=TransactionType.PAYMENT,
                    amount=sub_final,
                    balance_before=balance,
                    balance_after=balance,
                    reference_number=f"REF-{uuid.uuid4().hex[:8].upper()}-{order.order_id}",
                    idempotency_key=f"pay-{checkout_group_id}-{seller_id}",
                    transaction_status=TransactionStatus.PENDING,
                    address=shipping_address,
                    fraud_score=risk.score,
                )
            )
            for prod, qty in items_by_seller[seller_id]:
                db.add(
                    OrderDetail(
                        order_id=order.order_id,
                        product_id=prod.product_id,
                        quantity=qty,
                        price_at_purchase=prod.price,
                        subtotal=prod.price * Decimal(qty),
                    )
                )
            created_orders.append(order)

        db.commit()
        for order in created_orders:
            db.refresh(order)
        return created_orders

    def create_order(
        self,
        db: Session,
        buyer_id: int,
        contact_id: int | None,
        payment_method_id: int,
        order_items: list[dict],
        shipping_fee: Decimal = Decimal("0"),
        voucher_code: str | None = None,
        notes: str | None = None,
        shipping_address: str | None = None,
        phone_number: str | None = None,
        receiver_name: str | None = None,
        shipping_province: str | None = None,
    ) -> Order:
        orders = self.create_orders(
            db=db,
            buyer_id=buyer_id,
            contact_id=contact_id,
            payment_method_id=payment_method_id,
            order_items=order_items,
            shipping_fee=shipping_fee,
            voucher_code=voucher_code,
            notes=notes,
            shipping_address=shipping_address,
            phone_number=phone_number,
            receiver_name=receiver_name,
            shipping_province=shipping_province,
        )
        primary = orders[0]
        primary.related_order_ids = [o.order_id for o in orders]
        return primary

    def expire_unpaid_orders(self, db: Session) -> int:
        """Auto-cancel pending online orders past payment_expires_at and release reserved stock."""
        now = datetime.utcnow()
        expired = (
            db.query(Order)
            .filter(
                Order.order_status == OrderStatus.PENDING,
                Order.payment_status == PaymentStatus.UNPAID,
                Order.payment_expires_at.isnot(None),
                Order.payment_expires_at < now,
                Order.is_deleted == False,
            )
            .all()
        )
        for order in expired:
            self._restock(order)
            order.order_status = OrderStatus.CANCELLED
        if expired:
            db.commit()
        return len(expired)

    def _release_escrow_to_seller(self, db: Session, order: Order) -> None:
        if order.payment_status == PaymentStatus.RELEASED_TO_SELLER:
            return
        idem_key = f"release-{order.order_id}"
        if db.query(Transaction).filter(Transaction.idempotency_key == idem_key).first():
            order.payment_status = PaymentStatus.RELEASED_TO_SELLER
            return

        seller = db.get(User, order.seller_id)
        before = seller.balance if seller and seller.balance is not None else Decimal("0")
        after = before + order.seller_payout
        if seller:
            seller.balance = after

        order.payment_status = PaymentStatus.RELEASED_TO_SELLER
        db.add(
            Transaction(
                order_id=order.order_id,
                user_id=order.seller_id,
                payment_method_id=order.payment_method_id,
                transaction_type=TransactionType.ESCROW_RELEASE,
                amount=order.seller_payout,
                balance_before=before,
                balance_after=after,
                transaction_status=TransactionStatus.SUCCESS,
                reference_number=f"REL-{uuid.uuid4().hex[:8].upper()}-{order.order_id}",
                idempotency_key=idem_key,
                paid_at=datetime.utcnow(),
                address=order.shipping_address,
            )
        )

    def update_status(self, db: Session, order: Order, new_status: int, tracking_number: str | None = None) -> Order:
        now = datetime.utcnow()
        if new_status == OrderStatus.CANCELLED and order.order_status != OrderStatus.CANCELLED:
            self._restock(order)
            if order.voucher and order.voucher.usage_count > 0:
                order.voucher.usage_count -= 1
        elif new_status == OrderStatus.DELIVERED and order.order_status != OrderStatus.DELIVERED:
            order.delivered_at = now
        elif new_status == OrderStatus.COMPLETED and order.order_status != OrderStatus.COMPLETED:
            order.completed_at = now
            if order.delivered_at is None:
                order.delivered_at = now
            self._release_escrow_to_seller(db, order)
            self._reward_completed_order_trust(db, order)

        order.order_status = new_status
        if tracking_number:
            order.tracking_number = tracking_number
        db.commit()
        db.refresh(order)
        return order

    # ---------- disputes & escrow resolution ----------

    def create_dispute(
        self, db: Session, order: Order, buyer_id: int, reason: str, description: str | None, evidence_urls: list[str]
    ) -> Dispute:
        if order.order_status not in (OrderStatus.SHIPPING, OrderStatus.DELIVERED):
            raise BadRequestError("Chỉ có thể khiếu nại đơn hàng đang giao hoặc đã giao.")
        existing = (
            db.query(Dispute)
            .filter(Dispute.order_id == order.order_id, Dispute.status == DisputeStatus.PENDING)
            .first()
        )
        if existing:
            raise BadRequestError("Đơn hàng này đang có một khiếu nại chờ xử lý.")

        dispute = Dispute(
            order_id=order.order_id,
            buyer_id=buyer_id,
            reason=reason,
            description=description,
            evidence_urls=evidence_urls,
            status=DisputeStatus.PENDING,
        )
        order.order_status = OrderStatus.DISPUTED
        db.add(dispute)
        db.commit()
        db.refresh(dispute)
        return dispute

    def resolve_dispute(
        self, db: Session, dispute_id: int, resolver_id: int, resolution_status: int, resolution_note: str | None
    ) -> Dispute:
        dispute = db.get(Dispute, dispute_id)
        if not dispute:
            raise NotFoundError("Không tìm thấy khiếu nại.")
        if dispute.status != DisputeStatus.PENDING:
            raise BadRequestError("Khiếu nại này đã được xử lý.")

        order = self.get_by_id(db, dispute.order_id)
        if not order:
            raise NotFoundError("Không tìm thấy đơn hàng liên quan.")

        now = datetime.utcnow()
        dispute.status = resolution_status
        dispute.resolved_by = resolver_id
        dispute.resolution_note = resolution_note
        dispute.resolved_at = now

        if resolution_status == DisputeStatus.REFUND_APPROVED:
            order.order_status = OrderStatus.REFUNDED
            order.payment_status = PaymentStatus.REFUNDED
            self._restock(order)

            idem_key = f"refund-{order.order_id}"
            if not db.query(Transaction).filter(Transaction.idempotency_key == idem_key).first():
                buyer = db.get(User, order.buyer_id)
                before = buyer.balance if buyer and buyer.balance is not None else Decimal("0")
                after = before + order.final_amount
                if buyer:
                    buyer.balance = after
                db.add(
                    Transaction(
                        order_id=order.order_id,
                        user_id=order.buyer_id,
                        payment_method_id=order.payment_method_id,
                        transaction_type=TransactionType.REFUND,
                        amount=order.final_amount,
                        balance_before=before,
                        balance_after=after,
                        transaction_status=TransactionStatus.SUCCESS,
                        reference_number=f"RFD-{uuid.uuid4().hex[:8].upper()}-{order.order_id}",
                        idempotency_key=idem_key,
                        paid_at=now,
                        address=order.shipping_address,
                    )
                )
            self._penalize_seller_for_dispute(db, order, dispute.dispute_id, resolver_id)
        else:
            order.order_status = OrderStatus.COMPLETED
            order.completed_at = now
            self._release_escrow_to_seller(db, order)
            self._reward_completed_order_trust(db, order)

        db.commit()
        db.refresh(dispute)
        return dispute

    @staticmethod
    def _reward_completed_order_trust(db: Session, order: Order) -> None:
        """Reward buyer and seller +2 trust_score (capped at 100) on successful order completion."""
        for uid in (order.buyer_id, order.seller_id):
            account = db.get(User, uid)
            if account and account.has_role(RoleId.USER):
                current = Decimal(str(account.trust_score if account.trust_score is not None else DEFAULT_TRUST_SCORE))
                account.trust_score = min(DEFAULT_TRUST_SCORE, current + TRUST_REWARD_ORDER_COMPLETED)

    @staticmethod
    def _penalize_seller_for_dispute(db: Session, order: Order, dispute_id: int, resolver_id: int) -> None:
        seller = db.get(User, order.seller_id)
        if not seller or not seller.has_role(RoleId.USER):
            return
        current = Decimal(str(seller.trust_score if seller.trust_score is not None else DEFAULT_TRUST_SCORE))
        seller.trust_score = max(Decimal("0.0"), current - TRUST_PENALTY_DISPUTE_REFUND)
        db.add(
            ViolationLog(
                user_id=seller.user_id,
                actor_id=resolver_id,
                reason=f"Dispute #{dispute_id} approved for refund on order #{order.order_id}",
                action_taken="DISPUTE_REFUND",
            )
        )
        if seller.trust_score <= 0:
            seller.is_active = False
            db.add(ViolationLog(user_id=seller.user_id, reason="Trust score dropped to 0", action_taken="BAN"))

    @staticmethod
    def _restock(order: Order) -> None:
        for detail in order.order_details:
            detail.product.quantity += detail.quantity
            if detail.product.status == ProductStatus.SOLD_OUT:
                detail.product.status = ProductStatus.APPROVED


crud_order = CRUDOrder(Order)
