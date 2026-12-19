from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from app.core.constants import ProductStatus
from app.schemas.common import ORMModel, UTCDateTime
from app.schemas.user import UserResponse

# ---------- Category ----------


class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    parent_id: int | None = None


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    parent_id: int | None = None
    is_active: bool | None = None


class CategoryResponse(CategoryBase, ORMModel):
    category_id: int
    slug: str | None = None
    is_active: bool
    is_deleted: bool
    created_at: UTCDateTime


# ---------- Product ----------


class ProductImageResponse(ORMModel):
    image_id: int
    image_url: str
    alt_text: str | None = None
    is_primary: bool = False
    display_order: int = 0


class ProductBase(BaseModel):
    category_id: int
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    price: Decimal = Field(..., gt=0)
    quantity: int = Field(..., ge=0)
    video_url: str | None = None
    weight_grams: int | None = None
    dimensions: str | None = None
    condition_rating: int | None = Field(None, ge=1, le=10)
    warranty_months: int = 0
    transfer_method: int = Field(1, ge=1, le=2)  # 1: shipping, 2: meetup
    pickup_province: str | None = Field(None, max_length=100)


class ProductUpdate(BaseModel):
    category_id: int | None = None
    title: str | None = None
    description: str | None = None
    price: Decimal | None = None
    quantity: int | None = None
    video_url: str | None = None
    weight_grams: int | None = None
    dimensions: str | None = None
    condition_rating: int | None = None
    warranty_months: int | None = None
    transfer_method: int | None = None
    pickup_province: str | None = Field(None, max_length=100)


class StatusUpdate(BaseModel):
    new_status: int
    reject_reason: str | None = None


class ProductResponse(ProductBase, ORMModel):
    product_id: int
    seller_id: int
    slug: str | None = None
    status: int
    reject_reason: str | None = None
    view_count: int
    avg_rating: Decimal = Decimal("0")
    review_count: int = 0
    is_deleted: bool
    created_at: UTCDateTime
    updated_at: UTCDateTime | None = None
    boost_type: int = 0
    boost_expires_at: UTCDateTime | None = None
    expires_at: UTCDateTime | None = None
    seller_is_pro: bool = False
    seller_store_name: str | None = None
    product_images: list[ProductImageResponse] = []

    @model_validator(mode="before")
    @classmethod
    def _populate_seller_store_info(cls, data):
        if isinstance(data, dict):
            return data
        seller = getattr(data, "__dict__", {}).get("seller")
        if seller is not None:
            now = datetime.utcnow()
            exp = getattr(seller, "store_expires_at", None)
            if exp is not None and exp.tzinfo is not None:
                exp = exp.replace(tzinfo=None)
            is_pro = bool(getattr(seller, "is_pro_store", False) and (exp is None or exp > now))
            try:
                setattr(data, "seller_is_pro", is_pro)
                setattr(data, "seller_store_name", getattr(seller, "store_name", None) if is_pro else None)
            except Exception:
                pass
        return data

    @computed_field
    @property
    def is_approved(self) -> bool:
        return self.status == ProductStatus.APPROVED


# ---------- Review ----------


class ReviewCreate(BaseModel):
    product_id: int | None = None
    order_id: int | None = None
    rating: int = Field(..., ge=1, le=5)
    title: str | None = Field(None, max_length=255)
    content: str | None = None


class ReviewReplyCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1500)


class ReviewReplyResponse(ORMModel):
    reply_id: int
    review_id: int
    sender_id: int
    sender_name: str | None = None
    is_seller: bool = False
    content: str
    created_at: UTCDateTime

    @model_validator(mode="before")
    @classmethod
    def _populate_sender_meta(cls, data):
        if isinstance(data, dict):
            return data
        sender = getattr(data, "__dict__", {}).get("sender")
        if sender is not None:
            now = datetime.utcnow()
            exp = getattr(sender, "store_expires_at", None)
            if exp is not None and exp.tzinfo is not None:
                exp = exp.replace(tzinfo=None)
            is_pro = bool(getattr(sender, "is_pro_store", False) and (exp is None or exp > now))
            store_name = getattr(sender, "store_name", None) if is_pro else None
            display_name = store_name or getattr(sender, "full_name", None) or getattr(sender, "username", None)
            try:
                setattr(data, "sender_name", display_name)
            except Exception:
                pass
        return data


