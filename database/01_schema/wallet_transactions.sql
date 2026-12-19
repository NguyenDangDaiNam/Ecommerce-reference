-- wallet_transactions.sql
CREATE TABLE wallet_transaction (
    wallet_tx_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES "user"(user_id),
    tx_type VARCHAR(32) NOT NULL CHECK (tx_type IN ('TOPUP', 'BOOST', 'STORE_PRO', 'REFUND_MOD_REJECT')),
    amount DECIMAL(18, 2) NOT NULL CHECK (amount >= 0),
    vat_amount DECIMAL(18, 2) NOT NULL DEFAULT 0,
    balance_before DECIMAL(18, 2) NOT NULL DEFAULT 0,
    balance_after DECIMAL(18, 2) NOT NULL DEFAULT 0,
    status SMALLINT NOT NULL DEFAULT 1 CHECK (status IN (0, 1)), -- 0: Pending, 1: Completed
    reference_code VARCHAR(80) UNIQUE,
    description VARCHAR(255),
    product_id INT REFERENCES product(product_id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_wallet_tx_user ON wallet_transaction(user_id, created_at DESC);
CREATE INDEX idx_wallet_tx_type ON wallet_transaction(tx_type);
