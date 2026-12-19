-- products.sql
CREATE TABLE product (
    product_id SERIAL PRIMARY KEY,
    seller_id INT NOT NULL,
    category_id INT NOT NULL,
    title VARCHAR(255) NOT NULL,
    slug VARCHAR(280) UNIQUE,
    description TEXT,
    price DECIMAL(18, 2) NOT NULL CHECK (price >= 0),
    quantity INT NOT NULL CHECK (quantity >= 0),
    view_count INT NOT NULL DEFAULT 0,
    avg_rating DECIMAL(3, 2) NOT NULL DEFAULT 0.00,
    review_count INT NOT NULL DEFAULT 0,
    video_url VARCHAR(500),
    status SMALLINT NOT NULL DEFAULT 0 CHECK (status IN (0, 1, 2, 3)), -- 0: Pending, 1: Approved, 2: Rejected, 3: Sold Out
    reject_reason VARCHAR(500),
    approved_by INT,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP,
    sold_at TIMESTAMP,
    weight_grams INTEGER,
    dimensions VARCHAR(50), -- e.g., "10x20x5 cm"
    condition_rating SMALLINT CHECK (condition_rating BETWEEN 1 AND 10), -- 1-10 scale
    warranty_months INTEGER DEFAULT 0,
    transfer_method SMALLINT NOT NULL DEFAULT 1 CHECK (transfer_method IN (1, 2)),
    pickup_province VARCHAR(100),
    boost_type SMALLINT NOT NULL DEFAULT 0 CHECK (boost_type IN (0, 1, 2)),
    boost_expires_at TIMESTAMP,
    boost_fee_paid DECIMAL(18, 2) NOT NULL DEFAULT 0,
    expires_at TIMESTAMP,
    first_moderation_done BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (seller_id) REFERENCES "user"(user_id),
    FOREIGN KEY (category_id) REFERENCES category(category_id),
    FOREIGN KEY (approved_by) REFERENCES "user"(user_id)
);

-- Indexes for performance
CREATE INDEX idx_product_seller ON product(seller_id) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_category ON product(category_id) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_status ON product(status) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_price ON product(price) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_created_at ON product(created_at) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_pickup_province ON product(pickup_province) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_avg_rating ON product(avg_rating DESC) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_title_trgm ON product USING gin (immutable_unaccent(lower(title)) gin_trgm_ops) WHERE is_deleted = FALSE;