class ProductReviewResponse(ORMModel):
    """Review as embedded in a product page."""

    review_id: int
    order_id: int | None = None
    product_id: int
    buyer_id: int
    rating: int
    content: str | None = None
    is_verified_purchase: bool = False
    is_deleted: bool = False
    created_at: UTCDateTime
    reviewer: UserResponse | None = None
    replies: list[ReviewReplyResponse] = []


class ReviewResponse(ORMModel):
    """Full review."""

    review_id: int
    order_id: int | None = None
    product_id: int | None = None
    buyer_id: int
    rating: int
    title: str | None = None
    content: str | None = None
    is_verified_purchase: bool
    helpful_count: int
    created_at: UTCDateTime
    updated_at: UTCDateTime | None = None
    is_deleted: bool
    reviewer: UserResponse | None = None
    product: ProductResponse | None = None


# ---------- Product Report ----------


class ProductReportCreate(BaseModel):
    review_id: int | None = None  # set when reporting a review instead of the listing
    reason: str = Field(..., min_length=3, max_length=255)
    description: str | None = None
    evidence_url: str | None = Field(None, max_length=500)


class ProductReportResponse(ORMModel):
    report_id: int
    product_id: int
    review_id: int | None = None
    reporter_id: int
    reason: str
    description: str | None = None
    evidence_url: str | None = None
    status: int
    handled_by: int | None = None
    created_at: UTCDateTime
    resolved_at: UTCDateTime | None = None
    reporter: UserResponse | None = None
    product: ProductResponse | None = None
    review: ProductReviewResponse | None = None


class ProductDetailResponse(ProductResponse):
    seller: UserResponse | None = None
    reviews: list[ProductReviewResponse] = []

    @field_validator("reviews", mode="before")
    @classmethod
    def _visible_reviews_newest_first(cls, reviews):
        visible = [r for r in reviews or [] if not getattr(r, "is_deleted", False)]
        return sorted(visible, key=lambda r: (r.created_at, r.review_id), reverse=True)

    @model_validator(mode="after")
    def _tag_seller_replies(self):
        for rev in self.reviews:
            for rep in rev.replies:
                rep.is_seller = rep.sender_id == self.seller_id
        return self


class PaginatedProductResponse(BaseModel):
    items: list[ProductResponse] = []
    total: int
    page: int
    page_size: int
    total_pages: int
    category_counts: dict[int, int] = {}


# ---------- Search Autocomplete & Zero-Result Recovery ----------


class AutocompleteSuggestion(BaseModel):
    product_id: int
    title: str
    slug: str | None = None
    price: Decimal
    thumbnail_url: str | None = None
    category_name: str | None = None


class ZeroResultRecoveryResponse(BaseModel):
    query: str
    popular_queries: list[str] = []
    suggested_products: list[ProductResponse] = []


# ---------- Product Q&A ----------


class ProductQuestionCreate(BaseModel):
    question_text: str = Field(..., min_length=3, max_length=1000)


class ProductQuestionAnswer(BaseModel):
    answer_text: str = Field(..., min_length=2, max_length=1500)


class ProductQuestionResponse(ORMModel):
    question_id: int
    product_id: int
    asker_id: int
    asker_name: str | None = None
    question_text: str
    answer_text: str | None = None
    answered_by: int | None = None
    answerer_name: str | None = None
    answered_at: UTCDateTime | None = None
    created_at: UTCDateTime


# ---------- Wishlist ----------


class WishlistItemResponse(ORMModel):
    wishlist_id: int
    product_id: int
    created_at: UTCDateTime
    product: ProductResponse
