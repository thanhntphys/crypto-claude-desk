# Mô hình ngày trên nhóm nghiên cứu

Chạy 18 mục tiêu, chỉ dùng cohort. Phiên bản feature 2. Số mẫu theo thứ tự train, calibration, test, holdout. Cột lỗi dùng Brier cho phân loại và MAE cho hồi quy. Tần suất hoặc trung bình train làm đối chứng. MAE của thời gian tính bằng giờ, các lợi nhuận tính theo tỷ lệ. Số nhỏ hơn tốt hơn. Holdout chưa dùng chấm điểm.

|Target|Phiên bản|Mẫu|Lỗi|Nền|ECE|
|---|---|---|---|---|---|
| down10 | f970896055d9da4f051d | 17936 / 4590 / 4669 / 3243 | 0.195998 | 0.211214 | 0.057695 |
| drawdown | e6b1f0e4c970a6514f79 | 17936 / 4590 / 4669 / 3243 | 0.050847 | 0.061596 | — |
| expected_return | cecce6e1f3e77be3762b | 17936 / 4590 / 4669 / 3243 | 0.078469 | 0.077661 | — |
| false_breakout | b4b083bdd9faf24a3ee7 | 861 / 268 / 184 / 145 | 0.275909 | 0.283047 | 0.179836 |
| mae | f3ee04d7ccc7282988ad | 17936 / 4590 / 4669 / 3243 | 0.053893 | 0.059166 | — |
| mfe | 295a3fb6ae0c3d35c3db | 17936 / 4590 / 4669 / 3243 | 0.067948 | 0.073698 | — |
| profitable | 1b4ab534cc51879bfb3e | 17936 / 4590 / 4669 / 3243 | 0.239848 | 0.243986 | 0.034021 |
| stop_first | 7f66f32e77ddd405da95 | 17936 / 4590 / 4669 / 3243 | 0.222777 | 0.241440 | 0.045131 |
| time_to_target | 3a84fdb7adb5ad468deb | 3782 / 871 / 585 / 661 | 38.814030 | 40.361789 | — |
| tp_first | 04c193fecd5107949de7 | 17936 / 4590 / 4669 / 3243 | 0.084660 | 0.085624 | 0.049033 |
| up10 | 88be1b72ef2529a8696a | 18076 / 4707 / 4784 / 3243 | 0.103957 | 0.114585 | 0.029882 |
| up20 | 5603fce25b7030bd02d0 | 17936 / 4590 / 4669 / 3243 | 0.068087 | 0.074758 | 0.040479 |
| up30 | bd32fd58085c0cf12df7 | 17936 / 4590 / 4669 / 3243 | 0.035979 | 0.037495 | 0.003332 |
| up5 | 43d8efd99823d6695965 | 18146 / 4777 / 4807 / 3266 | 0.130417 | 0.140594 | 0.023791 |
| up50 | 36120b509ffa4ffd0d8e | 17076 / 3978 / 4048 / 3197 | 0.066441 | 0.069168 | 0.044673 |
| x10 | f4f732de6813f882f8cd | 4974 / 0 / 0 / 2415 | — | — | — |
| x2 | 6a76b4f511adfd18ee45 | 14844 / 2355 / 2461 / 3059 | — | — | — |
| x5 | 017f9a75939f06cd9052 | 11496 / 88 / 69 / 2852 | — | — | — |

Chưa duyệt bất kỳ champion nào. x2, x5, x10 không đủ mẫu độc lập. Các quan sát còn lại cũng chồng lấn theo thời gian và mã. Không suy rộng kết quả sang mọi tài sản. Xem [số liệu đầy đủ](HISTORICAL_RESULTS.json) cho reliability bins, PR-AUC, bootstrap, từng nhóm, phiên bản, hệ số và phương án đối chứng. Tệp này chỉ để kiểm toán.
