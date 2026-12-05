from server.database import DatabaseConnection


class ClassroomDAO:
    @staticmethod
    def list_classes(user_id, role):
        columns = "c.id, c.name, t.full_name AS teacher_name"
        joins = (
            "FROM classrooms c LEFT JOIN classroom_access a ON a.classroom_id = c.id "
            "LEFT JOIN users t ON t.id = a.teacher_id AND t.role = 'TEACHER' AND t.is_active = TRUE "
        )
        order = "ORDER BY c.name, c.id"
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if role == "STUDENT":
                cursor.execute(
                    f"SELECT {columns} {joins} "
                    "JOIN classroom_students membership ON membership.classroom_id = c.id "
                    f"WHERE membership.student_id = %s {order}", (user_id,),
                )
            elif role == "TEACHER":
                cursor.execute(
                    f"SELECT {columns}, a.join_code, COUNT(u.id) AS student_count {joins} "
                    "LEFT JOIN classroom_students cs ON cs.classroom_id = c.id "
                    "LEFT JOIN users u ON u.id = cs.student_id AND u.role = 'STUDENT' "
                    "WHERE t.id = %s GROUP BY c.id, c.name, t.full_name, a.join_code "
                    f"{order}", (user_id,),
                )
            else:
                cursor.execute(
                    f"SELECT {columns}, t.username AS teacher_username, COUNT(u.id) AS student_count {joins} "
                    "LEFT JOIN classroom_students cs ON cs.classroom_id = c.id "
                    "LEFT JOIN users u ON u.id = cs.student_id AND u.role = 'STUDENT' "
                    "GROUP BY c.id, c.name, t.full_name, t.username "
                    f"{order}",
                )
            return cursor.fetchall()

    @staticmethod
    def _owns_class(cursor, classroom_id, teacher_id, *, lock=False):
        query = (
            "SELECT c.id FROM classrooms c JOIN classroom_access a ON a.classroom_id = c.id "
            "JOIN users t ON t.id = a.teacher_id "
            "WHERE c.id = %s AND t.id = %s AND t.role = 'TEACHER' AND t.is_active = TRUE"
        )
        cursor.execute(query + (" FOR UPDATE" if lock else ""), (classroom_id, teacher_id))
        return cursor.fetchone() is not None

    @staticmethod
    def list_students(classroom_id, teacher_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if not ClassroomDAO._owns_class(cursor, classroom_id, teacher_id):
                return None
            cursor.execute(
                "SELECT u.id, u.full_name, u.username "
                "FROM classroom_students cs JOIN users u ON u.id = cs.student_id "
                "WHERE cs.classroom_id = %s AND u.role = 'STUDENT' ORDER BY u.full_name, u.id",
                (classroom_id,),
            )
            return cursor.fetchall()

    @staticmethod
    def create(name, teacher_id, code):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT id FROM users WHERE id = %s AND role = 'TEACHER' AND is_active FOR UPDATE",
                           (teacher_id,))
            if not cursor.fetchone():
                return None
            cursor.execute("INSERT INTO classrooms (name) VALUES (%s)", (name,))
            classroom_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO classroom_access (classroom_id, teacher_id, join_code) VALUES (%s, %s, %s)",
                (classroom_id, teacher_id, code),
            )
            return classroom_id

    @staticmethod
    def assign_teacher(classroom_id, username, code):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT id FROM classrooms WHERE id = %s FOR UPDATE", (classroom_id,))
            if not cursor.fetchone():
                return "Không tìm thấy lớp học."
            cursor.execute(
                "SELECT t.id FROM classroom_access a JOIN users t ON t.id = a.teacher_id "
                "WHERE a.classroom_id = %s AND t.role = 'TEACHER' AND t.is_active = TRUE FOR UPDATE",
                (classroom_id,),
            )
            if cursor.fetchone():
                return "Lớp này đã có giáo viên phụ trách."
            cursor.execute(
                "SELECT id FROM users WHERE username = %s AND role = 'TEACHER' AND is_active FOR UPDATE",
                (username,),
            )
            teacher = cursor.fetchone()
            if not teacher:
                return "Không tìm thấy tài khoản giáo viên đang được bật."
            cursor.execute("DELETE FROM classroom_access WHERE classroom_id = %s", (classroom_id,))
            cursor.execute(
                "INSERT INTO classroom_access (classroom_id, teacher_id, join_code) VALUES (%s, %s, %s)",
                (classroom_id, teacher["id"], code),
            )
            return None

    @staticmethod
    def rename(classroom_id, teacher_id, name):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if not ClassroomDAO._owns_class(cursor, classroom_id, teacher_id, lock=True):
                return False
            cursor.execute("UPDATE classrooms SET name = %s WHERE id = %s", (name, classroom_id))
            return True

    @staticmethod
    def delete(classroom_id, teacher_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if not ClassroomDAO._owns_class(cursor, classroom_id, teacher_id, lock=True):
                return False
            cursor.execute("DELETE FROM classrooms WHERE id = %s", (classroom_id,))
            return True

    @staticmethod
    def _add_membership(cursor, classroom_id, student_id):
        cursor.execute(
            "INSERT INTO classroom_students (classroom_id, student_id) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE student_id = student_id",
            (classroom_id, student_id),
        )

    @staticmethod
    def add_student(classroom_id, teacher_id, username):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if not ClassroomDAO._owns_class(cursor, classroom_id, teacher_id, lock=True):
                return "Bạn không quản lý lớp học này."
            cursor.execute(
                "SELECT id FROM users WHERE username = %s AND role = 'STUDENT' AND is_active FOR UPDATE", (username,),
            )
            student = cursor.fetchone()
            if not student:
                return "Không tìm thấy tài khoản học sinh đang được bật."
            ClassroomDAO._add_membership(cursor, classroom_id, student["id"])
            return None

    @staticmethod
    def remove_student(classroom_id, teacher_id, student_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            if not ClassroomDAO._owns_class(cursor, classroom_id, teacher_id, lock=True):
                return False
            cursor.execute(
                "DELETE FROM classroom_students WHERE classroom_id = %s AND student_id = %s",
                (classroom_id, student_id),
            )
            return True

    @staticmethod
    def join(code, student_id):
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT c.id, c.name FROM classroom_access a JOIN classrooms c ON c.id = a.classroom_id "
                "JOIN users t ON t.id = a.teacher_id "
                "WHERE a.join_code = %s AND t.role = 'TEACHER' AND t.is_active = TRUE FOR UPDATE",
                (code,),
            )
            classroom = cursor.fetchone()
            if classroom:
                cursor.execute(
                    "SELECT id FROM users WHERE id = %s AND role = 'STUDENT' AND is_active FOR UPDATE",
                    (student_id,),
                )
                if not cursor.fetchone():
                    return None
                ClassroomDAO._add_membership(cursor, classroom["id"], student_id)
            return classroom
