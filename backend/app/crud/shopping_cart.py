"""Shopping cart.

Cart items no longer reserve or deduct `product.quantity`.
Stock is checked against available inventory when adding/updating cart items,
and is locked + deducted atomically at checkout (`crud_order.create_orders`).
"""

from datetime import datetime

from sqlalchemy.orm import Session, joinedload

from app.core.constants import ProductStatus
from app.core.exceptions import BadRequestError
from app.models import Product, ShoppingCart, ShoppingCartItem


def _ensure_stock_available(product: Product, requested_qty: int) -> None:
    if product.quantity < requested_qty:
        raise BadRequestError(f"Sản phẩm hiện chỉ còn {product.quantity} món. Vui lòng giảm số lượng!")


class CRUDShoppingCart:
    def get_by_user_id(self, db: Session, user_id: int) -> ShoppingCart | None:
        return (
            db.query(ShoppingCart)
            .options(joinedload(ShoppingCart.cart_items).joinedload(ShoppingCartItem.product))
            .filter(ShoppingCart.user_id == user_id)
            .first()
        )

    def get_or_create(self, db: Session, user_id: int) -> ShoppingCart:
        cart = self.get_by_user_id(db, user_id)
        if cart:
            return cart
        cart = ShoppingCart(user_id=user_id, last_updated=datetime.utcnow())
        db.add(cart)
        db.commit()
        db.refresh(cart)
        return cart

    def get_item(self, db: Session, cart_item_id: int) -> ShoppingCartItem | None:
        return db.query(ShoppingCartItem).filter(ShoppingCartItem.cart_item_id == cart_item_id).first()

    def _get_live_product(self, db: Session, product_id: int, approved_only: bool = False) -> Product | None:
        query = db.query(Product).filter(Product.product_id == product_id, Product.is_deleted == False)
        if approved_only:
            query = query.filter(Product.status == ProductStatus.APPROVED)
        return query.first()

    def add_item(self, db: Session, user_id: int, product_id: int, quantity: int) -> ShoppingCartItem:
        product = self._get_live_product(db, product_id, approved_only=True)
        if not product:
            raise BadRequestError("Sản phẩm không tồn tại hoặc đã bị xóa")

        cart = self.get_or_create(db, user_id)
        item = (
            db.query(ShoppingCartItem)
            .filter(ShoppingCartItem.cart_id == cart.cart_id, ShoppingCartItem.product_id == product_id)
            .first()
        )
        target_qty = (item.quantity if item else 0) + quantity
        _ensure_stock_available(product, target_qty)

        if item:
            item.quantity = target_qty
        else:
            item = ShoppingCartItem(cart_id=cart.cart_id, product_id=product_id, quantity=quantity)
            db.add(item)

        cart.last_updated = datetime.utcnow()
        db.commit()
        db.refresh(item)
        return item

    def update_quantity(self, db: Session, item: ShoppingCartItem, quantity: int) -> ShoppingCartItem:
        product = self._get_live_product(db, item.product_id, approved_only=True)
        if not product:
            raise BadRequestError("Sản phẩm không tồn tại hoặc không còn khả dụng")
        _ensure_stock_available(product, quantity)

        item.quantity = quantity
        item.added_at = datetime.utcnow()
        item.cart.last_updated = datetime.utcnow()
        db.commit()
        db.refresh(item)
        return item

    def remove_item(self, db: Session, item: ShoppingCartItem) -> None:
        item.cart.last_updated = datetime.utcnow()
        db.delete(item)
        db.commit()

    def clear(self, db: Session, user_id: int) -> None:
        cart = self.get_by_user_id(db, user_id)
        if not cart:
            return
        for item in list(cart.cart_items):
            db.delete(item)
        cart.last_updated = datetime.utcnow()
        db.commit()

    def remove_ordered_products(self, db: Session, user_id: int, product_ids: list[int]) -> None:
        """Drop ordered items from the buyer's cart after checkout."""
        cart = db.query(ShoppingCart).filter(ShoppingCart.user_id == user_id).first()
        if not cart or not product_ids:
            return
        db.query(ShoppingCartItem).filter(
            ShoppingCartItem.cart_id == cart.cart_id,
            ShoppingCartItem.product_id.in_(product_ids),
        ).delete(synchronize_session=False)
        db.commit()


crud_cart = CRUDShoppingCart()
