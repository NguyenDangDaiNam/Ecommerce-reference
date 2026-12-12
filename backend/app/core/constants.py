"""Domain enums. They are IntEnums so they compare equal to the raw SMALLINT values in the DB."""

from decimal import Decimal
from enum import IntEnum


class RoleId(IntEnum):
    ADMIN = 1
    MODERATOR = 2
    USER = 3


class ProductStatus(IntEnum):
    PENDING = 0
    APPROVED = 1
    REJECTED = 2
    SOLD_OUT = 3


class OrderStatus(IntEnum):
    PENDING = 0
    CONFIRMED = 1
    SHIPPING = 2
    DELIVERED = 3
    CANCELLED = 4
    COMPLETED = 5
    DISPUTED = 6
    REFUNDED = 7


class PaymentStatus(IntEnum):
    UNPAID = 0
    PAID_ESCROW_HELD = 1
    RELEASED_TO_SELLER = 2
    REFUNDED = 3


class TransactionType(IntEnum):
    PAYMENT = 0
    ESCROW_RELEASE = 1
    REFUND = 2
    COMMISSION = 3


class TransactionStatus(IntEnum):
    PENDING = 0
    SUCCESS = 1
    FLAGGED = 2
    FAILED = 3


class DisputeStatus(IntEnum):
    PENDING = 0
    REFUND_APPROVED = 1
    REJECTED_RELEASE = 2


class ReportStatus(IntEnum):
    PENDING = 0
    RESOLVED = 1
    DISMISSED = 2


class DiscountType(IntEnum):
    FIXED = 0
    PERCENTAGE = 1


class PaymentMethodId(IntEnum):
    """Matches the insert order in database/03_seeds/payment_method/seed.sql."""

    COD = 1
    MOMO = 2
    VNPAY = 3
    PAYPAL = 4
    BANK_TRANSFER = 5


PLATFORM_FEE_RATE = Decimal("0.05")
PAYMENT_TIMEOUT_MINUTES = 15

DEFAULT_TRUST_SCORE = Decimal("100.0")
MIN_COD_TRUST_SCORE = Decimal("50.0")
TRUST_REWARD_ORDER_COMPLETED = Decimal("2.0")
TRUST_PENALTY_PRODUCT_REMOVAL = Decimal("10.0")
TRUST_PENALTY_REVIEW_REMOVAL = Decimal("5.0")
TRUST_PENALTY_DISPUTE_REFUND = Decimal("15.0")
FRAUD_COOLDOWN_SECONDS = 60

# Legacy constant kept only for backward compatibility if referenced
REPORT_RATING = 0
