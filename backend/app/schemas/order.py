from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.catalog import ProductResponse
from app.schemas.common import ORMModel, UTCDateTime
from app.schemas.user import UserResponse

# ---------- Payment method / address book ----------


class PaymentMethodResponse(ORMModel):
    payment_method_id: int
    method_name: str
    is_online: bool
    is_deleted: bool


class ContactInfoBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    phone_number: str = Field(..., max_length=15)
    address: str = Field(..., max_length=255)
    province: str | None = None
    district: str | None = None
    ward: str | None = None


class ContactInfoCreate(ContactInfoBase):
    is_default: bool = False


class ContactInfoResponse(ContactInfoBase, ORMModel):
    contact_id: int
    user_id: int
    is_default: bool
    is_deleted: bool
    created_at: UTCDateTime


# ---------- Order ----------


class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderBase(BaseModel):
    contact_id: int | None = None
    payment_method_id: int
    voucher_code: str | None = None
    shipping_fee: Decimal = Field(default=Decimal("0"), ge=0)
    receiver_name: str | None = Field(default=None, max_length=100)
    shipping_province: str | None = Field(default=None, max_length=100)
    shipping_address: str | None = None
    phone_number: str | None = None
    notes: str | None = None


class OrderCreate(OrderBase):
    contact_id: int
    order_items: list[OrderItemCreate]

    @field_validator("order_items")
    @classmethod
    def _not_empty(cls, items: list[OrderItemCreate]) -> list[OrderItemCreate]:
        if not items:
            raise ValueError("Order must have at least one item")
        return items


class OrderUpdate(BaseModel):
    order_status: int | None = None
    tracking_number: str | None = None
    notes: str | None = None


class OrderDetailResponse(ORMModel):
    order_detail_id: int
    product_id: int
    quantity: int
    price_at_purchase: Decimal
    subtotal: Decimal
    product: ProductResponse | None = None


class OrderResponse(OrderBase, ORMModel):
    order_id: int
    buyer_id: int
    seller_id: int
    checkout_group_id: UUID | None = None
    order_date: UTCDateTime
    total_amount: Decimal
    discount_amount: Decimal
    final_amount: Decimal
    platform_fee: Decimal = Decimal("0")
    seller_payout: Decimal = Decimal("0")
    order_status: int
    payment_status: int = 0
    receiver_name: str | None = None
    receiver_phone: str | None = None
    shipping_province: str | None = None
    tracking_number: str | None = None
    payment_expires_at: UTCDateTime | None = None
    delivered_at: UTCDateTime | None = None
    completed_at: UTCDateTime | None = None
    is_deleted: bool


class TransactionSummaryResponse(ORMModel):
    transaction_id: int
    transaction_type: int = 0
    amount: Decimal
    transaction_status: int = 0
    reference_number: str | None = None
    paid_at: UTCDateTime | None = None
    created_at: UTCDateTime


class ShippingEstimateRequest(BaseModel):
    contact_id: int | None = None
    shipping_province: str | None = None
    order_items: list[OrderItemCreate]


class SellerShippingBreakdown(BaseModel):
    seller_id: int
    seller_name: str
    subtotal: Decimal
    shipping_fee: Decimal
    weight_grams: int
    is_o2o: bool
    same_province: bool
    label: str


class ShippingEstimateResponse(BaseModel):
    total_shipping_fee: Decimal
    parcels: list[SellerShippingBreakdown] = []


class OrderWithDetailsResponse(OrderResponse):
    order_details: list[OrderDetailResponse] = []
    buyer: UserResponse | None = None
    seller: UserResponse | None = None
    payment_method: PaymentMethodResponse | None = None
    transactions: list[TransactionSummaryResponse] = []
    disputes: list["DisputeResponse"] = []
    related_order_ids: list[int] = []


# ---------- Dispute ----------


class DisputeCreate(BaseModel):
    reason: str = Field(..., min_length=3, max_length=255)
    description: str | None = None
    evidence_urls: list[str] = []


