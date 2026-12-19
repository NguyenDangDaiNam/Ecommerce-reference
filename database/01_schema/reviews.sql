-- reviews.sql
CREATE TABLE review (
    review_id SERIAL PRIMARY KEY,
    order_id INT,
    product_id INT NOT NULL,
    buyer_id INT NOT NULL,
    rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    title VARCHAR(255),
    content TEXT,
    is_verified_purchase BOOLEAN NOT NULL DEFAULT FALSE,
    helpful_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (order_id) REFERENCES "order"(order_id),
    FOREIGN KEY (product_id) REFERENCES product(product_id),
    FOREIGN KEY (buyer_id) REFERENCES "user"(user_id)
);

-- Indexes for performance
CREATE INDEX idx_review_product ON review(product_id);
CREATE INDEX idx_review_buyer ON review(buyer_id);
CREATE INDEX idx_review_order ON review(order_id);
CREATE INDEX idx_review_rating ON review(rating);
CREATE UNIQUE INDEX uq_review_order_product_buyer
    ON review(order_id, product_id, buyer_id)
    WHERE order_id IS NOT NULL AND is_deleted = FALSE;

-- Two-way replies between the review's buyer and the product's seller
CREATE TABLE review_reply (
    reply_id SERIAL PRIMARY KEY,
    review_id INT NOT NULL REFERENCES review(review_id) ON DELETE CASCADE,
    sender_id INT NOT NULL REFERENCES "user"(user_id),
    content TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_review_reply_review ON review_reply(review_id, created_at ASC);
