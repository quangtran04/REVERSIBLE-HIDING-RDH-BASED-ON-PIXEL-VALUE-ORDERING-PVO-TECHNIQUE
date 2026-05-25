from __future__ import annotations

import hashlib
import os

from pvo_decode import DecodeResult, decode_message
from pvo_encode import EncodeResult, compute_capacity, compute_capacity_from_array, encode_message
from pvo_common import load_image_array

__all__ = [
    "EncodeResult",
    "DecodeResult",
    "compute_capacity",
    "compute_capacity_from_array",
    "encode_message",
    "decode_message",
]


def _sha256_of_file(file_path: str) -> str:
    """Tính SHA-256 cho một tệp theo kiểu đọc theo khối."""

    digest = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _files_equal_byte_by_byte(file_a: str, file_b: str) -> bool:
    """So sánh hai tệp theo từng byte."""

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


def _sha256_of_pixels(mode: str, arr) -> str:
    """Tính SHA-256 dựa trên dữ liệu pixel (không phụ thuộc encoder PNG/JPG)."""

    digest = hashlib.sha256()
    digest.update(mode.encode("ascii"))
    digest.update(str(tuple(arr.shape)).encode("ascii"))
    digest.update(arr.tobytes(order="C"))
    return digest.hexdigest()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Giấu tin thuận nghịch (RDH) với phương pháp PVO cơ bản.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    enc = sub.add_parser("encode", help="Nhúng chuỗi văn bản vào ảnh")
    enc.add_argument("-i", "--input", required=True, help="Đường dẫn ảnh gốc")
    enc.add_argument("-m", "--message", required=True, help="Thông điệp cần giấu")
    enc.add_argument("-o", "--output", default=None, help="Đường dẫn ảnh stego PNG")
    enc.add_argument("-b", "--block-size", type=int, default=3, help="Kích thước block PVO")

    dec = sub.add_parser("decode", help="Trích xuất thông điệp từ ảnh stego")
    dec.add_argument("-i", "--input", required=True, help="Đường dẫn ảnh stego PNG")
    dec.add_argument("-o", "--output", default=None, help="Đường dẫn ảnh đầu ra sau giải mã")

    cap = sub.add_parser("capacity", help="Tính sức chứa bit có thể nhúng")
    cap.add_argument("-i", "--input", required=True, help="Đường dẫn ảnh đầu vào")
    cap.add_argument("-b", "--block-size", type=int, default=3, help="Kích thước block PVO")

    ver = sub.add_parser("verify", help="Kiem tra hai anh co giong nhau 100%% theo byte")
    ver.add_argument("-a", "--original", required=True, help="Đường dẫn ảnh gốc")
    ver.add_argument("-r", "--recovered", required=True, help="Đường dẫn ảnh khôi phục/đã giải mã")

    args = parser.parse_args()

    if args.cmd == "encode":
        result = encode_message(args.input, args.message, args.output, args.block_size)
        print(
            f"Saved: {result.output_path} | used {result.message_bits}/{result.capacity_bits} bits | touched blocks: {result.used_blocks}"
        )
    elif args.cmd == "decode":
        result = decode_message(args.input, args.output)
        print(f"Message: {result.message}")
        print(f"Recovered image: {result.recovered_image_path}")
    elif args.cmd == "capacity":
        print(compute_capacity(args.input, args.block_size))
    elif args.cmd == "verify":
        sha_original_file = _sha256_of_file(args.original)
        sha_recovered_file = _sha256_of_file(args.recovered)
        file_equal = _files_equal_byte_by_byte(args.original, args.recovered)

        mode_o, arr_o = load_image_array(args.original)
        _, arr_r = load_image_array(args.recovered, force_mode=mode_o)

        pixels_equal = arr_o.shape == arr_r.shape and (arr_o == arr_r).all()
        sha_original_pixels = _sha256_of_pixels(mode_o, arr_o)
        sha_recovered_pixels = _sha256_of_pixels(mode_o, arr_r)

        print(f"Mode/Shape          : {mode_o} | {tuple(arr_o.shape)}")
        print(f"SHA256 pixels orig  : {sha_original_pixels}")
        print(f"SHA256 pixels recov : {sha_recovered_pixels}")
        print(f"Pixel-by-pixel equal: {pixels_equal}")
        print(f"SHA256 file original : {sha_original_file}")
        print(f"SHA256 file recovered: {sha_recovered_file}")
        print(f"Byte-by-byte equal   : {file_equal}")

        if pixels_equal:
            print("Ket luan: Hai anh giong nhau 100% theo pixel (dung nghia khoi phuc anh goc).")
            if not file_equal:
                print("Ghi chu: File co the khac nhau do nen/metadata khi luu PNG/JPG.")
        else:
            print("Ket luan: Hai anh KHONG giong nhau theo pixel.")
