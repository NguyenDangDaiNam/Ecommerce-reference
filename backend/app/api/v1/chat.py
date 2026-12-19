from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import any_user, get_db
from app.models import ChatConversation, ChatMessage, Product, User

router = APIRouter(prefix="/chat", tags=["chat"])

ONLINE_THRESHOLD_SECONDS = 180  # < 3 phút coi là Đang hoạt động


def _naive_utcnow() -> datetime:
    return datetime.utcnow()


def _format_activity(last_active: datetime | None, now: datetime) -> tuple[bool, str]:
    if last_active is None:
        return False, "Ngoại tuyến"
    if last_active.tzinfo is not None:
        last_active = last_active.replace(tzinfo=None)
    diff_sec = max(0, int((now - last_active).total_seconds()))
    if diff_sec < ONLINE_THRESHOLD_SECONDS:
        return True, "Đang hoạt động"
    diff_min = diff_sec // 60
    if diff_min < 60:
        return False, f"Hoạt động {diff_min} phút trước"
    diff_hour = diff_min // 60
    if diff_hour < 24:
        return False, f"Hoạt động {diff_hour} giờ trước"
    diff_day = diff_hour // 24
    if diff_day < 30:
        return False, f"Hoạt động {diff_day} ngày trước"
    return False, "Ngoại tuyến"


def _is_pro_active(user: User, now: datetime) -> bool:
    if not user.is_pro_store:
        return False
    exp = user.store_expires_at
    if exp is not None and exp.tzinfo is not None:
        exp = exp.replace(tzinfo=None)
    return exp is None or exp > now


def _product_summary(product: Product | None) -> dict | None:
    if product is None:
        return None
    imgs = list(product.product_images or [])
    primary = next((i for i in imgs if i.is_primary), imgs[0] if imgs else None)
    return {
        "product_id": product.product_id,
        "title": product.title,
        "slug": product.slug,
        "price": float(product.price or 0),
        "thumbnail_url": primary.image_url if primary else None,
        "transfer_method": product.transfer_method,
        "pickup_province": product.pickup_province,
        "quantity": product.quantity,
    }


def _touch_user_active(db: Session, user_id: int, now: datetime) -> None:
    db.query(User).filter(User.user_id == user_id).update({"last_active_at": now})


def _serialize_conversation(
    conv: ChatConversation,
    current_user_id: int,
    now: datetime,
    last_msg: ChatMessage | None = None,
    unread_count: int = 0,
) -> dict:
    is_buyer = conv.buyer_id == current_user_id
    partner = conv.seller if is_buyer else conv.buyer
    is_pro = _is_pro_active(partner, now) if partner else False
    display_name = (
        partner.store_name
        if (partner and is_pro and partner.store_name)
        else (partner.full_name or partner.username if partner else "Người dùng")
    )
    is_online, activity_text = _format_activity(partner.last_active_at if partner else None, now)
    return {
        "conversation_id": conv.conversation_id,
        "buyer_id": conv.buyer_id,
        "seller_id": conv.seller_id,
        "my_role": "buyer" if is_buyer else "seller",
        "partner": {
            "user_id": partner.user_id if partner else None,
            "display_name": display_name,
            "is_pro_store": is_pro,
            "last_active_at": partner.last_active_at.isoformat() + "Z" if (partner and partner.last_active_at) else None,
            "is_online": is_online,
            "activity_text": activity_text,
        },
        "product": _product_summary(conv.product),
        "last_message": last_msg.content if last_msg else None,
        "last_message_sender_id": last_msg.sender_id if last_msg else None,
        "last_message_at": (conv.last_message_at.isoformat() + "Z") if conv.last_message_at else None,
        "unread_count": int(unread_count),
    }


def _serialize_message(msg: ChatMessage) -> dict:
    return {
        "message_id": msg.message_id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "content": msg.content,
        "is_read": bool(msg.is_read),
        "created_at": (msg.created_at.isoformat() + "Z") if msg.created_at else None,
    }


def _count_total_unread(db: Session, user_id: int) -> int:
    return int(
        db.query(func.count(ChatMessage.message_id))
        .join(ChatConversation, ChatMessage.conversation_id == ChatConversation.conversation_id)
        .filter(
            or_(ChatConversation.buyer_id == user_id, ChatConversation.seller_id == user_id),
            ChatMessage.sender_id != user_id,
            ChatMessage.is_read == False,
        )
        .scalar()
        or 0
    )


# ---------- Schemas ----------


class StartConversationRequest(BaseModel):
    seller_id: int
    product_id: int | None = None


class SendMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)


# ---------- Endpoints ----------


