"""Explicit camera consent and local preview before opening an attempt."""
import customtkinter as ctk
from PIL import Image

from client.anti_cheat.camera_monitor import CameraMonitor, DISCONNECTED
from client.anti_cheat.face_detector import HeadPose
from client.ui.utils import (
    FONT, PRIMARY_COLOR, PRIMARY_HOVER, WARNING_COLOR,
    BG_DARKEST, BG_DARK, BG_ELEVATED, BG_BORDER, BG_HOVER,
    TEXT_PRIMARY, TEXT_MUTED, TEXT_SUBTLE, CARD_LIGHT
)


class CameraCheckDialog(ctk.CTkToplevel):
    def __init__(self, master, on_ready, retention_days=None):
        super().__init__(master)
        self.title("Kiểm tra Camera trước khi thi")
        self.transient(master.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.on_ready = on_ready
        self.camera = None
        self.job = None
        self.last_preview = None
        self.evidence_required = bool(retention_days)

        self.resizable(False, False)
        self._build_ui(retention_days)
        self.grab_set()

    def _build_ui(self, retention_days):
        # Outer modern container
        outer = ctk.CTkFrame(
            self,
            corner_radius=16,
            fg_color=(CARD_LIGHT, BG_DARK),
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        outer.pack(fill="both", expand=True, padx=2, pady=2)

        # Accent top bar
        ctk.CTkFrame(outer, height=4, corner_radius=0, fg_color=PRIMARY_COLOR).pack(fill="x")

        content = ctk.CTkFrame(outer, fg_color="transparent")
        content.pack(padx=28, pady=20, fill="both", expand=True)

        ctk.CTkLabel(
            content,
            text="📹  Kiểm Tra Camera Trước Khi Thi",
            font=(FONT, 18, "bold"),
            text_color=(TEXT_PRIMARY, TEXT_PRIMARY)
        ).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(
            content,
            text="Camera kiểm tra số khuôn mặt, điện thoại và tư thế nghiêng hoặc quay đầu kéo dài.",
            font=(FONT, 12),
            wraplength=480,
            justify="left",
            text_color=("gray40", TEXT_MUTED)
        ).pack(anchor="w", pady=(0, 10))

        if self.evidence_required:
            notice_card = ctk.CTkFrame(
                content,
                corner_radius=8,
                fg_color=(CARD_LIGHT, BG_ELEVATED),
                border_width=1,
                border_color=(BG_BORDER, BG_BORDER)
            )
            notice_card.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(
                notice_card,
                text=f"ℹ️  Hệ thống sẽ lưu ảnh webcam khi có cảnh báo (vắng mặt, nhiều người, ảnh khó quan sát, nghiêng hoặc quay đầu, điện thoại). "
                     f"Ảnh được lưu trữ an toàn trong {retention_days} ngày để giáo viên đối soát.",
                font=(FONT, 11),
                wraplength=450,
                justify="left",
                text_color=WARNING_COLOR
            ).pack(padx=12, pady=10)

        # Device selector
        device = ctk.CTkFrame(content, fg_color="transparent")
        device.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            device,
            text="Cổng camera (0 là mặc định):",
            font=(FONT, 12),
            text_color=("gray30", TEXT_SUBTLE)
        ).pack(side="left")

        self.index = ctk.CTkEntry(
            device,
            width=54,
            height=32,
            corner_radius=6,
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        self.index.insert(0, "0")
        self.index.pack(side="left", padx=10)

        self.enable = ctk.CTkButton(
            device,
            text="Bật camera",
            height=32,
            corner_radius=8,
            fg_color=PRIMARY_COLOR,
            hover_color=PRIMARY_HOVER,
            font=(FONT, 12, "bold"),
            command=self._enable
        )
        self.enable.pack(side="left")

        # Camera preview frame
        preview_container = ctk.CTkFrame(
            content,
            width=320,
            height=190,
            corner_radius=10,
            fg_color=(CARD_LIGHT, BG_DARKEST),
            border_width=1,
            border_color=(BG_BORDER, BG_BORDER)
        )
        preview_container.pack(pady=(0, 10))
        preview_container.pack_propagate(False)

        self.preview = ctk.CTkLabel(
            preview_container,
            text="Chưa bật camera\nNhấn 'Bật camera' để kiểm tra hình ảnh",
            font=(FONT, 12),
            text_color=("gray50", TEXT_MUTED)
        )
        self.preview.place(relx=0.5, rely=0.5, anchor="center")

        # Status text
        self.status = ctk.CTkLabel(
            content,
            text="Sẵn sàng kiểm tra thiết bị",
            font=(FONT, 12, "bold"),
            text_color=TEXT_SUBTLE,
            wraplength=480,
            justify="center"
        )
        self.status.pack(pady=(0, 14))

        # Divider
        ctk.CTkFrame(content, height=1, fg_color=(BG_BORDER, BG_BORDER)).pack(fill="x", pady=(0, 14))

        # Bottom action buttons
        actions = ctk.CTkFrame(content, fg_color="transparent")
        actions.pack(fill="x")

        ctk.CTkButton(
            actions,
            text="Quay lại",
            height=38,
            width=110,
            corner_radius=8,
            fg_color=(CARD_LIGHT, BG_ELEVATED),
            hover_color=("gray75", BG_HOVER),
            text_color=("gray10", TEXT_PRIMARY),
            font=(FONT, 12),
            command=self.destroy
        ).pack(side="left")

        self.start = ctk.CTkButton(
            actions,
            text="Bắt đầu thi 🚀",
            height=38,
            width=140,
            corner_radius=8,
            fg_color=PRIMARY_COLOR,
            hover_color=PRIMARY_HOVER,
            font=(FONT, 13, "bold"),
            state="disabled",
            command=self._start
        )
        self.start.pack(side="right")

    def _enable(self):
        try:
            index = int(self.index.get())
            if not 0 <= index <= 15:
                raise ValueError
        except ValueError:
            self.status.configure(text="Nhập mã camera từ 0 đến 15.")
            return
        if self.camera is None or self.camera.finished.is_set():
            self.camera = CameraMonitor(index)
        else:
            self.camera.retry(index)
        self.enable.configure(text="Thử lại / đổi thiết bị")
        if self.job is None:
            self._poll()

    def _poll(self):
        sample = self.camera.snapshot()
        ready = sample.condition is None and sample.faces == 1
        self.start.configure(state="normal" if ready else "disabled")
        if sample.preview is not None and sample.preview_timestamp != self.last_preview:
            image = Image.fromarray(sample.preview)
            scale = min(300 / image.width, 180 / image.height)
            size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
            self.preview.configure(image=ctk.CTkImage(image, size=size), text="")
            self.last_preview = sample.preview_timestamp
        if sample.condition == DISCONNECTED:
            self.preview.configure(image=None, text="Chưa có hình ảnh")
            message = sample.error or "Đang kết nối camera…"
        elif sample.condition == "CAMERA_OBSTRUCTED":
            message = "Hình ảnh khó quan sát. Hãy kiểm tra ánh sáng và camera."
        elif ready and sample.head_pose == HeadPose.TURNED:
            message = "Đang nghiêng hoặc quay đầu · Chỉ ghi cảnh báo khi vào thi."
        elif ready and sample.head_pose == HeadPose.UNAVAILABLE:
            message = "Một khuôn mặt · Chưa xác định được hướng đầu."
        elif ready and sample.head_pose == HeadPose.CALIBRATING:
            message = "Một khuôn mặt · Hãy nhìn thẳng để hiệu chỉnh hướng đầu."
        elif ready:
            message = "Camera sẵn sàng · Một khuôn mặt."
        else:
            message = f"Camera đã kết nối · Số khuôn mặt: {sample.faces}. Cần đúng một khuôn mặt."
        if sample.condition != DISCONNECTED:
            if self.camera.phone_available is not True:
                phone = "Nhận diện điện thoại chưa sẵn sàng."
            elif sample.phone_detected is True:
                phone = "Đã thấy điện thoại trong khung hình xem trước."
            else:
                phone = "Nhận diện điện thoại đang bật · Chưa thấy điện thoại."
            message += f"\n{phone}"
        self.status.configure(text=message)
        self.job = self.after(100, self._poll)

    def _start(self):
        if self.camera is None:
            return
        sample = self.camera.snapshot()
        if sample.condition is None and sample.faces == 1:
            camera, self.camera = self.camera, None
            camera.snapshot_consent = self.evidence_required
            self.destroy()
            try:
                self.on_ready(camera)
            except Exception:
                camera.stop()
                raise

    def destroy(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None
        if self.camera is not None:
            self.camera.stop()
            self.camera = None
        super().destroy()
