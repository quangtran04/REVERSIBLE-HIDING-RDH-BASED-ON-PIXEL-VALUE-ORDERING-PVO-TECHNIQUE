from __future__ import annotations

import hashlib
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, TypeVar

import numpy as np
from PIL import Image, ImageTk

from pvo_common import load_image_array
from pvo_decode import DecodeResult, decode_message
from pvo_encode import EncodeResult, compute_capacity, encode_message

T = TypeVar("T")


class PVOApp(tk.Tk):
    """Cửa sổ giao diện chính cho ứng dụng demo PVO-RDH."""

    def __init__(self) -> None:
        """Khởi tạo trạng thái ứng dụng và dựng toàn bộ thành phần giao diện.

        Returns:
            None.
        """

        super().__init__()
        self.title("Kỹ Thuật Ẩn Mã PVO RDH")
        self.geometry("1320x860")
        self.minsize(1100, 760)
        self.configure(bg="#f2f2f2")

        self.cover_path = ""
        self.stego_path = ""
        self.recovered_path = ""
        self.cover_preview = None
        self.stego_preview = None
        self._busy = False
        self.action_buttons: list[tk.Button] = []

        self._build_ui()

    def _build_ui(self) -> None:
        """Tạo toàn bộ widget: tiêu đề, form nhập, nút và khung hiển thị ảnh.

        Returns:
            None.
        """

        top = tk.Frame(self, bg="#0d5fb8", height=90)
        top.pack(fill="x", side="top")
        top.pack_propagate(False)

        title = tk.Label(
            top,
            text="KỸ THUẬT ẨN MÃ PVO",
            font=("Times New Roman", 36, "bold"),
            fg="white",
            bg="#0d5fb8",
        )
        title.pack(pady=14)

        body = tk.Frame(self, bg="#f2f2f2")
        body.pack(fill="both", expand=True, padx=12, pady=10)

        left_col = tk.LabelFrame(
            body,
            text="THÔNG TIN ẢNH",
            font=("Times New Roman", 17, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        left_col.pack(side="left", fill="y", padx=(0, 10))

        self.log_box = tk.Text(
            left_col,
            width=38,
            height=35,
            font=("Consolas", 11),
            bg="white",
            relief="solid",
            bd=1,
        )
        self.log_box.pack(fill="both", expand=True)

        right_col = tk.Frame(body, bg="#f2f2f2")
        right_col.pack(side="left", fill="both", expand=True)

        info_frame = tk.LabelFrame(
            right_col,
            text="THÔNG TIN MÃ HÓA",
            font=("Times New Roman", 17, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        info_frame.pack(fill="x")

        tk.Label(
            info_frame,
            text="Nội Dung Cần Mã Hóa",
            font=("Times New Roman", 15),
            bg="#f2f2f2",
        ).grid(row=0, column=0, sticky="w", pady=5)

        self.message_var = tk.StringVar()
        message_entry = tk.Entry(info_frame, textvariable=self.message_var, font=("Times New Roman", 14), width=42)
        message_entry.grid(row=0, column=1, sticky="ew", padx=8, pady=5)

        tk.Label(
            info_frame,
            text="Đường Dẫn Ảnh",
            font=("Times New Roman", 15),
            bg="#f2f2f2",
        ).grid(row=1, column=0, sticky="w", pady=5)

        self.path_var = tk.StringVar()
        path_entry = tk.Entry(info_frame, textvariable=self.path_var, font=("Times New Roman", 14), width=42)
        path_entry.grid(row=1, column=1, sticky="ew", padx=8, pady=5)

        button_col = tk.Frame(info_frame, bg="#f2f2f2")
        button_col.grid(row=0, column=2, rowspan=4, padx=(10, 0), sticky="n")

        ttk.Style().configure("Green.TButton", font=("Times New Roman", 13, "bold"))

        self.btn_open_cover = tk.Button(
            button_col,
            text="Mở Ảnh Gốc",
            font=("Times New Roman", 13, "bold"),
            bg="#9ce046",
            width=17,
            command=self.open_cover,
        )
        self.btn_open_cover.pack(pady=5)

        self.btn_encode = tk.Button(
            button_col,
            text="Mã Hóa Chuỗi",
            font=("Times New Roman", 13, "bold"),
            bg="#8de337",
            width=17,
            command=self.encode_flow,
        )
        self.btn_encode.pack(pady=5)

        self.btn_open_stego = tk.Button(
            button_col,
            text="Mở Ảnh Mã Hóa",
            font=("Times New Roman", 13, "bold"),
            bg="#ffcf57",
            width=17,
            command=self.open_stego,
        )
        self.btn_open_stego.pack(pady=5)

        self.btn_decode = tk.Button(
            button_col,
            text="Giải Mã Ảnh",
            font=("Times New Roman", 13, "bold"),
            bg="#ffc530",
            width=17,
            command=self.decode_flow,
        )
        self.btn_decode.pack(pady=5)

        self.btn_verify = tk.Button(
            button_col,
            text="Kiểm Tra 100%",
            font=("Times New Roman", 13, "bold"),
            bg="#9fd2ff",
            width=17,
            command=self.verify_flow,
        )
        self.btn_verify.pack(pady=5)

        self.btn_clear = tk.Button(
            button_col,
            text="Clear",
            font=("Times New Roman", 13, "bold"),
            bg="#e6e6e6",
            width=17,
            command=self.clear_flow,
        )
        self.btn_clear.pack(pady=5)

        tk.Label(
            info_frame,
            text="Nội Dung Trong Ảnh Giải Mã",
            font=("Times New Roman", 16, "bold"),
            fg="#273aa1",
            bg="#f2f2f2",
        ).grid(row=3, column=0, sticky="w", pady=(16, 5))

        self.decode_var = tk.StringVar()
        decode_entry = tk.Entry(
            info_frame,
            textvariable=self.decode_var,
            font=("Times New Roman", 14),
            width=42,
            state="readonly",
            readonlybackground="white",
        )
        decode_entry.grid(row=3, column=1, sticky="ew", padx=8, pady=(16, 5))

        info_frame.columnconfigure(1, weight=1)

        image_frame = tk.Frame(right_col, bg="#f2f2f2")
        image_frame.pack(fill="both", expand=True, pady=(10, 6))

        left_img_group = tk.LabelFrame(
            image_frame,
            text="ẢNH GỐC",
            font=("Times New Roman", 20, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        left_img_group.pack(side="left", fill="both", expand=True, padx=(0, 10))

        self.cover_panel = tk.Label(left_img_group, bg="white", relief="solid", bd=1)
        self.cover_panel.pack(fill="both", expand=True)

        right_img_group = tk.LabelFrame(
            image_frame,
            text="ẢNH MÃ HÓA",
            font=("Times New Roman", 20, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        right_img_group.pack(side="left", fill="both", expand=True)

        self.stego_panel = tk.Label(right_img_group, bg="white", relief="solid", bd=1)
        self.stego_panel.pack(fill="both", expand=True)

        status_frame = tk.Frame(right_col, bg="#f2f2f2")
        status_frame.pack(fill="x", pady=(4, 0))

        tk.Label(
            status_frame,
            text="TRẠNG THÁI:",
            font=("Times New Roman", 16, "bold"),
            bg="#f2f2f2",
        ).pack(side="left")

        self.status_var = tk.StringVar(value="Chưa Mã Hóa Ảnh")
        tk.Label(
            status_frame,
            textvariable=self.status_var,
            font=("Times New Roman", 18, "bold"),
            fg="#1e2da3",
            bg="#f2f2f2",
        ).pack(side="left", padx=14)

        tk.Button(
            status_frame,
            text="⏻",
            font=("Arial", 26, "bold"),
            fg="white",
            bg="#e33030",
            activebackground="#cc2020",
            width=3,
            command=self.destroy,
        ).pack(side="right")

        self.action_buttons = [
            self.btn_open_cover,
            self.btn_encode,
            self.btn_open_stego,
            self.btn_decode,
            self.btn_verify,
            self.btn_clear,
        ]

        self._log("Sẵn sàng. Hãy mở ảnh gốc để bắt đầu.")

    def _log(self, message: str) -> None:
        """Ghi một dòng trạng thái vào khung log.

        Args:
            message: Nội dung cần hiển thị.

        Returns:
            None.
        """

        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")

    def _sha256_of_file(self, file_path: str) -> str:
        """Tính SHA-256 của một tệp bằng cách đọc theo khối.

        Args:
            file_path: Đường dẫn tệp cần băm.

        Returns:
            Chuỗi hexdigest SHA-256.
        """

        digest = hashlib.sha256()
        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    def _sha256_of_pixels(self, mode: str, arr: np.ndarray) -> str:
        """Tính SHA-256 dựa trên dữ liệu pixel (không phụ thuộc encoder PNG/JPG).

        Args:
            mode: Mode ảnh sau chuẩn hóa ("L" hoặc "RGB").
            arr: Mảng numpy uint8 chứa pixel.

        Returns:
            Chuỗi hexdigest SHA-256.
        """

        digest = hashlib.sha256()
        digest.update(mode.encode("ascii"))
        digest.update(str(tuple(arr.shape)).encode("ascii"))
        digest.update(arr.tobytes(order="C"))
        return digest.hexdigest()

    def _files_equal_byte_by_byte(self, file_a: str, file_b: str) -> bool:
        """So sánh hai tệp theo từng byte.

        Args:
            file_a: Đường dẫn tệp thứ nhất.
            file_b: Đường dẫn tệp thứ hai.

        Returns:
            True nếu hai tệp giống hệt nhau theo dữ liệu nhị phân.
        """

        if os.path.getsize(file_a) != os.path.getsize(file_b):
            return False

        with open(file_a, "rb") as fa, open(file_b, "rb") as fb:
            while True:
                a_chunk = fa.read(1024 * 1024)
                b_chunk = fb.read(1024 * 1024)
                if a_chunk != b_chunk:
                    return False
                if not a_chunk:
                    return True

    def _show_image(self, path: str, target: str) -> None:
        """Hiển thị ảnh vào khung tương ứng sau khi co tỷ lệ.

        Args:
            path: Đường dẫn ảnh cần hiển thị.
            target: "cover" để hiển thị ảnh gốc, "stego" để hiển thị ảnh mã hóa.

        Returns:
            None.
        """

        image = Image.open(path).convert("RGB")

        panel = self.cover_panel if target == "cover" else self.stego_panel
        panel.update_idletasks()

        width = max(panel.winfo_width(), 320)
        height = max(panel.winfo_height(), 320)

        image.thumbnail((width - 16, height - 16), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(image)

        panel.configure(image=photo)
        if target == "cover":
            self.cover_preview = photo
        else:
            self.stego_preview = photo

    def _set_preview_image(self, panel: tk.Label, path: str, *, max_size: tuple[int, int]) -> ImageTk.PhotoImage:
        """Load + thumbnail an image and set it into an arbitrary Label panel.

        Returns:
            The PhotoImage object that must be kept alive by the caller.
        """

        image = Image.open(path).convert("RGB")
        image.thumbnail(max_size, Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(image)
        panel.configure(image=photo)
        return photo

    def _set_busy(self, busy: bool, status_text: str | None = None) -> None:
        """Bật/tắt trạng thái bận và khóa/mở các nút thao tác.

        Args:
            busy: True nếu đang xử lý nền, False nếu đã rảnh.
            status_text: Chuỗi trạng thái muốn hiển thị, có thể để None.

        Returns:
            None.
        """

        self._busy = busy
        state = "disabled" if busy else "normal"
        for button in self.action_buttons:
            button.configure(state=state)
        if status_text is not None:
            self.status_var.set(status_text)

    def _run_in_background(
        self,
        task: Callable[[], T],
        on_success: Callable[[T], None],
        *,
        busy_status: str,
        fail_status: str,
        fail_title: str,
    ) -> None:
        """
        Chạy một tác vụ nặng ở background thread để tránh treo UI.

        Args:
            task: Hàm không tham số, trả về kết quả kiểu T.
            on_success: Callback nhận kết quả kiểu T khi task thành công.
            busy_status: Nội dung trạng thái hiển thị khi bắt đầu xử lý.
            fail_status: Nội dung trạng thái hiển thị khi xử lý thất bại.
            fail_title: Tiêu đề hộp thoại lỗi.

        Returns:
            None.
        """

        if self._busy:
            return

        self._set_busy(True, busy_status)

        def worker() -> None:
            try:
                result = task()
            except Exception as ex:
                self.after(
                    0,
                    lambda err=ex: self._finish_background_error(err, fail_status, fail_title),
                )
                return
            self.after(0, lambda: self._finish_background_success(on_success, result))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_background_success(self, on_success: Callable[[Any], None], result: Any) -> None:
        """Xử lý hậu kỳ khi task nền thành công.

        Args:
            on_success: Hàm callback cập nhật UI sau khi thành công.
            result: Dữ liệu trả về từ task.

        Returns:
            None.
        """

        self._set_busy(False)
        on_success(result)

    def _finish_background_error(self, ex: Exception, fail_status: str, fail_title: str) -> None:
        """Xử lý hậu kỳ khi task nền gặp lỗi.

        Args:
            ex: Exception phát sinh trong task nền.
            fail_status: Chuỗi trạng thái hiển thị khi lỗi.
            fail_title: Tiêu đề hộp thoại lỗi.

        Returns:
            None.
        """

        self._set_busy(False, fail_status)
        self._log(f"{fail_title}: {ex}")
        messagebox.showerror(fail_title, str(ex))

    def open_cover(self) -> None:
        """Mở hộp thoại chọn ảnh gốc và khởi động tính sức chứa ở luồng nền.

        Returns:
            None.
        """

        if self._busy:
            return

        file_path = filedialog.askopenfilename(
            title="Chọn ảnh gốc",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff")],
        )
        if not file_path:
            return

        self.cover_path = file_path
        self.path_var.set(file_path)
        self._show_image(file_path, "cover")
        self._log(f"Đã mở ảnh gốc: {os.path.basename(file_path)} | Đang tính sức chứa...")

        self._run_in_background(
            lambda: compute_capacity(file_path),
            lambda cap: self._after_capacity_ready(file_path, cap),
            busy_status="Đang tính sức chứa ảnh...",
            fail_status="Mở ảnh xong nhưng tính sức chứa lỗi",
            fail_title="Lỗi tính sức chứa",
        )

    def clear_flow(self) -> None:
        """Clear toàn bộ dữ liệu UI: nội dung mã hóa/giải mã và hai khung ảnh."""

        if self._busy:
            return

        self.cover_path = ""
        self.stego_path = ""
        self.recovered_path = ""

        self.message_var.set("")
        self.decode_var.set("")
        self.path_var.set("")

        self.cover_preview = None
        self.stego_preview = None
        self.cover_panel.configure(image="")
        self.stego_panel.configure(image="")

        self.status_var.set("Chưa Mã Hóa Ảnh")
        self._log("Đã clear dữ liệu và reset giao diện.")

    def _after_capacity_ready(self, file_path: str, cap: int) -> None:
        """Cập nhật UI sau khi tính xong sức chứa ảnh gốc.

        Args:
            file_path: Đường dẫn ảnh vừa được tính sức chứa.
            cap: Giá trị sức chứa (đơn vị bit).

        Returns:
            None.
        """

        self.status_var.set("Đã mở ảnh gốc")
        self._log(f"Sức chứa ảnh {os.path.basename(file_path)}: {cap} bits")

    def open_stego(self) -> None:
        """Mở hộp thoại chọn ảnh stego và hiển thị lên panel bên phải.

        Returns:
            None.
        """

        if self._busy:
            return

        file_path = filedialog.askopenfilename(
            title="Chọn ảnh mã hóa",
            filetypes=[("PNG files", "*.png")],
        )
        if not file_path:
            return

        self.stego_path = file_path
        self._show_image(file_path, "stego")
        self.status_var.set("Đã mở ảnh mã hóa")
        self._log(f"Đã mở ảnh mã hóa: {os.path.basename(file_path)}")

    def encode_flow(self) -> None:
        """Điều phối quy trình mã hóa từ UI.

        Hàm kiểm tra dữ liệu nhập, chọn file đầu ra và gọi encode ở luồng nền.

        Returns:
            None.
        """

        if self._busy:
            return

        if not self.cover_path:
            messagebox.showwarning("Thiếu ảnh", "Bạn chưa chọn ảnh gốc.")
            return

        message = self.message_var.get().strip()
        if not message:
            messagebox.showwarning("Thiếu dữ liệu", "Bạn chưa nhập nội dung cần mã hóa.")
            return

        default_name = os.path.splitext(os.path.basename(self.cover_path))[0] + "_stego.png"
        output_path = filedialog.asksaveasfilename(
            title="Lưu ảnh mã hóa",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[("PNG files", "*.png")],
        )
        if not output_path:
            return

        self._run_in_background(
            lambda: encode_message(self.cover_path, message, output_path),
            self._after_encode_ready,
            busy_status="Đang mã hóa ảnh...",
            fail_status="Mã hóa thất bại",
            fail_title="Lỗi mã hóa",
        )

    def _after_encode_ready(self, result: EncodeResult) -> None:
        """Cập nhật UI sau khi mã hóa ảnh thành công.

        Args:
            result: Thống kê trả về từ hàm encode_message.

        Returns:
            None.
        """

        self.stego_path = result.output_path
        self._show_image(self.stego_path, "stego")
        self.status_var.set("Đã mã hóa ảnh thành công")

        self._log(
            "Mã hóa thành công | "
            f"Bits: {result.message_bits}/{result.capacity_bits} | "
            f"Tệp: {result.output_path}"
        )

        messagebox.showinfo(
            "Thành công",
            "Đã mã hóa thông điệp vào ảnh.\n"
            f"Đầu ra: {result.output_path}",
        )

    def decode_flow(self) -> None:
        """Điều phối quy trình giải mã từ UI.

        Hàm chọn ảnh stego, chọn nơi lưu ảnh khôi phục và gọi decode ở luồng nền.

        Returns:
            None.
        """

        if self._busy:
            return

        if not self.stego_path:
            file_path = filedialog.askopenfilename(
                title="Chọn ảnh mã hóa để giải mã",
                filetypes=[("PNG files", "*.png")],
            )
            if not file_path:
                return
            self.stego_path = file_path

        default_name = os.path.splitext(os.path.basename(self.stego_path))[0] + "_recovered.png"
        recovered_out = filedialog.asksaveasfilename(
            title="Lưu ảnh khôi phục",
            defaultextension=".png",
            initialfile=default_name,
            filetypes=[("PNG files", "*.png")],
        )
        if not recovered_out:
            return

        self._run_in_background(
            lambda: decode_message(self.stego_path, recovered_out),
            self._after_decode_ready,
            busy_status="Đang giải mã ảnh...",
            fail_status="Giải mã thất bại",
            fail_title="Lỗi giải mã",
        )

    def _after_decode_ready(self, result: DecodeResult) -> None:
        """Cập nhật UI sau khi giải mã thành công.

        Args:
            result: Kết quả trả về từ hàm decode_message.

        Returns:
            None.
        """

        self.recovered_path = result.recovered_image_path
        self.decode_var.set(result.message)
        self.status_var.set("Đã giải mã và khôi phục ảnh")
        self._show_image(self.stego_path, "stego")
        self._log(
            f"Giải mã thành công: '{result.message}' | Ảnh khôi phục: {result.recovered_image_path}"
        )

        messagebox.showinfo(
            "Giải mã thành công",
            f"Thông điệp: {result.message}\nẢnh khôi phục: {result.recovered_image_path}",
        )

    def verify_flow(self) -> None:
        """Kiểm tra mức độ giống nhau giữa ảnh gốc và ảnh recovered.

        Returns:
            None.
        """

        if self._busy:
            return

        self._open_verify_dialog()

    def _verify_task(self, original_path: str, recovered_path: str) -> tuple[bool, bool, str, str, str, str, str, str, str, str]:
        file_equal = self._files_equal_byte_by_byte(original_path, recovered_path)
        sha_original_file = self._sha256_of_file(original_path)
        sha_recovered_file = self._sha256_of_file(recovered_path)

        mode_o, arr_o = load_image_array(original_path)
        _, arr_r = load_image_array(recovered_path, force_mode=mode_o)

        pixels_equal = arr_o.shape == arr_r.shape and np.array_equal(arr_o, arr_r)
        sha_original_pixels = self._sha256_of_pixels(mode_o, arr_o)
        sha_recovered_pixels = self._sha256_of_pixels(mode_o, arr_r)

        return (
            pixels_equal,
            file_equal,
            sha_original_pixels,
            sha_recovered_pixels,
            sha_original_file,
            sha_recovered_file,
            mode_o,
            str(tuple(arr_o.shape)),
            original_path,
            recovered_path,
        )

    def _open_verify_dialog(self) -> None:
        """Dialog chọn 2 ảnh và hiển thị preview trước khi kiểm tra 100%."""

        dialog = tk.Toplevel(self)
        dialog.title("Kiểm Tra 100%")
        dialog.geometry("980x640")
        dialog.minsize(900, 600)
        dialog.configure(bg="#f2f2f2")
        dialog.transient(self)
        dialog.grab_set()

        img1_var = tk.StringVar(value=self.cover_path)
        img2_var = tk.StringVar(value=self.recovered_path)

        top = tk.LabelFrame(
            dialog,
            text="CHỌN ẢNH",
            font=("Times New Roman", 15, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        top.pack(fill="x", padx=12, pady=10)

        def browse_image(target: int) -> None:
            file_path = filedialog.askopenfilename(
                parent=dialog,
                title=("Chọn Ảnh 1 (gốc)" if target == 1 else "Chọn Ảnh 2 (recovered)"),
                filetypes=[("Image files", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff")],
            )
            if not file_path:
                return

            if target == 1:
                img1_var.set(file_path)
                try:
                    dialog._preview1 = self._set_preview_image(preview1, file_path, max_size=(430, 360))
                except Exception as ex:
                    messagebox.showerror("Lỗi mở ảnh", str(ex), parent=dialog)
            else:
                img2_var.set(file_path)
                try:
                    dialog._preview2 = self._set_preview_image(preview2, file_path, max_size=(430, 360))
                except Exception as ex:
                    messagebox.showerror("Lỗi mở ảnh", str(ex), parent=dialog)

        tk.Label(top, text="Ảnh 1 (gốc)", font=("Times New Roman", 13), bg="#f2f2f2").grid(
            row=0, column=0, sticky="w", pady=6
        )
        tk.Entry(top, textvariable=img1_var, font=("Times New Roman", 12), width=70).grid(
            row=0, column=1, sticky="ew", padx=8
        )
        tk.Button(
            top,
            text="Chọn...",
            font=("Times New Roman", 12, "bold"),
            width=10,
            command=lambda: browse_image(1),
        ).grid(row=0, column=2, padx=(6, 0))

        tk.Label(top, text="Ảnh 2 (recovered)", font=("Times New Roman", 13), bg="#f2f2f2").grid(
            row=1, column=0, sticky="w", pady=6
        )
        tk.Entry(top, textvariable=img2_var, font=("Times New Roman", 12), width=70).grid(
            row=1, column=1, sticky="ew", padx=8
        )
        tk.Button(
            top,
            text="Chọn...",
            font=("Times New Roman", 12, "bold"),
            width=10,
            command=lambda: browse_image(2),
        ).grid(row=1, column=2, padx=(6, 0))

        top.columnconfigure(1, weight=1)

        previews = tk.Frame(dialog, bg="#f2f2f2")
        previews.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        left_group = tk.LabelFrame(
            previews,
            text="ẢNH 1",
            font=("Times New Roman", 16, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        left_group.pack(side="left", fill="both", expand=True, padx=(0, 10))

        preview1 = tk.Label(left_group, bg="white", relief="solid", bd=1)
        preview1.pack(fill="both", expand=True)

        right_group = tk.LabelFrame(
            previews,
            text="ẢNH 2",
            font=("Times New Roman", 16, "bold"),
            fg="#c01818",
            bg="#f2f2f2",
            padx=10,
            pady=10,
        )
        right_group.pack(side="left", fill="both", expand=True)

        preview2 = tk.Label(right_group, bg="white", relief="solid", bd=1)
        preview2.pack(fill="both", expand=True)

        # Load previews if paths already exist.
        if img1_var.get():
            try:
                dialog._preview1 = self._set_preview_image(preview1, img1_var.get(), max_size=(430, 360))
            except Exception:
                pass
        if img2_var.get():
            try:
                dialog._preview2 = self._set_preview_image(preview2, img2_var.get(), max_size=(430, 360))
            except Exception:
                pass

        bottom = tk.Frame(dialog, bg="#f2f2f2")
        bottom.pack(fill="x", padx=12, pady=(0, 12))

        dialog_status = tk.StringVar(value="Chọn 2 ảnh rồi nhấn Kiểm tra.")
        tk.Label(
            bottom,
            textvariable=dialog_status,
            font=("Times New Roman", 12, "italic"),
            bg="#f2f2f2",
            fg="#1e2da3",
        ).pack(side="left")

        btn_close = tk.Button(
            bottom,
            text="Đóng",
            font=("Times New Roman", 12, "bold"),
            width=10,
            command=dialog.destroy,
        )
        btn_close.pack(side="right")

        btn_check = tk.Button(
            bottom,
            text="Kiểm tra",
            font=("Times New Roman", 12, "bold"),
            width=12,
        )
        btn_check.pack(side="right", padx=(0, 8))

        def start_check() -> None:
            if self._busy:
                return

            original_path = img1_var.get().strip()
            recovered_path = img2_var.get().strip()
            if not original_path or not recovered_path:
                messagebox.showwarning("Thiếu ảnh", "Vui lòng chọn đủ 2 ảnh để kiểm tra.", parent=dialog)
                return

            # Lưu lại để lần sau tiện thao tác.
            self.cover_path = original_path
            self.recovered_path = recovered_path

            btn_check.configure(state="disabled")
            dialog_status.set("Đang kiểm tra độ chính xác ảnh...")

            def on_success(res):
                btn_check.configure(state="normal")
                dialog_status.set("Đã kiểm tra xong.")
                self._after_verify_ready(res)

            def on_fail(ex: Exception, fail_status: str, fail_title: str) -> None:
                btn_check.configure(state="normal")
                dialog_status.set("Kiểm tra thất bại.")
                self._finish_background_error(ex, fail_status, fail_title)

            # Dùng lại runner nền để không treo UI.
            self._run_in_background(
                lambda: self._verify_task(original_path, recovered_path),
                on_success,
                busy_status="Đang kiểm tra độ chính xác ảnh...",
                fail_status="Kiểm tra độ chính xác thất bại",
                fail_title="Lỗi kiểm tra",
            )

        btn_check.configure(command=start_check)

    def _after_verify_ready(self, result: tuple[bool, bool, str, str, str, str, str, str, str, str]) -> None:
        """Hiển thị kết quả sau khi kiểm tra độ chính xác ảnh.

        Args:
            result: Tuple gồm cờ giống nhau, hash gốc, hash recovered, đường dẫn gốc, đường dẫn recovered.

        Returns:
            None.
        """

        (
            pixels_equal,
            file_equal,
            sha_original_pixels,
            sha_recovered_pixels,
            sha_original_file,
            sha_recovered_file,
            mode,
            shape,
            original_path,
            recovered_path,
        ) = result

        self._log(f"[VERIFY] Ảnh gốc        : {original_path}")
        self._log(f"[VERIFY] Ảnh recovered  : {recovered_path}")
        self._log(f"[VERIFY] Mode/Shape     : {mode} | {shape}")
        self._log(f"[VERIFY] Pixel-equal    : {pixels_equal}")
        self._log(f"[VERIFY] SHA256 pixel gốc: {sha_original_pixels}")
        self._log(f"[VERIFY] SHA256 pixel rec: {sha_recovered_pixels}")
        self._log(f"[VERIFY] File-equal      : {file_equal}")
        self._log(f"[VERIFY] SHA256 file gốc : {sha_original_file}")
        self._log(f"[VERIFY] SHA256 file rec : {sha_recovered_file}")

        if pixels_equal:
            self.status_var.set("Ảnh recovered giống ảnh gốc 100% (theo pixel)")
            extra = (
                "\n\nLưu ý: File có thể khác nhau do nén/metadata khi lưu PNG/JPG."
                if not file_equal
                else ""
            )
            messagebox.showinfo(
                "Kết quả kiểm tra",
                "Hai ảnh GIỐNG nhau 100% theo dữ liệu pixel.\n"
                f"SHA256 pixel gốc: {sha_original_pixels}\n"
                f"SHA256 pixel rec: {sha_recovered_pixels}"
                + extra,
            )
        else:
            self.status_var.set("Ảnh recovered khác ảnh gốc")
            messagebox.showwarning(
                "Kết quả kiểm tra",
                "Hai ảnh KHÔNG giống nhau theo dữ liệu pixel.\n"
                f"SHA256 pixel gốc: {sha_original_pixels}\n"
                f"SHA256 pixel rec: {sha_recovered_pixels}",
            )


if __name__ == "__main__":
    app = PVOApp()
    app.mainloop()
