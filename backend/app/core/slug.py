import re
import unicodedata
import uuid

from sqlalchemy.orm import Session


def slugify(text: str) -> str:
    """Convert Vietnamese or Latin text into an ASCII URL slug."""
    text = text.replace("đ", "d").replace("Đ", "d")
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug or f"item-{uuid.uuid4().hex[:6]}"


def generate_unique_slug(db: Session, model: type, title: str, max_len: int = 250) -> str:
    """Generate a unique slug for a SQLAlchemy model having a `.slug` column."""
    base = slugify(title)[:max_len]
    candidate = base
    suffix = 1
    while db.query(model).filter(model.slug == candidate).first() is not None:
        tail = f"-{suffix}"
        candidate = f"{base[: max_len - len(tail)]}{tail}"
        suffix += 1
    return candidate
