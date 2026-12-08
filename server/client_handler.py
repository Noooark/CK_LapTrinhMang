"""
Client Handler - Processes incoming requests from each connected client.
Each client connection runs in its own thread.
"""

import socket
import threading
import ssl
import logging

from pymysql import MySQLError, OperationalError

from common.protocol import send_message, receive_message, CommandType
from server.service.auth_service import AuthService
from server.service.user_service import UserService
from server.service.classroom_service import ClassroomService
from server.service.classroom_exam_service import ClassroomExamService
from server.service.exam_publication_service import ExamPublicationService
from server.service.question_service import QuestionService
from server.service.exam_service import ExamService
from server.service.proctoring_service import ProctoringService, valid_id
from server.service.support_service import SupportService
from server.database import DatabaseConnection
from server.dao.subject_dao import SubjectDAO

logger = logging.getLogger(__name__)


class ClientHandler(threading.Thread):
    """Handles communication with a single connected client."""

    def __init__(self, client_socket, address, auth_service: AuthService, tls_context=None, snapshots=None, journal=None):
        super().__init__(daemon=True)
        self.client_socket = client_socket
        self.address = address
        self.auth_service = auth_service
        self.tls_context = tls_context
        self.snapshots = snapshots
        self.journal = journal
        self.address_text = f"{address[0]}:{address[1]}"
        self.running = True

    def run(self):
        """Main loop: receive and process requests."""
        addr_str = self.address_text
        logger.info(f"[+] Client connected: {addr_str}")

        try:
            if self.journal:
                self.journal.event("SOCKET_OPENED", addr_str)
            if self.tls_context is not None:
                self.client_socket.settimeout(5)
                self.client_socket = self.tls_context.wrap_socket(self.client_socket, server_side=True)
                self.client_socket.settimeout(None)
            while self.running:
                request = receive_message(self.client_socket, max_bytes=32 * 1024 * 1024)
                if request is None:
                    logger.info(f"[-] Client disconnected: {addr_str}")
                    break

                response = self._handle_request(request)
                if not send_message(self.client_socket, response):
                    logger.warning(f"Failed to send response to {addr_str}")
                    break

        except (ssl.SSLError, TimeoutError):
            logger.warning("TLS handshake failed or timed out for %s", addr_str)
            if self.journal:
                self.journal.event("TLS_ERROR", addr_str)
        except Exception as e:
            logger.error(f"Error handling client {addr_str}: {e}")
            if self.journal:
                self.journal.event("CONNECTION_ERROR", addr_str)
        finally:
            self._cleanup()
            if self.journal:
                self.journal.disconnect(self, addr_str)

    def _handle_request(self, request: dict) -> dict:
        """Route request to appropriate handler based on command."""
        if not isinstance(request, dict):
            return self._error("Yêu cầu không hợp lệ")
        command = request.get('command', '')
        token = request.get('token')
        data = request.get('data', {})
        if not isinstance(command, str) or len(command) > 64 or not isinstance(data, dict):
            return self._error("Yêu cầu không hợp lệ")
        if token is not None and (not isinstance(token, str) or len(token) > 64):
            return self._error("Phiên đăng nhập không hợp lệ")

        # --- LOGIN doesn't require authentication ---
        if command == CommandType.LOGIN:
            return self._handle_login(data)

        # --- All other commands require authentication ---
        user = self.auth_service.validate_token(token)
        if not user:
            return self._error("Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.")

        # A valid token may resume on a new TCP connection.
        if self.journal:
            self.journal.seen(self, token, user, self.address_text)

        # --- Route to handler ---
        try:
            handler_map = {
                CommandType.LOGOUT: lambda: self._handle_logout(token),
                CommandType.GET_SERVER_JOURNAL: lambda: self._require_role(
                    user, ['ADMIN'], lambda: self.journal.read(data, user["id"]) if self.journal else
                    (False, "Nhật ký máy chủ chưa sẵn sàng.", None),
                ),

                CommandType.GET_SUPPORT_CONTEXTS: lambda: self._require_role(
                    user, ['TEACHER', 'STUDENT'], lambda: SupportService.contexts(user)),
                CommandType.CREATE_SUPPORT_REPORT: lambda: self._require_role(
                    user, ['TEACHER', 'STUDENT'], lambda: SupportService.create(data, user)),
                CommandType.GET_SUPPORT_REPORTS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER', 'STUDENT'], lambda: SupportService.list_reports(data, user)),
                CommandType.GET_SUPPORT_REPORT_DETAIL: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER', 'STUDENT'], lambda: SupportService.detail(data, user)),
                CommandType.UPDATE_SUPPORT_REPORT: lambda: self._require_role(
                    user, ['ADMIN'], lambda: SupportService.update(data, user)),
                CommandType.GET_ADMIN_OPERATIONS: lambda: self._require_role(
                    user, ['ADMIN'], lambda: SupportService.operations(user)),

                # User management (ADMIN only)
                CommandType.GET_USERS: lambda: self._require_role(user, ['ADMIN'], lambda: UserService.get_all_users(data.get('role'))),
                CommandType.CREATE_USER: lambda: self._require_role(user, ['ADMIN'], lambda: UserService.create_user(data)),
                CommandType.UPDATE_USER: lambda: self._require_role(user, ['ADMIN'], lambda: UserService.update_user(data.get('id') or data.get('user_id'), data)),
                CommandType.DELETE_USER: lambda: self._require_role(user, ['ADMIN'], lambda: UserService.delete_user(data.get('id') or data.get('user_id'))),
                CommandType.RESET_PASSWORD: lambda: self._require_role(user, ['ADMIN'], lambda: UserService.reset_password(data.get('id') or data.get('user_id'), data.get('new_password'))),

                # Classroom access depends on role and ownership.
                CommandType.GET_CLASSROOMS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER', 'STUDENT'], lambda: ClassroomService.list_classes(user)),
                CommandType.GET_CLASSROOM_STUDENTS: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.list_students(data, user)),
                CommandType.CREATE_CLASSROOM: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.save(data, user, create=True)),
                CommandType.UPDATE_CLASSROOM: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.save(data, user, create=False)),
                CommandType.DELETE_CLASSROOM: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.delete(data, user)),
                CommandType.ADD_CLASSROOM_STUDENT: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.add_student(data, user)),
                CommandType.REMOVE_CLASSROOM_STUDENT: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomService.remove_student(data, user)),
                CommandType.ASSIGN_CLASSROOM_TEACHER: lambda: self._require_role(
                    user, ['ADMIN'], lambda: ClassroomService.assign_teacher(data)),
                CommandType.JOIN_CLASSROOM: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ClassroomService.join(data, user)),

                CommandType.ASSIGN_CLASSROOM_EXAM: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomExamService.assign(data, user)),
                CommandType.GET_TEACHER_EXAM_ASSIGNMENTS: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomExamService.teacher_list(user)),
                CommandType.GET_CLASSROOM_EXAM_PROGRESS: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ClassroomExamService.progress(data, user)),
                CommandType.GET_EXAM_PUBLICATION: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ExamPublicationService.settings(data, user)),
                CommandType.SAVE_EXAM_PUBLICATION: lambda: self._require_role(
                    user, ['TEACHER'], lambda: ExamPublicationService.save(data, user)),
                CommandType.GET_MY_EXAM_REVIEW: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ExamPublicationService.student_review(data, user)),
                CommandType.GET_STUDENT_CLASSROOM_EXAMS: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ClassroomExamService.student_list(data, user, self._snapshot_days())),

                # Subject management (ADMIN only)
                CommandType.GET_SUBJECTS: lambda: self._handle_get_subjects(user),
                CommandType.CREATE_SUBJECT: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: self._handle_create_subject(data, user)),
                CommandType.UPDATE_SUBJECT: lambda: self._require_role(user, ['ADMIN'], lambda: self._handle_update_subject(data)),
                CommandType.DELETE_SUBJECT: lambda: self._require_role(user, ['ADMIN'], lambda: self._handle_delete_subject(data)),

                # Question management (TEACHER, ADMIN)
                CommandType.GET_QUESTIONS: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: QuestionService.get_questions(data, user)),
                CommandType.CREATE_QUESTION: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: QuestionService.create_question(data)),
                CommandType.BATCH_CREATE_QUESTIONS: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: QuestionService.batch_create_questions(data, user)),
                CommandType.UPDATE_QUESTION: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: QuestionService.update_question(data)),
                CommandType.DELETE_QUESTION: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: QuestionService.delete_question(data)),

                # Exam management (TEACHER, ADMIN)
                CommandType.GET_EXAMS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: ExamService.get_exams(data, user)),
                CommandType.CREATE_EXAM: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.create_exam(data, user)),
                CommandType.UPDATE_EXAM: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.update_exam(data)),
                CommandType.DELETE_EXAM: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.delete_exam(data, user)),
                CommandType.START_EXAM: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.start_exam(data, user)),
                CommandType.END_EXAM: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.end_exam(data, user)),

                # Student exam operations
                CommandType.GET_AVAILABLE_EXAMS: lambda: self._available_exams(user),
                CommandType.GET_EXAM_QUESTIONS: lambda: ExamService.get_exam_questions(data, user),
                CommandType.SUBMIT_EXAM: lambda: self._require_role(user, ['STUDENT'], lambda: self._submit_exam(data, user)),

                CommandType.START_EXAM_ATTEMPT: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ProctoringService.start(data, user, self._snapshot_days())),
                CommandType.REPORT_EXAM_EVENT: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ProctoringService.report_event(data, user)),
                CommandType.EXAM_HEARTBEAT: lambda: self._require_role(
                    user, ['STUDENT'], lambda: ProctoringService.heartbeat(data, user)),
                CommandType.GET_MONITORING_STATUS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: ProctoringService.monitor(data, user, 'status')),
                CommandType.GET_EXAM_EVENTS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: ProctoringService.monitor(data, user, 'history', bool(self._snapshot_days()))),
                CommandType.ACKNOWLEDGE_EXAM_EVENT: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: ProctoringService.monitor(data, user, 'ack')),

                CommandType.UPLOAD_EXAM_SNAPSHOT: lambda: self._snapshot_request(data, user, upload=True),
                CommandType.GET_EXAM_SNAPSHOT: lambda: self._snapshot_request(data, user, upload=False),

                # Results
                CommandType.GET_RESULTS: lambda: self._require_role(
                    user, ['ADMIN', 'TEACHER'], lambda: ExamService.get_results(data, user)),
                CommandType.GET_MY_RESULTS: lambda: ExamService.get_my_results(user),
                CommandType.GET_EXAM_RESULTS: lambda: self._require_role(user, ['ADMIN', 'TEACHER'], lambda: ExamService.get_exam_results(data, user)),

                # Stats
                CommandType.GET_STATS: lambda: ExamService.get_stats(),

                # Password
                CommandType.CHANGE_PASSWORD: lambda: UserService.change_password(
                    user['id'], data.get('old_password', ''), data.get('new_password', '')
                ),
            }

            handler = handler_map.get(command)
            if handler:
                success, message, result_data = handler()
                return self._response("SUCCESS" if success else "ERROR", message, result_data)
            else:
                return self._error(f"Lệnh không hợp lệ: {command}")

        except MySQLError as exc:
            logger.exception("Database error handling %s", command)
            response = self._error("Lỗi cơ sở dữ liệu. Vui lòng thử lại.")
            response["retryable"] = isinstance(exc, OperationalError)
            return response
        except Exception:
            logger.exception("Error processing command %s", command)
            return self._error("Lỗi máy chủ")

    @staticmethod
    def _submit_exam(data, user):
        success = False
        try:
            result = ProctoringService.submit(data, user)
            success = result[0]
            return result
        finally:
            if not success:
                exam_id = data.get("exam_id")
                try:
                    with DatabaseConnection() as db, db.cursor() as cur:
                        cur.execute(
                            "INSERT INTO exam_submission_failures (student_id, exam_id, occurred_at_utc) "
                            "VALUES (%s,%s,UTC_TIMESTAMP(6))",
                            (user["id"], exam_id if valid_id(exam_id) else None),
                        )
                except MySQLError:
                    logger.warning("Could not record a failed submission for operational statistics.")

    def _snapshot_days(self):
        if self.snapshots and isinstance(self.client_socket, ssl.SSLSocket):
            return self.snapshots.days
        return None

    def _available_exams(self, user):
        success, message, exams = ExamService.get_available_exams(user)
        days = self._snapshot_days()
        for exam in exams:
            exam["snapshot_retention_days"] = days if exam.get("snapshot_enabled") else None
        return success, message, exams

    def _snapshot_request(self, data, user, upload):
        if self._snapshot_days() is None:
            return False, "Ảnh bằng chứng yêu cầu kết nối TLS và cấu hình lưu ảnh.", None
        if upload:
            return self._require_role(user, ['STUDENT'], lambda: self.snapshots.upload(data, user))
        return self._require_role(user, ['TEACHER', 'ADMIN'], lambda: self.snapshots.get(data, user))

    def _handle_login(self, data: dict) -> dict:
        """Handle login request."""
        username = data.get('username', '')
        password = data.get('password', '')
        success, message, result_data = self.auth_service.login(username, password)
        if success and self.journal:
            self.journal.seen(self, result_data["token"], result_data["user"], self.address_text, login=True)
        return self._response("SUCCESS" if success else "ERROR", message, result_data)

    def _handle_logout(self, token: str) -> tuple:
        """Handle logout request."""
        result = self.auth_service.logout(token)
        if self.journal:
            self.journal.logout(token)
        return result

    def _handle_get_subjects(self, user: dict) -> tuple:
        """Get subjects - teachers see only their subjects."""
        if user['role'] == 'TEACHER':
            subjects = SubjectDAO.find_by_teacher(user['id'])
        else:
            subjects = SubjectDAO.find_all()
        return True, "Lấy danh sách môn học thành công", subjects

    def _handle_create_subject(self, data: dict, user: dict) -> tuple:
        value = data.get('name')
        name = value.strip() if isinstance(value, str) else ""
        if not name:
            return False, "Tên môn học không được để trống", None
        if len(name) > 100:
            return False, "Tên môn học tối đa 100 ký tự", None
        teacher_id = user['id'] if user['role'] == 'TEACHER' else data.get('teacher_id')
        new_id = SubjectDAO.create({**data, 'name': name, 'teacher_id': teacher_id})
        if new_id:
            return True, "Tạo môn học thành công", {'id': new_id}
        return False, "Lỗi khi tạo môn học", None

    def _handle_update_subject(self, data: dict) -> tuple:
        subject_id = data.get('id') or data.get('subject_id')
        if not subject_id:
            return False, "Thiếu ID môn học", None
        if SubjectDAO.update(subject_id, data):
            return True, "Cập nhật môn học thành công", None
        return False, "Lỗi khi cập nhật môn học", None

    def _handle_delete_subject(self, data: dict) -> tuple:
        subject_id = data.get('id') or data.get('subject_id')
        if not subject_id:
            return False, "Thiếu ID môn học", None
        if SubjectDAO.delete(subject_id):
            return True, "Xóa môn học thành công", None
        return False, "Lỗi khi xóa môn học", None

    def _require_role(self, user: dict, allowed_roles: list, func):
        """Check if user has required role before executing function."""
        if user['role'] not in allowed_roles:
            return False, "Bạn không có quyền thực hiện thao tác này", None
        return func()

    @staticmethod
    def _response(status: str, message: str, data=None) -> dict:
        return {"status": status, "message": message, "data": data}

    @staticmethod
    def _error(message: str) -> dict:
        return {"status": "ERROR", "message": message, "data": None}

    def _cleanup(self):
        """Clean up client socket."""
        try:
            self.running = False
            self.client_socket.close()
        except Exception:
            pass

    def stop(self):
        """Wake a handler waiting on the socket so it can finish."""
        self.running = False
        try:
            self.client_socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
