from __future__ import annotations

import base64
import json
import os
import zlib
from typing import Any, Dict, List, Tuple

import numpy as np
from numpy.typing import NDArray
from PIL import Image, PngImagePlugin

UInt8Array = NDArray[np.uint8]

# Khóa metadata và phiên bản phải giữ ổn định để ảnh stego cũ vẫn giải mã được.
META_KEY = "PVO_RDH_META"
META_VERSION = "pvo-rdh-v1"


def text_to_bits(text: str) -> List[int]:
    """Chuyển chuỗi UTF-8 thành danh sách bit.

    Args:
        text: Chuỗi đầu vào sẽ được mã hóa theo chuẩn UTF-8.

    Returns:
        Danh sách số nguyên bit (0/1) theo thứ tự bit cao đến bit thấp (MSB-first).
    """

    data = text.encode("utf-8")
    bits: List[int] = []
    for byte in data:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    return bits


def bits_to_text(bits: List[int]) -> str:
    """Chuyển danh sách bit về chuỗi UTF-8.

    Args:
        bits: Danh sách bit, độ dài bắt buộc chia hết cho 8.

    Returns:
        Chuỗi giải mã UTF-8.

    Raises:
        ValueError: Nếu số lượng bit không chia hết cho 8.
        UnicodeDecodeError: Nếu bytes tạo ra không hợp lệ theo UTF-8.
    """

    if not bits:
        return ""
    if len(bits) % 8 != 0:
        raise ValueError("Độ dài chuỗi bit phải chia hết cho 8.")

    data = bytearray()
    for idx in range(0, len(bits), 8):
        value = 0
        for bit in bits[idx : idx + 8]:
            value = (value << 1) | bit
        data.append(value)
    return data.decode("utf-8", errors="strict")


def normalize_mode(mode: str) -> str:
    """Chuẩn hóa mode ảnh để thuật toán luôn xử lý trên L hoặc RGB.

    Args:
        mode: Mode ảnh gốc do PIL đọc được.

    Returns:
        "L" nếu ảnh grayscale, ngược lại trả về "RGB".
    """

    return "RGB" if mode not in ("L", "RGB") else mode


def load_image_array(image_path: str, force_mode: str | None = None) -> Tuple[str, UInt8Array]:
    """Đọc ảnh từ đĩa và trả về mode chuẩn hóa cùng mảng uint8.

    Args:
        image_path: Đường dẫn ảnh cần đọc.
        force_mode: Mode ép buộc; nếu None sẽ tự chuẩn hóa mode.

    Returns:
        Bộ đôi (mode, mảng numpy).
    """

    with Image.open(image_path) as img:
        mode = force_mode if force_mode is not None else normalize_mode(img.mode)
        arr = np.array(img.convert(mode), dtype=np.uint8)
    return mode, arr


def default_output_path(input_path: str, suffix: str) -> str:
    """Tạo đường dẫn file đầu ra bằng cách ghép hậu tố trước phần mở rộng.

    Args:
        input_path: Đường dẫn file nguồn.
        suffix: Hậu tố mới, ví dụ "_stego.png".

    Returns:
        Đường dẫn đầu ra đã suy ra.
    """

    base, _ = os.path.splitext(input_path)
    return f"{base}{suffix}"


def pack_meta(meta: Dict[str, Any]) -> str:
    """Nén và mã hóa metadata dictionary thành chuỗi base64.

    Args:
        meta: Metadata cần tuần tự hóa.

    Returns:
        Chuỗi base64 chứa JSON đã nén zlib.
    """

    raw = json.dumps(meta, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(zlib.compress(raw, level=9)).decode("ascii")


def unpack_meta(payload: str) -> Dict[str, Any]:
    """Giải mã và giải nén metadata từ PNG text chunk.

    Args:
        payload: Chuỗi base64 được tạo bởi pack_meta().

    Returns:
        Metadata dạng dictionary.
    """

    raw = zlib.decompress(base64.b64decode(payload.encode("ascii")))
    return json.loads(raw.decode("utf-8"))


def encode_codes_blob(codes_blob: bytes) -> str:
    """Mã hóa khối bytes mã thao tác block thành chuỗi gọn để lưu metadata.

    Args:
        codes_blob: Dữ liệu bytes chứa mã thao tác đã pack theo block.

    Returns:
        Chuỗi base64 nén zlib phù hợp để nhúng vào JSON metadata.
    """

    return base64.b64encode(zlib.compress(codes_blob, level=9)).decode("ascii")


def decode_codes_blob(payload: str) -> bytes:
    """Giải mã payload mã thao tác về bytes gốc.

    Args:
        payload: Chuỗi base64 nén do encode_codes_blob() tạo ra.

    Returns:
        Dữ liệu bytes mã thao tác ban đầu.
    """

    return zlib.decompress(base64.b64decode(payload.encode("ascii")))


def save_png(
    image_array: UInt8Array,
    mode: str,
    output_path: str,
    meta: Dict[str, Any] | None = None,
) -> None:
    """Lưu ảnh PNG và tùy chọn nhúng metadata RDH vào text chunk.

    Args:
        image_array: Ma trận ảnh cần lưu.
        mode: Mode PIL, kỳ vọng "L" hoặc "RGB".
        output_path: Đường dẫn lưu ảnh.
        meta: Metadata tùy chọn. Nếu None sẽ lưu ảnh không kèm metadata.

    Returns:
        None.
    """

    pil_out = Image.fromarray(image_array, mode=mode)
    if meta is None:
        pil_out.save(output_path, format="PNG")
        return

    pnginfo = PngImagePlugin.PngInfo()
    pnginfo.add_text(META_KEY, pack_meta(meta))
    pil_out.save(output_path, format="PNG", pnginfo=pnginfo)
