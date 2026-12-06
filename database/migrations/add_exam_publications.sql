CREATE TABLE IF NOT EXISTS classroom_exam_publications (
    exam_id INT PRIMARY KEY,
    scores_at_utc DATETIME(6) NULL,
    answers_at_utc DATETIME(6) NULL,
    CONSTRAINT fk_classroom_exam_publication_schedule
        FOREIGN KEY (exam_id) REFERENCES classroom_exam_schedules(exam_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS classroom_exam_explanations (
    exam_id INT NOT NULL,
    question_id INT NOT NULL,
    explanation TEXT NOT NULL,
    PRIMARY KEY (exam_id, question_id),
    CONSTRAINT fk_classroom_exam_explanation_schedule
        FOREIGN KEY (exam_id) REFERENCES classroom_exam_schedules(exam_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS classroom_exam_reviews (
    result_id INT PRIMARY KEY,
    answers_json JSON NOT NULL,
    CONSTRAINT fk_classroom_exam_review_result
        FOREIGN KEY (result_id) REFERENCES exam_results(id) ON DELETE CASCADE
) ENGINE=InnoDB;
