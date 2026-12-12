from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel, UTCDateTime


class ProductApprovalRequest(BaseModel):
    product_id: int | None = None
    status: int = Field(..., ge=0, le=2)  # 0: pending, 1: approved, 2: rejected
    reason: str | None = Field(None, max_length=500)


class UserBanRequest(BaseModel):
    user_id: int | None = None
    reason: str = Field(..., max_length=500)


class UserLockRequest(BaseModel):
    action: str = Field(..., pattern="^(lock|unlock)$")
    reason: str = Field(..., max_length=500)


class ViolationLogResponse(ORMModel):
    log_id: int
    user_id: int
    username: str | None = None
    actor_id: int | None = None
    actor_username: str | None = None
    reason: str
    action_taken: str
    created_at: UTCDateTime


class SystemFeedbackCreate(BaseModel):
    guest_email: EmailStr | None = None
    subject: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)


class ContactMessageCreate(BaseModel):
    """Public contact form. Stored as feedback and relayed to Google Apps Script."""

    full_name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    phone: str | None = Field(None, max_length=20)
    subject: str | None = Field(None, max_length=200)
    message: str = Field(..., min_length=1, max_length=5000)


class SystemFeedbackResponse(ORMModel):
    feedback_id: int
    user_id: int | None = None
    guest_email: str | None = None
    subject: str
    content: str
    status: int
    created_at: UTCDateTime


class AdminDashboardStats(BaseModel):
    total_users: int  # active, non-deleted accounts
    locked_users: int
    total_orders: int  # every order that was not cancelled
    pending_products: int
    pending_reports: int
    pending_disputes: int = 0
    total_revenue: Decimal  # GMV of delivered/completed orders (kept for backward compatibility)
    gmv: Decimal  # same value, explicit name
    platform_revenue: Decimal  # platform fees collected on delivered/completed orders


class ModeratorStats(BaseModel):
    pending_products: int
    pending_reports: int
    pending_disputes: int = 0
    manageable_users: int
    locked_users: int

    @property
    def total_tasks(self) -> int:
        return self.pending_products + self.pending_reports + self.pending_disputes


class RevenuePoint(BaseModel):
    label: str
    gmv: Decimal
    revenue: Decimal  # seller payout for seller charts, platform fee for admin charts
    orders: int


class SearchQueryStat(BaseModel):
    query_text: str
    search_count: int
    avg_results: float
    last_searched_at: UTCDateTime | None = None


class SearchAnalyticsResponse(BaseModel):
    total_searches: int
    zero_result_searches: int
    zero_result_rate: float
    top_queries: list[SearchQueryStat] = []
    zero_result_queries: list[SearchQueryStat] = []
