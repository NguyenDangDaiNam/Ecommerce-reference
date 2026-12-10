-- orders.sql
CREATE TABLE "order" (
    order_id SERIAL PRIMARY KEY,
    buyer_id INT NOT NULL,
    seller_id INT NOT NULL,
    checkout_group_id UUID,
    contact_id INT,
    payment_method_id INT NOT NULL,
    voucher_id INT,
    order_date TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount DECIMAL(18, 2) NOT NULL,
    shipping_fee DECIMAL(18, 2) DEFAULT 0,
    discount_amount DECIMAL(18, 2) DEFAULT 0,
    final_amount DECIMAL(18, 2) NOT NULL, -- total_amount - discount_amount + shipping_fee
    platform_fee DECIMAL(18, 2) NOT NULL DEFAULT 0 CHECK (platform_fee >= 0),
    seller_payout DECIMAL(18, 2) NOT NULL DEFAULT 0 CHECK (seller_payout >= 0),
    -- 0: Pending, 1: Confirmed, 2: Shipping, 3: Delivered, 4: Cancelled, 5: Completed, 6: Disputed, 7: Refunded
    order_status SMALLINT NOT NULL DEFAULT 0 CHECK (order_status IN (0, 1, 2, 3, 4, 5, 6, 7)),
    -- 0: Unpaid, 1: Paid_Escrow_Held, 2: Released_To_Seller, 3: Refunded
    payment_status SMALLINT NOT NULL DEFAULT 0 CHECK (payment_status IN (0, 1, 2, 3)),
    receiver_name VARCHAR(100) NOT NULL,
    receiver_phone VARCHAR(20) NOT NULL,
    shipping_province VARCHAR(100),
    shipping_address TEXT,
    tracking_number VARCHAR(100),
    notes TEXT,
    payment_expires_at TIMESTAMP,
    delivered_at TIMESTAMP,
    completed_at TIMESTAMP,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (buyer_id <> seller_id),
    FOREIGN KEY (buyer_id) REFERENCES "user"(user_id),
    FOREIGN KEY (seller_id) REFERENCES "user"(user_id),
    FOREIGN KEY (contact_id) REFERENCES contact_info(contact_id),
    FOREIGN KEY (payment_method_id) REFERENCES payment_method(payment_method_id),
    FOREIGN KEY (voucher_id) REFERENCES voucher(voucher_id)
);

-- Indexes for performance
CREATE INDEX idx_order_buyer ON "order"(buyer_id) WHERE is_deleted = FALSE;
CREATE INDEX idx_order_seller ON "order"(seller_id) WHERE is_deleted = FALSE;
CREATE INDEX idx_order_checkout_group ON "order"(checkout_group_id) WHERE checkout_group_id IS NOT NULL;
CREATE INDEX idx_order_status ON "order"(order_status) WHERE is_deleted = FALSE;
CREATE INDEX idx_order_payment_status ON "order"(payment_status) WHERE is_deleted = FALSE;
CREATE INDEX idx_order_date ON "order"(order_date) WHERE is_deleted = FALSE;
CREATE INDEX idx_order_payment_expires ON "order"(payment_expires_at) WHERE order_status = 0 AND payment_expires_at IS NOT NULL;
