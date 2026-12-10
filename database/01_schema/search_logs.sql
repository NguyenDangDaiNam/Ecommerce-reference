-- search_logs.sql
CREATE TABLE search_log (
    search_log_id SERIAL PRIMARY KEY,
    user_id INT,
    query_text VARCHAR(255) NOT NULL,
    result_count INT NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES "user"(user_id) ON DELETE SET NULL
);

CREATE INDEX idx_search_log_created_at ON search_log(created_at);
CREATE INDEX idx_search_log_result_count ON search_log(result_count);
