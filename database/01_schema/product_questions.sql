-- product_questions.sql
CREATE TABLE product_question (
    question_id SERIAL PRIMARY KEY,
    product_id INT NOT NULL,
    asker_id INT NOT NULL,
    question_text TEXT NOT NULL,
    answer_text TEXT,
    answered_by INT,
    answered_at TIMESTAMP,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES product(product_id) ON DELETE CASCADE,
    FOREIGN KEY (asker_id) REFERENCES "user"(user_id),
    FOREIGN KEY (answered_by) REFERENCES "user"(user_id)
);

CREATE INDEX idx_product_question_product ON product_question(product_id) WHERE is_deleted = FALSE;
CREATE INDEX idx_product_question_asker ON product_question(asker_id) WHERE is_deleted = FALSE;
