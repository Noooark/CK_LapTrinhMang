CREATE TABLE IF NOT EXISTS classroom_exam_schedules (
    exam_id INT PRIMARY KEY,
    opens_at_utc DATETIME NOT NULL,
    closes_at_utc DATETIME NOT NULL,
    CONSTRAINT fk_classroom_exam_schedule_exam
        FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS classroom_exam_targets (
    exam_id INT NOT NULL,
    classroom_id INT NOT NULL,
    PRIMARY KEY (exam_id, classroom_id),
    KEY idx_classroom_exam_targets_class (classroom_id, exam_id),
    CONSTRAINT fk_classroom_exam_target_schedule
        FOREIGN KEY (exam_id) REFERENCES classroom_exam_schedules(exam_id) ON DELETE CASCADE,
    CONSTRAINT fk_classroom_exam_target_class
        FOREIGN KEY (classroom_id) REFERENCES classrooms(id) ON DELETE CASCADE
) ENGINE=InnoDB;
