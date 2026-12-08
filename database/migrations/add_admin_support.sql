CREATE TABLE IF NOT EXISTS support_reports (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    reporter_id INT NOT NULL,
    reporter_role ENUM('STUDENT', 'TEACHER') NOT NULL,
    exam_id INT NULL,
    classroom_id INT NULL,
    request_key CHAR(36) CHARACTER SET ascii NOT NULL,
    title VARCHAR(120) NOT NULL,
    description TEXT NOT NULL,
    status ENUM('OPEN', 'IN_PROGRESS', 'RESOLVED') NOT NULL DEFAULT 'OPEN',
    response TEXT NULL,
    responder_id INT NULL,
    created_at_utc DATETIME(6) NOT NULL,
    updated_at_utc DATETIME(6) NOT NULL,
    CONSTRAINT fk_support_reporter FOREIGN KEY (reporter_id) REFERENCES users(id),
    CONSTRAINT fk_support_responder FOREIGN KEY (responder_id) REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT fk_support_exam FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE SET NULL,
    CONSTRAINT fk_support_classroom FOREIGN KEY (classroom_id) REFERENCES classrooms(id) ON DELETE SET NULL,
    UNIQUE KEY uq_support_report_request (reporter_id, request_key),
    KEY idx_support_report_status (status, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS exam_submission_failures (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    exam_id INT NULL,
    occurred_at_utc DATETIME(6) NOT NULL,
    KEY idx_submission_failure_time (occurred_at_utc),
    KEY idx_submission_failure_context (student_id, exam_id)
) ENGINE=InnoDB;
