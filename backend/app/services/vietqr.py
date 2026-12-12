"""VietQR (NAPAS 247) QR builder and HMAC-SHA256 webhook signature helpers."""

import hashlib
import hmac
from decimal import Decimal
from urllib.parse import quote_plus

from app.core.config import settings


def build_transfer_memo(order_id: int) -> str:
    """Deterministic transfer description matched by bank webhooks and Admin reconciliation."""
    return f"OLDSHOP ORD{order_id}"


def build_vietqr_image_url(amount: Decimal, memo: str) -> str:
    """Generate a standard VietQR compact2 image URL using configured bank details."""
    amount_int = max(0, int(round(Decimal(str(amount)))))
    return (
        f"https://img.vietqr.io/image/{settings.VIETQR_BANK_BIN}-{settings.VIETQR_ACCOUNT_NO}-compact2.png"
        f"?amount={amount_int}&addInfo={quote_plus(memo)}&accountName={quote_plus(settings.VIETQR_ACCOUNT_NAME)}"
    )


def _webhook_secret() -> bytes:
    secret = settings.VIETQR_WEBHOOK_SECRET or settings.SECRET_KEY
    return secret.encode("utf-8")


def sign_webhook_payload(payload_bytes: bytes) -> str:
    """Compute hex-encoded HMAC-SHA256 signature for raw webhook JSON bytes."""
    return hmac.new(_webhook_secret(), payload_bytes, hashlib.sha256).hexdigest()


def verify_webhook_signature(payload_bytes: bytes, signature: str | None) -> bool:
    """Constant-time verification of X-VietQR-Signature header."""
    if not signature:
        return False
    expected = sign_webhook_payload(payload_bytes)
    provided = signature.strip().lower()
    if provided.startswith("sha256="):
        provided = provided[7:]
    return hmac.compare_digest(expected, provided)
