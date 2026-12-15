# 人工复核队列

逐行填写 `review`：

- `answer_equivalent`：预测答案与标准答案是否语义等价；拒答题可留空。
- `quote_supported`：引文是否被所声称的版本/条款支持；拒答题可留空。
- `review_seconds`：本题复核耗时（秒）。
- `reviewer`：复核人代号。
- `notes`：理由或争议说明。

完成后运行 `review.py apply`。自动评分会保留，语义复核单独报告。
