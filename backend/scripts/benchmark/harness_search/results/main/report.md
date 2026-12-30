# Best-of-4, Harness² và VassilFlow tối ưu trên năm bài đánh giá

Model `gpt-6-luna`, mức suy luận `low`. 5 bài, 15/15 khối đủ mọi nhánh, seed 20261225. Tổng token đã dùng: 23.633.744.

| Nhánh | A | B | C |
| --- | ---: | ---: | ---: |
| Mô tả | Best-of-4: bốn lượt thường, một phiên chọn ẩn danh | Harness² theo Google, k = 1 | VassilFlow tối ưu, tập trung, k = 1 |
| Số kết quả | 15 | 15 | 15 |
| Điểm trung bình | 58,31 | 50,38 | 61,74 |
| Chênh so với A | mốc | -7,93 | 3,43 |
| Thắng, hòa, thua theo bài | mốc | 1, 1, 3 | 4, 0, 1 |
| Tỷ lệ có sản phẩm hợp lệ | 100% | 87% | 100% |
| Tỷ lệ đạt từ 80 điểm | 7% | 27% | 20% |
| Token đến khi có sản phẩm | 329.805 | 738.685 | 383.497 |
| Token toàn vòng | 329.805 | 862.281 | 383.497 |
| Tỷ lệ token so với A | mốc | 2,62 | 1,16 |
| Token cho mỗi kết quả đạt | 4.947.071 | 3.233.554 | 1.917.485 |
| Lượt gọi model | 30,0 | 55,5 | 32,5 |
| Thời gian trung vị, giây | 95 | 173 | 126 |
| Thời gian p95, giây | 686 | 716 | 701 |
| Chi phí USD | 0,012 | 0,033 | 0,016 |
| Điểm trung bình các lượt gốc | 48,89 | 43,37 | 56,32 |
| Lượt tốt nhất biết sau khi chấm (giới hạn lý thuyết) | 65,53 | 66,15 | 67,73 |

## So sánh từng cặp

| Cặp | Chênh điểm | Khoảng 95% | p tốt hơn | p kém hơn | Kết luận theo quy tắc | Tỷ lệ token |
| --- | ---: | --- | ---: | ---: | --- | ---: |
| C-A | 3,43 | -3,9 đến 9,9 | 0,1130 | 0,8880 | chưa thấy khác biệt | 1,16 |
| B-A | -7,93 | -23,5 đến 6,9 | 0,9363 | 0,0641 | chưa thấy khác biệt | 2,62 |
| C-B | 11,36 | -2,4 đến 26,7 | 0,0170 | 0,9832 | tốt hơn | 0,45 |

Quy tắc: chênh từ 5 điểm và p không quá 0,05. “Chưa thấy khác biệt” không chứng minh hai bên bằng nhau.

## Điểm từng bài

| Bài | A | B | C |
| --- | --- | --- | --- |
| audit | 77,9; 63,5; 63,5 | 46,2; 43,3; 66,3 | 72,1; 54,8; 54,8 |
| proof | 78,9; 73,7; 89,5 | 68,4; 84,2; 68,4 | 78,9; 84,2; 100,0 |
| payroll | 44,6; 42,9; 41,1 | 0,0 (không giao); 32,1; 0,0 (không giao) | 51,8; 42,9; 44,6 |
| rota | 16,0; 32,8; 29,4 | 51,3; 6,7; 22,7 | 42,9; 26,1; 37,8 |
| bills | 72,5; 74,5; 73,9 | 86,3; 87,6; 92,2 | 74,5; 81,0; 79,7 |

## Token theo vai trò, trung bình một yêu cầu

| Nhánh | Vai trò | Phiên | Lượt gọi | Token | Đọc từ bộ nhớ đệm |
| --- | --- | ---: | ---: | ---: | ---: |
| A | executor | 4,0 | 24,5 | 287.020 | 255.532 |
| A | select | 0,9 | 5,5 | 42.785 | 23.907 |
| B | compose | 1,0 | 8,6 | 195.002 | 136.467 |
| B | dom | 1,0 | 7,3 | 124.839 | 107.845 |
| B | executor | 4,0 | 26,2 | 298.937 | 248.620 |
| B | inv | 1,0 | 7,3 | 119.907 | 104.750 |
| B | reflect | 0,9 | 6,1 | 123.596 | 80.839 |
| C | compose | 1,0 | 7,6 | 118.806 | 87.479 |
| C | executor | 3,0 | 19,1 | 221.569 | 191.006 |
| C | select | 0,9 | 5,7 | 43.122 | 26.761 |

## Độ tin cậy của số liệu

- A: cách chọn {'selector': 14, 'only_valid': 1}, nguồn được chọn {'base': 15}; 0 kết quả có sổ token lệch với máy chủ, 0 thiếu số liệu, 0 lần đổi model hoặc mức suy luận.
- B: cách chọn {'trivial': 13, 'none': 2}, nguồn được chọn {'edited': 13, 'None': 2}; 0 kết quả có sổ token lệch với máy chủ, 0 thiếu số liệu, 0 lần đổi model hoặc mức suy luận.
- C: cách chọn {'selector': 14, 'only_valid': 1}, nguồn được chọn {'base': 11, 'edited': 4}; 0 kết quả có sổ token lệch với máy chủ, 0 thiếu số liệu, 0 lần đổi model hoặc mức suy luận.
- Lượt hỏng do hạ tầng, đã chạy lại theo quy tắc: 0. Khối thiếu nhánh nên không tính: 0.
