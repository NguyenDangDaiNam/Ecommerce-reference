from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin, get_current_user, get_db
from app.core.constants import OrderStatus, ProductStatus, RoleId
from app.crud.stats import revenue_series
from app.crud.user import crud_user
from app.models import ContactInfo, Order, Product, Review, User, Wishlist
from app.schemas import (
    ChangePasswordRequest,
    ContactInfoCreate,
    ContactInfoResponse,
    Message,
    RevenuePoint,
    UserDetailResponse,
    UserResponse,
    UserUpdate,
    WishlistItemResponse,
)
from app.services.storage import save_image

router = APIRouter(prefix="/users", tags=["users"])


def to_public_user(user: User) -> UserResponse:
    """Trust score is only meaningful (and shown) for seller accounts."""
    response = UserResponse.model_validate(user)
    if not user.has_role(RoleId.USER):
        response.trust_score = None
    return response


# ---------- current user ----------


@router.get("/me", response_model=UserDetailResponse)
def get_current_user_info(current_user: User = Depends(get_current_user)):
    return to_public_user(current_user)


@router.put("/me", response_model=UserResponse)
def update_current_user(
    user_update: UserUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    # Users cannot (re)activate themselves through their profile.
    return crud_user.update(db, current_user, user_update.model_dump(exclude_unset=True, exclude={"is_active"}))


@router.post("/me/change-password", response_model=Message)
def change_my_password(
    payload: ChangePasswordRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not crud_user.change_password(db, current_user, payload.current_password, payload.new_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    return Message(message="Password updated successfully")


@router.post("/me/avatar", response_model=UserResponse)
async def upload_avatar(
    file: UploadFile = File(...), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Saved as user_{role}_{id}_{name}.ext under media/users."""
    current_user.avatar_url = await save_image(file, "users", f"user_{current_user.role_id}_{current_user.user_id}")
    db.commit()
    db.refresh(current_user)
    return current_user


# ---------- address book ----------


@router.get("/me/contacts", response_model=list[ContactInfoResponse])
def get_my_contacts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(ContactInfo)
        .filter(ContactInfo.user_id == current_user.user_id, ContactInfo.is_deleted == False)
        .order_by(ContactInfo.is_default.desc(), ContactInfo.created_at.desc())
        .all()
    )


def _unset_default_contacts(db: Session, user_id: int) -> None:
    db.query(ContactInfo).filter(ContactInfo.user_id == user_id).update({"is_default": False})


def _get_own_contact(db: Session, user_id: int, contact_id: int) -> ContactInfo:
    contact = (
        db.query(ContactInfo)
        .filter(ContactInfo.contact_id == contact_id, ContactInfo.user_id == user_id, ContactInfo.is_deleted == False)
        .first()
    )
    if not contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    return contact


@router.post("/me/contacts", response_model=ContactInfoResponse, status_code=status.HTTP_201_CREATED)
def create_contact(
    contact_in: ContactInfoCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    has_contacts = (
        db.query(ContactInfo.contact_id)
        .filter(ContactInfo.user_id == current_user.user_id, ContactInfo.is_deleted == False)
        .first()
    )
    is_default = contact_in.is_default or not has_contacts  # the first address becomes the default
    if is_default:
        _unset_default_contacts(db, current_user.user_id)

    contact = ContactInfo(**contact_in.model_dump(exclude={"is_default"}), user_id=current_user.user_id)
    contact.is_default = is_default
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


@router.post("/me/contacts/{contact_id}/set-default", response_model=ContactInfoResponse)
def set_default_contact(contact_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = _get_own_contact(db, current_user.user_id, contact_id)
    _unset_default_contacts(db, current_user.user_id)
    contact.is_default = True
    db.commit()
    db.refresh(contact)
    return contact


@router.delete("/me/contacts/{contact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contact(contact_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contact = _get_own_contact(db, current_user.user_id, contact_id)
    contact.is_deleted = True
    db.commit()


# ---------- wishlist ----------


@router.get("/me/wishlist/ids", response_model=list[int])
def get_my_wishlist_ids(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Wishlist.product_id)
        .join(Product, Wishlist.product_id == Product.product_id)
        .filter(Wishlist.user_id == current_user.user_id, Product.is_deleted == False)
        .all()
    )
    return [int(pid) for (pid,) in rows]


@router.get("/me/wishlist", response_model=list[WishlistItemResponse])
def get_my_wishlist(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy.orm import joinedload

    return (
        db.query(Wishlist)
        .join(Product, Wishlist.product_id == Product.product_id)
        .options(joinedload(Wishlist.product).joinedload(Product.product_images))
        .filter(Wishlist.user_id == current_user.user_id, Product.is_deleted == False)
        .order_by(Wishlist.created_at.desc(), Wishlist.wishlist_id.desc())
        .all()
    )


@router.post("/me/wishlist/{product_id}", response_model=Message, status_code=status.HTTP_201_CREATED)
def add_to_wishlist(product_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.product_id == product_id, Product.is_deleted == False).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm.")
    existing = (
        db.query(Wishlist)
        .filter(Wishlist.user_id == current_user.user_id, Wishlist.product_id == product_id)
        .first()
    )
    if existing:
        return Message(message="Sản phẩm đã có trong danh sách yêu thích.")
    db.add(Wishlist(user_id=current_user.user_id, product_id=product_id))
    db.commit()
    return Message(message="Đã lưu vào danh sách yêu thích.")


@router.delete("/me/wishlist/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_wishlist(product_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = (
        db.query(Wishlist)
        .filter(Wishlist.user_id == current_user.user_id, Wishlist.product_id == product_id)
        .first()
    )
    if item:
        db.delete(item)
        db.commit()


# ---------- seller dashboard ----------


@router.get("/seller/dashboard-stats")
def get_seller_stats(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    seller_id = current_user.user_id

    def count_products(*conditions) -> int:
        return (
            db.query(func.count(Product.product_id))
            .filter(Product.seller_id == seller_id, Product.is_deleted == False, *conditions)
            .scalar()
        )

    def payout(*statuses) -> float:
        total = (
            db.query(func.sum(Order.seller_payout))
            .filter(Order.seller_id == seller_id, Order.order_status.in_(statuses), Order.is_deleted == False)
            .scalar()
        )
        return float(total or 0)

    new_orders = (
        db.query(func.count(Order.order_id))
        .filter(
            Order.seller_id == seller_id, Order.order_status == OrderStatus.PENDING, Order.is_deleted == False
        )
        .scalar()
    )
    avg_rating, review_count = (
        db.query(func.avg(Review.rating), func.count(Review.review_id))
        .join(Product)
        .filter(Product.seller_id == seller_id, Review.is_deleted == False)
        .one()
    )
    return {
        # listings currently visible on the marketplace
        "totalProducts": count_products(Product.status == ProductStatus.APPROVED),
        "pendingProducts": count_products(Product.status == ProductStatus.PENDING),
        "newOrders": new_orders,
        # earned = delivered + completed orders (after the 5% platform fee)
        "revenue": payout(OrderStatus.DELIVERED, OrderStatus.COMPLETED),
        # part of it already released to the seller's balance (buyer confirmed / dispute rejected)
        "releasedRevenue": payout(OrderStatus.COMPLETED),
        # orders in progress whose money is still held in escrow
        "pendingRevenue": payout(OrderStatus.CONFIRMED, OrderStatus.SHIPPING),
        "rating": round(float(avg_rating or 0), 1),
        "reviewCount": review_count,
    }


@router.get("/seller/revenue-chart", response_model=list[RevenuePoint])
def get_seller_revenue_chart(
    view: str = Query("year", pattern="^(year|month)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return revenue_series(db, view, seller_id=current_user.user_id)


# ---------- admin / public profiles ----------


@router.get("", response_model=list[UserResponse])
def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    return [to_public_user(u) for u in crud_user.get_active_with_roles(db, skip=skip, limit=limit)]


@router.get("/{user_id}", response_model=UserResponse)
def get_user(user_id: int, db: Session = Depends(get_db)):
    """Public seller profile."""
    user = crud_user.get(db, user_id)
    if not user or user.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return to_public_user(user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    user = crud_user.get(db, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    crud_user.soft_delete(db, user)
