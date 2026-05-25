from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Tuple

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from pvo_common import (
    META_KEY,
    META_VERSION,
    bits_to_text,
    decode_codes_blob,
    default_output_path,
    save_png,
    unpack_meta,
)


# =============================================================================
# NGUYÊN LÝ GIẢI MÃ + KHÔI PHỤC ẢNH GỐC (PVO-RDH CÓ METADATA)
# -----------------------------------------------------------------------------
# Mỗi block có 2 nhánh thao tác:
#   - Nhánh cực đại (max): liên quan bit nhúng thứ nhất trong block
#   - Nhánh cực tiểu (min): liên quan bit nhúng thứ hai trong block
#
# Trong encode, mỗi nhánh được gán một mã (code) và lưu vào metadata:
#   0: không thao tác
#   1: nhúng bit 0 (không dịch)
#   2: nhúng bit 1 (dịch cực trị 1 đơn vị)
#   3: không nhúng, chỉ dịch để đánh dấu vùng khả dụng
#
# Decode đi theo đúng "thứ tự ngược" của encode:
#   1) Đọc max_code -> trích bit max (nếu có) -> đảo dịch max
#   2) Đọc min_code -> trích bit min (nếu có) -> đảo dịch min
#
# Lý do phải xử lý đúng thứ tự:
#   Nhánh min có thể phụ thuộc trạng thái block sau khi max đã được hoàn nguyên.
#
# VÍ DỤ TÍNH TOÁN CHI TIẾT 1 BLOCK (block_size = 3)
# -----------------------------------------------------------------------------
# Gọi block sau sắp xếp là [x1, x2, x3] với x1 <= x2 <= x3.
#
# 1) Ví dụ nhúng/tháo bit ở nhánh max (max_code = 2)
#    - Trước encode (gốc): [10, 20, 21] => d_max = 21 - 20 = 1
#    - Cần nhúng bit 1 ở nhánh max => tăng x3 thêm 1
#    - Sau encode (stego): [10, 20, 22], metadata lưu max_code = 2
#
#    Khi decode:
#    - Thấy max_code = 2 => trích bit '1'
#    - Đảo dịch: x3 = 22 - 1 = 21
#    - Block quay lại [10, 20, 21] (đúng ảnh gốc ở nhánh max)
#
# 2) Ví dụ nhánh min chỉ dịch đánh dấu, không mang bit (min_code = 3)
#    - Trước encode (gốc): [50, 53, 70] => d_min = 53 - 50 = 3 (>1)
#    - Vì d_min > 1 nên không đủ điều kiện nhúng bit tại min
#    - Encode dịch x1 xuống 1 đơn vị để đánh dấu: [49, 53, 70]
#    - Metadata lưu min_code = 3
#
#    Khi decode:
#    - Thấy min_code = 3 => KHÔNG trích bit
#    - Chỉ đảo dịch: x1 = 49 + 1 = 50
#    - Block quay lại [50, 53, 70]
#
# 3) Làm sao biết pixel/block có giấu tin hay không?
#    - Không thể kết luận chắc chắn chỉ từ giá trị pixel hiện tại.
#    - Quyết định dựa trên code lưu trong metadata cho từng nhánh:
#      + code = 1 hoặc 2: nhánh đó có mang 1 bit thông điệp
#      + code = 3: nhánh đó chỉ dịch đánh dấu, không mang bit
#      + code = 0: nhánh đó không bị tác động
#
# 4) Nếu cần kiểm tra "pixel này có chứa tin không" trong thực thi:
#    - Ta kiểm tra nhánh mà pixel đó thuộc (cực đại hay cực tiểu trong block đã sắp xếp)
#    - Sau đó đọc max_code/min_code tương ứng
#    - Chỉ code 1 hoặc 2 mới được tính là vị trí chứa bit payload
# =============================================================================


@dataclass
class DecodeResult:
    """Kết quả trả về sau khi trích xuất thông điệp và khôi phục ảnh.

    Attributes:
        message: Chuỗi thông điệp đã trích xuất.
        recovered_image_path: Đường dẫn ảnh gốc đã khôi phục.
    """

    message: str
    recovered_image_path: str


