-- chat.sql
CREATE TABLE chat_conversation (
    conversation_id SERIAL PRIMARY KEY,
    buyer_id INT NOT NULL REFERENCES "user"(user_id),
    seller_id INT NOT NULL REFERENCES "user"(user_id),
    product_id INT REFERENCES product(product_id) ON DELETE SET NULL,
    last_message_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (buyer_id <> seller_id)
);

CREATE UNIQUE INDEX uq_chat_conv_buyer_seller_product
    ON chat_conversation(buyer_id, seller_id, COALESCE(product_id, 0));
CREATE INDEX idx_chat_conv_buyer ON chat_conversation(buyer_id, last_message_at DESC);
CREATE INDEX idx_chat_conv_seller ON chat_conversation(seller_id, last_message_at DESC);

CREATE TABLE chat_message (
    message_id SERIAL PRIMARY KEY,
    conversation_id INT NOT NULL REFERENCES chat_conversation(conversation_id) ON DELETE CASCADE,
    sender_id INT NOT NULL REFERENCES "user"(user_id),
    content TEXT NOT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_chat_msg_conv ON chat_message(conversation_id, created_at ASC);
CREATE INDEX idx_chat_msg_unread ON chat_message(conversation_id, sender_id) WHERE is_read = FALSE;
