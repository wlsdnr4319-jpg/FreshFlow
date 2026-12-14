ALTER TABLE produce_dev.setting
  ADD COLUMN safety_rate DECIMAL(5,4) NOT NULL DEFAULT 0.0500 AFTER min_margin;

CREATE TABLE produce_dev.auth_session (
  session_id BINARY(16) NOT NULL PRIMARY KEY,
  account_id VARCHAR(10) NOT NULL,
  created_at DATETIME(6) NOT NULL,
  absolute_expires_at DATETIME(6) NOT NULL,
  last_refreshed_at DATETIME(6) NULL,
  revoked_at DATETIME(6) NULL,
  revocation_reason VARCHAR(24) NULL,
  INDEX idx_auth_session_account_revoked (account_id, revoked_at),
  INDEX idx_auth_session_absolute_expires (absolute_expires_at),
  FOREIGN KEY (account_id) REFERENCES produce_dev.account (account_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE produce_dev.refresh_token (
  token_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  session_id BINARY(16) NOT NULL,
  generation INT UNSIGNED NOT NULL,
  token_hash BINARY(32) NOT NULL,
  issued_at DATETIME(6) NOT NULL,
  expires_at DATETIME(6) NOT NULL,
  used_at DATETIME(6) NULL,
  UNIQUE KEY uq_refresh_token_hash (token_hash),
  UNIQUE KEY uq_refresh_token_session_generation (session_id, generation),
  FOREIGN KEY (session_id) REFERENCES produce_dev.auth_session (session_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

ALTER TABLE produce_dev.setting DROP COLUMN lead_days;