def _extract_bits_and_recover_channel(
    stego_flat: NDArray[np.uint8],
    codes: bytes,
    block_size: int,
    message_bits: int,
) -> Tuple[List[int], NDArray[np.uint8]]:
    """Trích xuất bit payload và hoàn nguyên một kênh ảnh theo codes.

    Args:
        stego_flat: Mảng 1 chiều uint8 của kênh stego.
        codes: Mã thao tác theo block (2 nhánh/block, nén thành 1 byte/block).
        block_size: Kích thước block PVO đã dùng lúc encode.
        message_bits: Số bit cần trích xuất thực tế.

    Returns:
        Bộ (bits, recovered_flat):
        - bits: danh sách bit payload trích xuất được.
        - recovered_flat: kênh đã phục hồi về trạng thái trước nhúng.
    """

    out = stego_flat.copy()
    bits: List[int] = []

    blocks = len(out) // block_size
    for b in range(blocks):
        start = b * block_size
        end = start + block_size

        block = out[start:end].copy()
        order = np.argsort(block, kind="stable")
        vals = block[order].astype(np.int16)

        code = codes[b] if b < len(codes) else 0
        max_code = code & 0b11
        min_code = (code >> 2) & 0b11

        # max_code/min_code chính là "cờ trạng thái" để biết nhánh có mang tin hay không:
        # - 1,2: có bit payload
        # - 3: chỉ dịch đánh dấu
        # - 0: không tác động

        # Bước 1: trích bit từ nhánh max và đảo dịch max nếu cần.
        if max_code == 1:
            if len(bits) < message_bits:
                bits.append(0)
        elif max_code == 2:
            if len(bits) < message_bits:
                bits.append(1)
            vals[-1] -= 1
        elif max_code == 3:
            vals[-1] -= 1

        # Bước 2: trích bit từ nhánh min và đảo dịch min nếu cần.
        if min_code == 1:
            if len(bits) < message_bits:
                bits.append(0)
        elif min_code == 2:
            if len(bits) < message_bits:
                bits.append(1)
            vals[0] += 1
        elif min_code == 3:
            vals[0] += 1

        block[order] = np.clip(vals, 0, 255).astype(np.uint8)
        out[start:end] = block

        if len(bits) >= message_bits:
            # Đã trích đủ bit, nhưng vẫn tiếp tục hoàn nguyên toàn bộ ảnh.
            continue

    return bits[:message_bits], out


def _read_meta(stego_path: str) -> dict[str, Any]:
    """Đọc metadata RDH từ PNG text chunk.

    Args:
        stego_path: Đường dẫn ảnh stego PNG.

    Returns:
        Metadata dạng dict.

    Raises:
        ValueError: Nếu thiếu metadata hoặc sai định dạng phiên bản.
    """

    with Image.open(stego_path) as img:
        payload = img.info.get(META_KEY)

    if payload is None:
        raise ValueError("Không tìm thấy metadata RDH trong ảnh stego.")

    meta = unpack_meta(payload)
    if meta.get("version") != META_VERSION:
        raise ValueError("Không tương thích phiên bản metadata.")
    return meta


def decode_message(stego_path: str, recovered_image_path: str | None = None) -> DecodeResult:
    """Giải mã thông điệp từ ảnh stego và phục hồi ảnh gốc.

    Quy trình:
    1. Đọc metadata (shape, block_size, message_bits, codes_b64).
    2. Trích xuất bit thông điệp theo codes và hoàn nguyên từng kênh.
    3. Chuyển bit -> UTF-8 string.
    4. Lưu recovered image.

    Args:
        stego_path: Đường dẫn ảnh stego PNG.
        recovered_image_path: Đường dẫn ảnh gốc phục hồi; nếu None sẽ tự sinh tên.

    Returns:
        DecodeResult chứa message và ảnh đã khôi phục.
    """

    meta = _read_meta(stego_path)
    block_size = int(meta["block_size"])
    message_bits = int(meta["message_bits"])

    if message_bits < 0:
        raise ValueError("message_bits trong metadata không hợp lệ.")

    with Image.open(stego_path) as img:
        mode = meta.get("mode", img.mode)
        mode = "L" if mode == "L" else "RGB"
        stego_arr = np.array(img.convert(mode), dtype=np.uint8)

    codes_blob = decode_codes_blob(meta["codes_b64"])

    if stego_arr.ndim == 2:
        channel_len_blocks = stego_arr.size // block_size
        channel_codes = codes_blob[:channel_len_blocks]
        bits, recovered_flat = _extract_bits_and_recover_channel(
            stego_arr.reshape(-1),
            channel_codes,
            block_size,
            message_bits,
        )
        recovered_arr = recovered_flat.reshape(stego_arr.shape)
    else:
        h, w, c = stego_arr.shape
        blocks_per_channel = (h * w) // block_size

        recovered_arr = stego_arr.copy()
        bits_all: List[int] = []

        offset = 0
        for ch in range(c):
            ch_codes = codes_blob[offset : offset + blocks_per_channel]
            offset += blocks_per_channel

            ch_bits, recovered_flat = _extract_bits_and_recover_channel(
                stego_arr[:, :, ch].reshape(-1),
                ch_codes,
                block_size,
                message_bits - len(bits_all),
            )
            bits_all.extend(ch_bits)
            recovered_arr[:, :, ch] = recovered_flat.reshape((h, w))

        bits = bits_all[:message_bits]

    message = bits_to_text(bits)

    if recovered_image_path is None:
        recovered_image_path = default_output_path(stego_path, "_recovered.png")

    save_png(recovered_arr, mode, recovered_image_path)
    return DecodeResult(message=message, recovered_image_path=recovered_image_path)
