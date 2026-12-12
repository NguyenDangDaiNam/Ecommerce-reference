"""Transaction risk scoring.

An IsolationForest model (trained offline on PaySim-style data, 12 features) is
loaded once from FRAUD_MODEL_DIR. The artifacts are not committed; when they are
missing the service falls back to the hard business rules only, so the shop
still works in dev/CI.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import joblib
import numpy as np

from app.core.config import settings
from app.core.constants import FRAUD_COOLDOWN_SECONDS

logger = logging.getLogger(__name__)

HARD_LIMIT_VND = Decimal("100000000")  # anything above is rejected outright
FRAUD_THRESHOLD = 0.9
SUSPICIOUS_THRESHOLD = 0.7
N_FEATURES = 12
FALLBACK_SCORE = 0.1


@dataclass(frozen=True)
class RiskResult:
    score: float
    is_suspicious: bool
    is_fraud: bool

    def __getitem__(self, key: str):  # dict-style access kept for older call sites
        return getattr(self, key)


@lru_cache(maxsize=1)
def _load_model():
    model_path = settings.FRAUD_MODEL_DIR / "fraud_model.joblib"
    scaler_path = settings.FRAUD_MODEL_DIR / "scaler.joblib"
    try:
        return joblib.load(model_path), joblib.load(scaler_path)
    except (OSError, ValueError) as exc:
        logger.warning("Fraud model unavailable, using rule-based scoring only: %s", exc)
        return None


def _model_score(amount: float, balance: float) -> float:
    loaded = _load_model()
    if loaded is None:
        return FALLBACK_SCORE
    model, scaler = loaded

    # The model was trained on 12 features; only these three are known at checkout time.
    features = np.array([[amount, balance, balance - amount] + [0.0] * (N_FEATURES - 3)])
    try:
        raw = model.decision_function(scaler.transform(features))[0]
    except ValueError:
        logger.exception("Fraud model rejected the feature vector")
        return FALLBACK_SCORE

    # decision_function is positive for inliers and negative for anomalies.
    return round(float(min(FRAUD_THRESHOLD, max(0.0, -raw * 5))), 4)


def score_transaction(amount: Decimal | float, balance: Decimal | float | None) -> RiskResult:
    amount_d = Decimal(str(amount))
    if amount_d > HARD_LIMIT_VND:
        return RiskResult(score=1.0, is_suspicious=True, is_fraud=True)

    score = _model_score(float(amount_d), float(balance or 0))
    return RiskResult(score=score, is_suspicious=score > SUSPICIOUS_THRESHOLD, is_fraud=score > FRAUD_THRESHOLD)


# ---------- Server-side fraud cooldown challenge (replaces client-controlled bypass_fraud) ----------

_CONSUMED_NONCES: dict[str, float] = {}
CHALLENGE_TTL_SECONDS = 300


def _sign_payload(payload_b64: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()


def _prune_consumed_nonces(now: float) -> None:
    expired = [nonce for nonce, exp in _CONSUMED_NONCES.items() if exp < now]
    for nonce in expired:
        _CONSUMED_NONCES.pop(nonce, None)


def issue_fraud_challenge(
    user_id: int, amount: Decimal, cooldown_seconds: int = FRAUD_COOLDOWN_SECONDS
) -> tuple[str, int]:
    """Issue a server-signed cooldown token bound to (user_id, amount, unlock_at)."""
    now = int(time.time())
    payload = {
        "uid": user_id,
        "amt": str(amount.quantize(Decimal("0.01"))),
        "unlock_at": now + cooldown_seconds,
        "exp": now + cooldown_seconds + CHALLENGE_TTL_SECONDS,
        "nonce": secrets.token_hex(8),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw).decode("ascii")
    sig = _sign_payload(payload_b64)
    return f"{payload_b64}.{sig}", cooldown_seconds


def verify_fraud_challenge(token: str | None, user_id: int, amount: Decimal) -> tuple[bool, int, str]:
    """Verify a server-issued fraud challenge token.

    Returns `(is_valid, retry_after_seconds, reason)`.
    """
    if not token or "." not in token:
        return False, FRAUD_COOLDOWN_SECONDS, "missing"

    payload_b64, sig = token.rsplit(".", 1)
    if not hmac.compare_digest(sig, _sign_payload(payload_b64)):
        return False, FRAUD_COOLDOWN_SECONDS, "invalid_signature"

    try:
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8"))
    except Exception:
        return False, FRAUD_COOLDOWN_SECONDS, "malformed"

    now = time.time()
    _prune_consumed_nonces(now)

    if payload.get("uid") != user_id:
        return False, FRAUD_COOLDOWN_SECONDS, "user_mismatch"
    if payload.get("amt") != str(amount.quantize(Decimal("0.01"))):
        return False, FRAUD_COOLDOWN_SECONDS, "amount_mismatch"
    if now > float(payload.get("exp", 0)):
        return False, FRAUD_COOLDOWN_SECONDS, "expired"

    nonce = payload.get("nonce", "")
    if not nonce or nonce in _CONSUMED_NONCES:
        return False, FRAUD_COOLDOWN_SECONDS, "already_used"

    remaining = int(float(payload.get("unlock_at", 0)) - now)
    if remaining > 0:
        return False, remaining, "cooldown_active"

    _CONSUMED_NONCES[nonce] = float(payload["exp"])
    return True, 0, "ok"
