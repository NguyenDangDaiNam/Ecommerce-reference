-- product_reports.sql
CREATE TABLE product_report (
    report_id SERIAL PRIMARY KEY,
    product_id INT NOT NULL,
    review_id INT, -- NULL: report about the listing itself; set: report about that review
    reporter_id INT NOT NULL,
    reason VARCHAR(255) NOT NULL,
    description TEXT,
    evidence_url VARCHAR(500),
    -- 0: Pending, 1: Resolved (violation confirmed), 2: Dismissed
    status SMALLINT NOT NULL DEFAULT 0 CHECK (status IN (0, 1, 2)),
    handled_by INT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES product(product_id),
    FOREIGN KEY (review_id) REFERENCES review(review_id),
    FOREIGN KEY (reporter_id) REFERENCES "user"(user_id),
    FOREIGN KEY (handled_by) REFERENCES "user"(user_id)
);

CREATE INDEX idx_product_report_product ON product_report(product_id);
CREATE INDEX idx_product_report_review ON product_report(review_id) WHERE review_id IS NOT NULL;
CREATE INDEX idx_product_report_reporter ON product_report(reporter_id);
CREATE INDEX idx_product_report_status ON product_report(status);
