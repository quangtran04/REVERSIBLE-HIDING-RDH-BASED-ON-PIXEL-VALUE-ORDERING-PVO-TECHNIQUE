from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
from numpy.typing import NDArray

from pvo_common import (
    META_VERSION,
    default_output_path,
    encode_codes_blob,
    load_image_array,
    save_png,
    text_to_bits,
)


# =============================================================================
# LÝ THUYẾT NỀN TẢNG PVO-RDH (TÓM TẮT)
# -----------------------------------------------------------------------------
# Với một block pixel B = [p1, p2, ..., pn], ta sắp xếp tăng dần:
#   x_(1) <= x_(2) <= ... <= x_(n)
#
# Định nghĩa hai hiệu biên:
#   d_max = x_(n) - x_(n-1)
#   d_min = x_(2) - x_(1)
#
# Quy tắc nhúng cơ bản:
#   1) Nhánh cực đại:
#      - Nếu d_max == 1: có thể nhúng bit b vào cực đại
#          b = 0 -> giữ nguyên x_(n)
#          b = 1 -> tăng x_(n) thêm 1
#      - Nếu d_max > 1: không nhúng bit, dịch +1 để đánh dấu
#
#   2) Nhánh cực tiểu:
#      - Nếu d_min == 1: có thể nhúng bit b vào cực tiểu
#          b = 0 -> giữ nguyên x_(1)
#          b = 1 -> giảm x_(1) đi 1
#      - Nếu d_min > 1: không nhúng bit, dịch -1 để đánh dấu
#
# Để bảo toàn thuận nghịch, mỗi block lưu mã thao tác (codes) trong metadata PNG.
# Khi decode, codes sẽ giúp:
#   - Trích xuất đúng bit payload
#   - Đảo ngược dịch chuyển pixel để khôi phục ảnh gốc
# =============================================================================


@dataclass
class EncodeResult:
    """Kết quả trả về sau khi nhúng thông điệp vào ảnh.

    Attributes:
        output_path: Đường dẫn ảnh stego được tạo ra.
        message_bits: Số bit payload đã nhúng thực tế.
        capacity_bits: Sức chứa tối đa (bit) của ảnh đầu vào.
        used_blocks: Số block có ít nhất một pixel bị thay đổi.
    """

    output_path: str
    message_bits: int
    capacity_bits: int
    used_blocks: int


