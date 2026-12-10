-- disputes.sql
CREATE TABLE dispute (
    dispute_id SERIAL PRIMARY KEY,
    order_id INT NOT NULL,
    buyer_id INT NOT NULL,
    reason VARCHAR(255) NOT NULL,
    description TEXT,
    evidence_urls JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- 0: Pending, 1: Refund_Approved, 2: Rejected_Release
    status SMALLINT NOT NULL DEFAULT 0 CHECK (status IN (0, 1, 2)),
    resolved_by INT,
    resolution_note TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    FOREIGN KEY (order_id) REFERENCES "order"(order_id) ON DELETE CASCADE,
    FOREIGN KEY (buyer_id) REFERENCES "user"(user_id),
    FOREIGN KEY (resolved_by) REFERENCES "user"(user_id)
);

CREATE INDEX idx_dispute_order ON dispute(order_id);
CREATE INDEX idx_dispute_buyer ON dispute(buyer_id);
CREATE INDEX idx_dispute_status ON dispute(status);