@router.post("/heartbeat")
def chat_heartbeat(
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    now = _naive_utcnow()
    _touch_user_active(db, current_user.user_id, now)
    db.commit()
    return {"unread_count": _count_total_unread(db, current_user.user_id)}


@router.get("/unread-count")
def get_unread_count(
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    return {"unread_count": _count_total_unread(db, current_user.user_id)}


@router.post("/conversations/start")
def start_or_get_conversation(
    body: StartConversationRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    if body.seller_id == current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bạn không thể tự nhắn tin cho chính mình.",
        )

    seller = db.query(User).filter(User.user_id == body.seller_id, User.is_deleted == False).first()
    if not seller:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy người bán.")

    if body.product_id is not None:
        prod = db.query(Product).filter(Product.product_id == body.product_id, Product.is_deleted == False).first()
        if not prod:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy sản phẩm.")

    now = _naive_utcnow()
    _touch_user_active(db, current_user.user_id, now)

    q = (
        db.query(ChatConversation)
        .options(
            joinedload(ChatConversation.buyer),
            joinedload(ChatConversation.seller),
            joinedload(ChatConversation.product).joinedload(Product.product_images),
        )
        .filter(
            ChatConversation.buyer_id == current_user.user_id,
            ChatConversation.seller_id == body.seller_id,
        )
    )
    if body.product_id is not None:
        q = q.filter(ChatConversation.product_id == body.product_id)
    else:
        q = q.filter(ChatConversation.product_id.is_(None))

    conv = q.first()
    if not conv:
        conv = ChatConversation(
            buyer_id=current_user.user_id,
            seller_id=body.seller_id,
            product_id=body.product_id,
            last_message_at=now,
        )
        db.add(conv)
        db.commit()
        conv = (
            db.query(ChatConversation)
            .options(
                joinedload(ChatConversation.buyer),
                joinedload(ChatConversation.seller),
                joinedload(ChatConversation.product).joinedload(Product.product_images),
            )
            .filter(ChatConversation.conversation_id == conv.conversation_id)
            .first()
        )
    else:
        db.commit()

    last_msg = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.conversation_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.message_id.desc())
        .first()
    )
    return _serialize_conversation(conv, current_user.user_id, now, last_msg=last_msg, unread_count=0)


@router.get("/conversations")
def list_conversations(
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    now = _naive_utcnow()
    _touch_user_active(db, current_user.user_id, now)
    db.commit()

    convs = (
        db.query(ChatConversation)
        .options(
            joinedload(ChatConversation.buyer),
            joinedload(ChatConversation.seller),
            joinedload(ChatConversation.product).joinedload(Product.product_images),
        )
        .filter(
            or_(
                ChatConversation.buyer_id == current_user.user_id,
                ChatConversation.seller_id == current_user.user_id,
            )
        )
        .order_by(ChatConversation.last_message_at.desc(), ChatConversation.conversation_id.desc())
        .all()
    )

    result = []
    for conv in convs:
        last_msg = (
            db.query(ChatMessage)
            .filter(ChatMessage.conversation_id == conv.conversation_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.message_id.desc())
            .first()
        )
        unread = (
            db.query(func.count(ChatMessage.message_id))
            .filter(
                ChatMessage.conversation_id == conv.conversation_id,
                ChatMessage.sender_id != current_user.user_id,
                ChatMessage.is_read == False,
            )
            .scalar()
            or 0
        )
        result.append(_serialize_conversation(conv, current_user.user_id, now, last_msg=last_msg, unread_count=unread))
    return result


@router.get("/conversations/{conversation_id}/messages")
def get_conversation_messages(
    conversation_id: int,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    now = _naive_utcnow()
    conv = (
        db.query(ChatConversation)
        .options(
            joinedload(ChatConversation.buyer),
            joinedload(ChatConversation.seller),
            joinedload(ChatConversation.product).joinedload(Product.product_images),
        )
        .filter(ChatConversation.conversation_id == conversation_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cuộc trò chuyện.")
    if current_user.user_id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền xem cuộc trò chuyện này.")

    # Mark incoming messages as read & touch user active
    (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.sender_id != current_user.user_id,
            ChatMessage.is_read == False,
        )
        .update({"is_read": True})
    )
    _touch_user_active(db, current_user.user_id, now)
    db.commit()

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conversation_id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.message_id.asc())
        .limit(200)
        .all()
    )
    last_msg = messages[-1] if messages else None
    return {
        "conversation": _serialize_conversation(conv, current_user.user_id, now, last_msg=last_msg, unread_count=0),
        "messages": [_serialize_message(m) for m in messages],
    }


@router.post("/conversations/{conversation_id}/messages")
def send_message(
    conversation_id: int,
    body: SendMessageRequest,
    current_user: User = Depends(any_user),
    db: Session = Depends(get_db),
):
    text = body.content.strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nội dung tin nhắn không được để trống.")

    conv = db.query(ChatConversation).filter(ChatConversation.conversation_id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy cuộc trò chuyện.")
    if current_user.user_id not in (conv.buyer_id, conv.seller_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền gửi tin nhắn trong cuộc trò chuyện này.")

    now = _naive_utcnow()
    msg = ChatMessage(
        conversation_id=conversation_id,
        sender_id=current_user.user_id,
        content=text,
        is_read=False,
        created_at=now,
    )
    conv.last_message_at = now
    _touch_user_active(db, current_user.user_id, now)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return _serialize_message(msg)