def _capacity_for_channel(flat: NDArray[np.uint8], block_size: int) -> int:
    """Đếm số bit có thể nhúng trên một kênh ảnh đã làm phẳng.

    Điều kiện đếm theo PVO:
    - Nhánh cực đại nhúng được khi d_max == 1 và giá trị cực đại < 255
    - Nhánh cực tiểu nhúng được khi d_min == 1 và giá trị cực tiểu > 0

    Args:
        flat: Mảng 1 chiều uint8 của một kênh ảnh.
        block_size: Số phần tử trong mỗi block PVO.

    Returns:
        Tổng số bit có thể nhúng cho kênh hiện tại.
    """

    usable = (len(flat) // block_size) * block_size
    if usable == 0:
        return 0

    blocks = flat[:usable].reshape(-1, block_size)
    sorted_vals = np.sort(blocks, axis=1, kind="mergesort").astype(np.int16, copy=False)

    d_max = sorted_vals[:, -1] - sorted_vals[:, -2]
    d_min = sorted_vals[:, 1] - sorted_vals[:, 0]

    max_cap = np.logical_and(d_max == 1, sorted_vals[:, -1] < 255)
    min_cap = np.logical_and(d_min == 1, sorted_vals[:, 0] > 0)
    return int(np.count_nonzero(max_cap) + np.count_nonzero(min_cap))


def _encode_channel(
    flat: NDArray[np.uint8], payload_bits: List[int], bit_idx: int, block_size: int
) -> Tuple[NDArray[np.uint8], bytearray, int, int]:
    """Nhúng payload bit vào một kênh ảnh bằng PVO-RDH.

    Mỗi block lưu hai mã thao tác nén:
    - max_code: thao tác tại cực đại
    - min_code: thao tác tại cực tiểu

    Quy ước mã:
    - 0: không đổi
    - 1: trường hợp nhúng bit 0 (không dịch giá trị)
    - 2: trường hợp nhúng bit 1 (có dịch giá trị)
    - 3: trường hợp không nhúng, chỉ dịch để đánh dấu

    Args:
        flat: Mảng 1 chiều uint8 của kênh ảnh.
        payload_bits: Toàn bộ bit payload cần nhúng.
        bit_idx: Vị trí bắt đầu đọc payload cho kênh này.
        block_size: Số phần tử trong mỗi block PVO.

    Returns:
        Bộ giá trị (stego_flat, codes, bit_idx_moi, used_blocks).
    """

    out = flat.copy()
    blocks = len(flat) // block_size
    codes = bytearray(blocks)
    used_blocks = 0

    for b in range(blocks):
        start = b * block_size
        end = start + block_size
        block = out[start:end].copy()

        # Sắp xếp ổn định là bắt buộc để decode khôi phục đúng thứ tự pixel.
        order = np.argsort(block, kind="stable")
        vals = block[order].astype(np.int16)

        max_code = 0
        min_code = 0
        touched = False

        if bit_idx < len(payload_bits):
            d_max = int(vals[-1]) - int(vals[-2])
            if d_max == 1 and int(vals[-1]) < 255:
                bit = payload_bits[bit_idx]
                bit_idx += 1
                if bit == 1:
                    vals[-1] += 1
                    max_code = 2
                else:
                    max_code = 1
                touched = True
            elif d_max > 1 and int(vals[-1]) < 255:
                vals[-1] += 1
                max_code = 3
                touched = True

        if bit_idx < len(payload_bits):
            d_min = int(vals[1]) - int(vals[0])
            if d_min == 1 and int(vals[0]) > 0:
                bit = payload_bits[bit_idx]
                bit_idx += 1
                if bit == 1:
                    vals[0] -= 1
                    min_code = 2
                else:
                    min_code = 1
                touched = True
            elif d_min > 1 and int(vals[0]) > 0:
                vals[0] -= 1
                min_code = 3
                touched = True

        if touched:
            used_blocks += 1

        block[order] = vals.astype(np.uint8)
        out[start:end] = block
        codes[b] = max_code | (min_code << 2)

    return out, codes, bit_idx, used_blocks


def compute_capacity_from_array(arr: NDArray[np.uint8], block_size: int = 3) -> int:
    """Tính sức chứa bit tối đa trực tiếp từ mảng ảnh.

    Args:
        arr: Mảng ảnh đầu vào, dạng (H, W) hoặc (H, W, C).
        block_size: Số phần tử trong mỗi block PVO.

    Returns:
        Sức chứa bit tối đa có thể nhúng.

    Raises:
        ValueError: Nếu block_size < 3.
    """

    if block_size < 3:
        raise ValueError("block_size phải >= 3.")

    if arr.ndim == 2:
        return _capacity_for_channel(arr.reshape(-1), block_size)

    return sum(
        _capacity_for_channel(arr[:, :, channel].reshape(-1), block_size)
        for channel in range(arr.shape[2])
    )


def compute_capacity(image_path: str, block_size: int = 3) -> int:
    """Đọc ảnh và tính sức chứa bit tối đa theo PVO.

    Args:
        image_path: Đường dẫn ảnh gốc.
        block_size: Số phần tử trong mỗi block PVO.

    Returns:
        Sức chứa tính theo bit.
    """

    _, arr = load_image_array(image_path)
    return compute_capacity_from_array(arr, block_size=block_size)


def _build_meta(
    arr: NDArray[np.uint8],
    mode: str,
    block_size: int,
    channels: int,
    payload_bits: List[int],
    codes_blob: bytes,
    message: str,
) -> Dict[str, Any]:
    """Tạo metadata sẽ được lưu trong PNG text chunk.

    Metadata gồm thông tin khung giải mã và toàn bộ codes để đảo ngược pixel.
    Codes được nén zlib để giảm dung lượng lưu.
    """

    return {
        "version": META_VERSION,
        "mode": mode,
        "shape": list(arr.shape),
        "block_size": block_size,
        "channels": channels,
        "message_bits": len(payload_bits),
        "message_bytes": len(message.encode("utf-8")),
        "codes_b64": encode_codes_blob(codes_blob),
    }


def encode_message(
    image_path: str,
    message: str,
    output_path: str | None = None,
    block_size: int = 3,
) -> EncodeResult:
    """Nhúng chuỗi UTF-8 vào ảnh theo quy trình PVO-RDH thuận nghịch.

    Args:
        image_path: Đường dẫn ảnh gốc (cover image).
        message: Nội dung chuỗi cần giấu.
        output_path: Đường dẫn ảnh stego; nếu None sẽ tự sinh tên.
        block_size: Số phần tử trong mỗi block PVO.

    Returns:
        EncodeResult chứa thống kê quá trình nhúng.

    Raises:
        ValueError: Nếu message rỗng, block_size không hợp lệ hoặc sức chứa không đủ.
    """

    if not message:
        raise ValueError("Thông điệp không được để trống.")
    if block_size < 3:
        raise ValueError("block_size phải >= 3.")

    mode, arr = load_image_array(image_path)
    payload_bits = text_to_bits(message)
    capacity = compute_capacity_from_array(arr, block_size=block_size)

    if len(payload_bits) > capacity:
        raise ValueError(
            f"Thông điệp quá dài: cần {len(payload_bits)} bit, nhưng sức chứa chỉ có {capacity} bit."
        )

    used_blocks = 0

    if arr.ndim == 2:
        stego_flat, codes, bit_idx, used = _encode_channel(
            arr.reshape(-1), payload_bits, 0, block_size
        )
        if bit_idx != len(payload_bits):
            raise ValueError("Không thể nhúng hết payload vào kênh ảnh xám.")
        stego_arr = stego_flat.reshape(arr.shape)
        codes_blob = bytes(codes)
        channels = 1
        used_blocks += used
    else:
        stego_arr = arr.copy()
        bit_idx = 0
        codes_parts: List[bytes] = []

        for c in range(arr.shape[2]):
            stego_flat, codes, bit_idx, used = _encode_channel(
                arr[:, :, c].reshape(-1), payload_bits, bit_idx, block_size
            )
            stego_arr[:, :, c] = stego_flat.reshape(arr.shape[:2])
            codes_parts.append(bytes(codes))
            used_blocks += used

        if bit_idx != len(payload_bits):
            raise ValueError("Không thể nhúng hết payload vào các kênh RGB.")

        codes_blob = b"".join(codes_parts)
        channels = arr.shape[2]

    if output_path is None:
        output_path = default_output_path(image_path, "_stego.png")

    meta = _build_meta(arr, mode, block_size, channels, payload_bits, codes_blob, message)
    save_png(stego_arr, mode, output_path, meta)

    return EncodeResult(
        output_path=output_path,
        message_bits=len(payload_bits),
        capacity_bits=capacity,
        used_blocks=used_blocks,
    )
