from secrets import choice

from pymysql import IntegrityError

from server.dao.classroom_dao import ClassroomDAO

CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_LENGTH = 8
OWNERSHIP_ERROR = "Bạn không quản lý lớp học này."


def valid_id(value):
    return type(value) is int and 1 <= value <= 2**31 - 1


def clean_text(value):
    return value.strip() if isinstance(value, str) else ""


def with_new_code(save):
    for _ in range(5):
        code = "".join(choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        try:
            return save(code)
        except IntegrityError as exc:
            if exc.args[0] != 1062 or "uq_classroom_join_code" not in str(exc):
                raise
    raise RuntimeError("Could not allocate a unique class code")


class ClassroomService:
    @staticmethod
    def list_classes(user):
        return True, "Đã tải danh sách lớp học.", ClassroomDAO.list_classes(user["id"], user["role"])

    @staticmethod
    def list_students(data, user):
        classroom_id = data.get("classroom_id")
        if not valid_id(classroom_id):
            return False, "Mã lớp không hợp lệ.", None
        rows = ClassroomDAO.list_students(classroom_id, user["id"])
        if rows is None:
            return False, OWNERSHIP_ERROR, None
        return True, "Đã tải danh sách học sinh.", rows

    @staticmethod
    def save(data, user, *, create):
        name = clean_text(data.get("name"))
        if not 1 <= len(name) <= 100:
            return False, "Tên lớp phải có từ 1 đến 100 ký tự.", None
        if create:
            classroom_id = with_new_code(lambda code: ClassroomDAO.create(name, user["id"], code))
            if classroom_id is None:
                return False, "Tài khoản giáo viên hiện không khả dụng.", None
        else:
            classroom_id = data.get("classroom_id")
            if not valid_id(classroom_id) or not ClassroomDAO.rename(classroom_id, user["id"], name):
                return False, OWNERSHIP_ERROR, None
        return True, "Đã lưu lớp học.", {"id": classroom_id}

    @staticmethod
    def delete(data, user):
        classroom_id = data.get("classroom_id")
        if not valid_id(classroom_id) or not ClassroomDAO.delete(classroom_id, user["id"]):
            return False, OWNERSHIP_ERROR, None
        return True, "Đã xóa lớp học.", None

    @staticmethod
    def add_student(data, user):
        classroom_id = data.get("classroom_id")
        username = clean_text(data.get("username"))
        if not valid_id(classroom_id) or not 1 <= len(username) <= 50:
            return False, "Nhập tên đăng nhập của học sinh.", None
        error = ClassroomDAO.add_student(classroom_id, user["id"], username)
        if error:
            return False, error, None
        return True, "Đã thêm học sinh vào lớp.", None

    @staticmethod
    def remove_student(data, user):
        classroom_id = data.get("classroom_id")
        student_id = data.get("student_id")
        if not valid_id(classroom_id) or not valid_id(student_id):
            return False, "Mã lớp hoặc mã học sinh không hợp lệ.", None
        if not ClassroomDAO.remove_student(classroom_id, user["id"], student_id):
            return False, OWNERSHIP_ERROR, None
        return True, "Đã gỡ học sinh khỏi lớp.", None

    @staticmethod
    def assign_teacher(data):
        classroom_id = data.get("classroom_id")
        username = clean_text(data.get("username"))
        if not valid_id(classroom_id) or not 1 <= len(username) <= 50:
            return False, "Nhập tên đăng nhập của giáo viên.", None
        error = with_new_code(lambda code: ClassroomDAO.assign_teacher(classroom_id, username, code))
        if error:
            return False, error, None
        return True, "Đã phân công giáo viên.", {"id": classroom_id}

    @staticmethod
    def join(data, user):
        code = clean_text(data.get("code")).upper()
        if len(code) != CODE_LENGTH or any(character not in CODE_ALPHABET for character in code):
            return False, "Mã lớp phải gồm 8 chữ cái hoặc chữ số.", None
        classroom = ClassroomDAO.join(code, user["id"])
        if not classroom:
            return False, "Không tìm thấy lớp theo mã này.", None
        return True, f"Bạn đã tham gia lớp {classroom['name']}.", classroom