class DisputeResolve(BaseModel):
    status: int = Field(..., ge=1, le=2)  # 1: Refund_Approved, 2: Rejected_Release
    resolution_note: str | None = None


class DisputeResponse(ORMModel):
    dispute_id: int
    order_id: int
    buyer_id: int
    reason: str
    description: str | None = None
    evidence_urls: list[str] = []
    status: int
    resolved_by: int | None = None
    resolution_note: str | None = None
    created_at: UTCDateTime
    resolved_at: UTCDateTime | None = None
    buyer_name: str | None = None
    seller_id: int | None = None
    seller_name: str | None = None
    resolver_name: str | None = None
    order_final_amount: Decimal | None = None
    order_status: int | None = None
    payment_status: int | None = None
    product_titles: list[str] = []


# ---------- VietQR & Reconciliation ----------


class VietQRInfoResponse(BaseModel):
    order_id: int
    related_order_ids: list[int] = []
    bank_bin: str
    bank_name: str
    account_no: str
    account_name: str
    amount: Decimal
    transfer_memo: str
    qr_image_url: str
    order_status: int
    payment_status: int
    payment_expires_at: UTCDateTime | None = None
    is_expired: bool = False
    sandbox_mode: bool = True


class VietQRWebhookPayload(BaseModel):
    idempotency_key: str = Field(..., min_length=3, max_length=100)
    order_id: int
    amount: Decimal = Field(..., gt=0)
    provider_transaction_id: str | None = Field(default=None, max_length=100)
    transfer_memo: str | None = None
    paid_at: str | None = None


class VietQRWebhookResponse(BaseModel):
    status: str
    idempotent: bool = False
    order_ids: list[int] = []
    payment_status: int
    message: str


class ManualReconcileRequest(BaseModel):
    provider_transaction_id: str | None = Field(default=None, max_length=100)
    note: str = Field(..., min_length=3, max_length=500)


class ReconciliationOrderItem(BaseModel):
    order_id: int
    checkout_group_id: UUID | None = None
    buyer_id: int
    buyer_name: str | None = None
    seller_id: int
    seller_name: str | None = None
    payment_method_name: str | None = None
    final_amount: Decimal
    platform_fee: Decimal
    seller_payout: Decimal
    order_status: int
    payment_status: int
    order_date: UTCDateTime
    payment_expires_at: UTCDateTime | None = None
    is_overdue: bool = False
    transfer_memo: str
    latest_transaction_ref: str | None = None
    latest_idempotency_key: str | None = None
    paid_at: UTCDateTime | None = None


class ReconciliationSummary(BaseModel):
    pending_unpaid_count: int
    overdue_count: int
    escrow_held_count: int
    escrow_held_amount: Decimal
    reconciled_transactions_count: int


class ReconciliationDashboardResponse(BaseModel):
    summary: ReconciliationSummary
    orders: list[ReconciliationOrderItem] = []


# ---------- Voucher ----------


class VoucherBase(BaseModel):
    code: str = Field(..., max_length=50)
    description: str | None = None
    discount_type: int = 0  # see DiscountType
    discount_value: Decimal = Field(..., gt=0)
    max_usage: int | None = None
    min_order_amount: Decimal | None = None
    valid_from: UTCDateTime
    valid_to: UTCDateTime


class VoucherCreate(VoucherBase):
    pass


class VoucherUpdate(BaseModel):
    description: str | None = None
    discount_value: Decimal | None = None
    max_usage: int | None = None
    valid_from: UTCDateTime | None = None
    valid_to: UTCDateTime | None = None
    min_order_amount: Decimal | None = None
    is_active: bool | None = None
    is_deleted: bool | None = None


class VoucherResponse(VoucherBase, ORMModel):
    voucher_id: int
    usage_count: int
    is_active: bool
    is_deleted: bool
    created_at: UTCDateTime


class VoucherCheckResponse(BaseModel):
    voucher_id: int
    code: str
    discount_type: int
    discount_value: float
    calculated_discount: float
    description: str | None = None
