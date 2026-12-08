CREATE TABLE IF NOT EXISTS server_journal_events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    occurred_at_utc DATETIME(6) NOT NULL,
    event_type VARCHAR(24) NOT NULL,
    username VARCHAR(50) NULL,
    role VARCHAR(12) NULL,
    address VARCHAR(64) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS server_account_connections (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    run_id CHAR(32) CHARACTER SET ascii NOT NULL,
    username VARCHAR(50) NOT NULL,
    role VARCHAR(12) NOT NULL,
    address VARCHAR(64) NOT NULL,
    entered_at_utc DATETIME(6) NOT NULL,
    exited_at_utc DATETIME(6) NULL,
    exit_reason VARCHAR(24) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
