from datetime import datetime

from sqlalchemy import DECIMAL, Boolean, Column, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base


class SystemLog(Base):
    """Audit log, written by the DB functions in database/02_functions/system."""

    __tablename__ = "system_log"

    log_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("user.user_id"))
    action = Column(String(100), nullable=False)
    resource_type = Column(String(50))
    resource_id = Column(Integer)
    details = Column(Text)
    ip_address = Column(String(45))
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("idx_system_log_user", "user_id"),
        Index("idx_system_log_action", "action"),
        Index("idx_system_log_created_at", "created_at"),
    )


class ViolationLog(Base):
    __tablename__ = "violation_log"

    log_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("user.user_id"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("user.user_id"), nullable=True)  # staff who acted; NULL: system
    reason = Column(String(500), nullable=False)
    action_taken = Column(String(50), nullable=False)  # BAN, DEACTIVATE, PRODUCT_REMOVAL...
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", foreign_keys=[user_id])
    actor = relationship("User", foreign_keys=[actor_id])

    __table_args__ = (
        Index("idx_violation_log_user", "user_id"),
        Index("idx_violation_log_created_at", "created_at"),
    )


class SystemFeedback(Base):
    """Feedback and contact-form messages from users or guests."""

    __tablename__ = "system_feedback"

    feedback_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("user.user_id"), nullable=True, index=True)
    guest_email = Column(String(255), nullable=True)
    subject = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    status = Column(SmallInteger, default=0)  # 0: pending, 1: reviewed, 2: resolved
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User", back_populates="feedbacks")

    __table_args__ = (
        Index("idx_system_feedback_user", "user_id"),
        Index("idx_system_feedback_status", "status"),
        Index("idx_system_feedback_created_at", "created_at"),
    )


class SearchLog(Base):
    __tablename__ = "search_log"

    search_log_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("user.user_id"), nullable=True)
    query_text = Column(String(255), nullable=False)
    result_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class WalletTransaction(Base):
    __tablename__ = "wallet_transaction"

    wallet_tx_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("user.user_id"), nullable=False, index=True)
    tx_type = Column(String(32), nullable=False, index=True)  # TOPUP, BOOST, STORE_PRO, REFUND_MOD_REJECT
    amount = Column(DECIMAL(18, 2), nullable=False)
    vat_amount = Column(DECIMAL(18, 2), default=0, nullable=False)
    balance_before = Column(DECIMAL(18, 2), default=0, nullable=False)
    balance_after = Column(DECIMAL(18, 2), default=0, nullable=False)
    status = Column(SmallInteger, default=1, nullable=False)  # 0: Pending, 1: Completed
    reference_code = Column(String(80), unique=True, nullable=True)
    description = Column(String(255), nullable=True)
    product_id = Column(Integer, ForeignKey("product.product_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")
    product = relationship("Product")


class ChatConversation(Base):
    __tablename__ = "chat_conversation"

    conversation_id = Column(Integer, primary_key=True, index=True)
    buyer_id = Column(Integer, ForeignKey("user.user_id"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("user.user_id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("product.product_id", ondelete="SET NULL"), nullable=True)
    last_message_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    buyer = relationship("User", foreign_keys=[buyer_id])
    seller = relationship("User", foreign_keys=[seller_id])
    product = relationship("Product")
    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_message"

    message_id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("chat_conversation.conversation_id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = Column(Integer, ForeignKey("user.user_id"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    conversation = relationship("ChatConversation", back_populates="messages")
    sender = relationship("User", foreign_keys=[sender_id])
