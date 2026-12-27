# Kiến trúc Discovery

```mermaid
flowchart LR
  A[REST, WS, JSONL] --> B[(bars, universe, context)]
  B --> C[scan.snapshot]
  C --> D[features, detectors, regime]
  D --> E[models.infer]
  E --> F[agents.fuse, lifecycle]
  F --> G[risk.approve, veto]
  G --> H[(decision, analysis, due)]
  H --> I[paper.submit, advance]
  I --> J[(order, fill)]
  H --> K[monitor.reconcile]
  K --> L[(outcome, missed, reports)]
  B --> M[backtest, models.fit]
  M --> N[(experiment, challenger)]
  N --> O[manual review]
  O --> E
  L --> P[FastAPI, Next.js]
  H --> P
  J --> P
```

Một tiến trình worker có luồng REST toàn thị trường, luồng WebSocket và vòng theo dõi. Mỗi luồng mở kết nối SQLite riêng. Mỗi lượt quét đọc các bản ghi đã có ở mốc t, chuẩn hóa theo nhóm tài sản cùng lượt, chấm điểm rồi ghi quyết định, hàng đợi và lệnh trong một giao dịch. Lỗi ghi sẽ rollback. Dữ liệu REST bị lỗi giữ nguyên các bản ghi hợp lệ trước đó, ghi health và thử lại theo lịch.

API chạy độc lập. Next.js đọc qua server component, dùng allowlist đường dẫn và React escape văn bản. Các agent Claude đọc đầu ra CLI bằng công cụ có sẵn. Không có kênh cho LLM sửa rule hoặc ký lệnh. Tất cả mô-đun Python ở discovery/. Giới hạn và phép thử xem [Testing](TESTING.md) và [Known limitations](KNOWN_LIMITATIONS.md).
