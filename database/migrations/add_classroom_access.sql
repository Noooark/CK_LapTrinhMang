CREATE TABLE IF NOT EXISTS classroom_access (
    classroom_id INT PRIMARY KEY,
    teacher_id INT NOT NULL,
    join_code CHAR(8) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
    UNIQUE KEY uq_classroom_join_code (join_code),
    KEY idx_classroom_teacher (teacher_id),
    CONSTRAINT fk_classroom_access_classroom
        FOREIGN KEY (classroom_id) REFERENCES classrooms(id) ON DELETE CASCADE,
    CONSTRAINT fk_classroom_access_teacher
        FOREIGN KEY (teacher_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Lớp của hai giáo viên có thể trùng tên.
SET @classroom_index_ddl = IF(
    EXISTS (
        SELECT 1 FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = 'classrooms'
            AND index_name = 'uq_classroom_name'
    ),
    'ALTER TABLE classrooms DROP INDEX uq_classroom_name',
    'DO 0'
);
PREPARE classroom_index_stmt FROM @classroom_index_ddl;
EXECUTE classroom_index_stmt;
DEALLOCATE PREPARE classroom_index_stmt;
