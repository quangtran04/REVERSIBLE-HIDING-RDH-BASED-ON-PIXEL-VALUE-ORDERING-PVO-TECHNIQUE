# RDH-PVO Demo (Python)

Dự án mẫu cho đề tài giấu tin thuận nghịch bằng PVO (Pixel Value Ordering).

Phiên bản này sử dụng lại cơ chế **metadata PNG** để đảm bảo:
- Trích xuất đúng thông điệp
- Khôi phục ảnh gốc theo đúng nguyên lý thuận nghịch (reversible)

## 1) Cấu trúc

- `pvo_encode.py`: lõi giấu tin (encode) + tính sức chứa
- `pvo_decode.py`: lõi trích xuất tin (decode) + khôi phục ảnh gốc
- `pvo_common.py`: hàm dùng chung (bit/metadata/đọc-ghi ảnh)
- `pvo_rdh.py`: file facade + CLI
- `app.py`: giao diện desktop Tkinter
- `requirements.txt`: thư viện cần cài

## 2) Cài đặt

```bash
pip install -r requirements.txt
```

## 3) Chạy giao diện

```bash
python app.py
```

## 4) Chạy bằng dòng lệnh

### Tính sức chứa

```bash
python pvo_rdh.py capacity -i input.png -b 3
```

### Mã hóa

```bash
python pvo_rdh.py encode -i input.png -m "Noi dung can giau" -o output_stego.png -b 3
```

### Giải mã

```bash
python pvo_rdh.py decode -i output_stego.png -o recovered.png
```

### Kiểm tra giống nhau 100% (theo pixel)

```bash
python pvo_rdh.py verify -a input.png -r recovered.png
```

Lưu ý: Hai file ảnh có thể **khác nhau theo dữ liệu nhị phân** (SHA-256 file khác) do cách nén PNG/JPG hoặc metadata,
nhưng vẫn có thể **giống nhau 100% theo dữ liệu pixel** (đúng ý nghĩa khôi phục ảnh gốc trong RDH).

## 5) Nguyên lý metadata trong bản thuận nghịch

Khi encode:
- Thuật toán PVO xử lý từng block và tạo mã thao tác cho 2 nhánh (cực đại/cực tiểu)
- Toàn bộ mã thao tác block được nén `zlib`, mã hóa `base64`
- Metadata được nhúng vào PNG text chunk với key `PVO_RDH_META`

Khi decode:
- Đọc metadata để lấy `block_size`, `message_bits`, và `codes_b64`
- Giải nén `codes_b64`, đi qua từng block để:
  - Trích bit thông điệp
  - Đảo ngược dịch chuyển pixel
- Kết quả: thu lại thông điệp và ảnh recovered

### Ví dụ tính toán giải mã 1 block

Giả sử `block_size = 3`, sau khi sắp xếp block ta có `[x1, x2, x3]`.

1. Trường hợp nhánh max có bit (max_code = 2)
- Ảnh gốc: `[10, 20, 21]`, vì `d_max = 1` nên encode có thể nhúng bit.
- Nếu bit nhúng là `1`, encode tăng `x3` lên 1 -> stego thành `[10, 20, 22]`.
- Decode đọc `max_code = 2`:
  - Trích được bit `1`.
  - Hoàn nguyên `x3 = 22 - 1 = 21`.

2. Trường hợp nhánh min không có bit, chỉ dịch đánh dấu (min_code = 3)
- Ảnh gốc: `[50, 53, 70]`, `d_min = 3 > 1` nên không nhúng bit ở min.
- Encode dịch `x1` xuống 1 để đánh dấu -> stego `[49, 53, 70]`.
- Decode đọc `min_code = 3`:
  - Không trích bit.
  - Chỉ hoàn nguyên `x1 = 49 + 1 = 50`.

3. Cách check một nhánh/pixel có mang tin hay không
- Dựa theo code lưu trong metadata của block đó:
  - `1` hoặc `2`: nhánh có chứa bit payload.
  - `3`: nhánh chỉ dịch đánh dấu, không chứa bit.
  - `0`: nhánh không bị thay đổi.
- Lưu ý: chỉ nhìn giá trị pixel stego đơn lẻ thì không thể kết luận chắc chắn có mang tin hay không; phải đối chiếu với code metadata.

## 6) Sơ đồ Luồng Encode/Decode

### Luồng Encode (PVO-RDH có metadata)

```mermaid
flowchart TD
    A[Ảnh gốc + Thông điệp UTF-8] --> B[encode_message trong pvo_encode.py]
    B --> C[Tính d_max, d_min theo block]
    C --> D[Nhúng bit vào nhánh max/min và sinh code block]
    D --> E[Nén codes bằng zlib + base64]
    E --> F[Lưu metadata vào PNG text chunk]
    F --> G[Ảnh stego PNG]
```

### Luồng Decode (trích xuất + khôi phục)

```mermaid
flowchart TD
    A[Ảnh stego PNG] --> B[Đọc metadata PVO_RDH_META]
    B --> C[Giải nén codes block]
    C --> D[Trích bit theo max/min code]
    D --> E[Đảo dịch pixel theo code để khôi phục ảnh gốc]
    E --> F[bits_to_text UTF-8]
    F --> G[Thông điệp + Ảnh recovered]
```
