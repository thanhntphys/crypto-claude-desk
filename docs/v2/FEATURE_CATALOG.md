# Danh mục đặc trưng

Sinh từ technical và các công thức bổ sung. Chạy `make features TF=1h` để lấy metadata JSON. n mặc định 20, c là close, h high, low đáy, v volume, tr true range, atr là Wilder 14, res và support là cực trị cửa sổ trước. rank theo phân vị. Cửa sổ scanner 200 nến, các kỳ dài hơn thiếu khi không có lịch sử. Giá trị vô hạn và NaN bị loại. Chỉ dùng nến đã đóng, có sẵn tại thời điểm quyết định.

|Tên|Công thức|
|---|---|
|above_ma|`c / mean - 1`|
|absorption|`ratio(delta.abs(), v) / (ret.abs() + 1e-06)`|
|accumulation|`ratio(flow.rolling(n).sum(), v.rolling(n).sum())`|
|ad|`flow.rolling(n).sum()`|
|aggression|`ratio(delta, v)`|
|alignment|`ema(c, 12) / ema(c, 26) - 1`|
|ath_distance|`c / h.cummax() - 1`|
|atl_distance|`c / low.cummin() - 1`|
|atr|`atr`|
|atr_pct|`atr / c`|
|atr_rank|`rank(atr / c)`|
|base_bars|`length`|
|base_break|`length.shift() * (c > res)`|
|base_days|`length * TF[tf] / 86400`|
|bb_rank|`rank(width)`|
|bb_width|`width`|
|breakout|`c / res - 1`|
|cmf|`ratio(flow.rolling(n).sum(), v.rolling(n).sum())`|
|compression|`(res - support) / mean`|
|contraction|`vol / vol.shift(n) - 1`|
|cvd_delta|`cvd.diff()`|
|cvd_divergence|`cvd.diff() * ret`|
|ema_slope|`ema(c, n).pct_change(3)`|
|expansion|`ratio(tr, tr.rolling(14).mean())`|
|higher_high|`h.diff()`|
|higher_low|`low.diff()`|
|imbalance|`(bids-asks)/(bids+asks)`|
|keltner|`3 * atr / mean - width`|
|log_return|`np.log(c / prev)`|
|macd|`trend`|
|macd_hist|`trend - ema(trend, 9)`|
|momentum_accel|`ret.diff()`|
|obv|`(np.sign(c.diff()) * v).rolling(n).sum()`|
|price|`c`|
|quote|`x.q`|
|rank|`empirical CDF of ret_24h`|
|resistance|`c / res - 1`|
|ret|`ret`|
|ret_1440h|`close / close(t-1440h) - 1`|
|ret_168h|`close / close(t-168h) - 1`|
|ret_1h|`close / close(t-1h) - 1`|
|ret_2160h|`close / close(t-2160h) - 1`|
|ret_24h|`close / close(t-24h) - 1`|
|ret_336h|`close / close(t-336h) - 1`|
|ret_4h|`close / close(t-4h) - 1`|
|ret_720h|`close / close(t-720h) - 1`|
|ret_72h|`close / close(t-72h) - 1`|
|retest|`((prev > res.shift()) & (low <= res.shift() * 1.01) & (c >= res.shift())).astype(float)`|
|roc|`c.pct_change(10)`|
|rs_btc|`ret_24h - BTC.ret_24h`|
|rs_eth|`ret_24h - ETH.ret_24h`|
|rs_sector|`ret_24h - sector`|
|rsi|`wilder_rsi(c, 14)`|
|rvol|`ratio(v, mean_v)`|
|spot_cvd|`cvd`|
|support|`c / support - 1`|
|taker_buy|`buy`|
|taker_ratio|`ratio(buy, v - buy)`|
|taker_sell|`v - buy`|
|trade_count|`x.trades`|
|trend_accel|`trend.diff() / c`|
|turnover|`volume24 / cap`|
|valuation|`fdv / cap`|
|vol_rank|`rank(vol)`|
|volatility|`vol`|
|volume24|`sum(quote,24h)`|
|volume_accel|`v.pct_change().diff()`|
|volume_break|`v / v.shift().rolling(n).max() - 1`|
|volume_divergence|`ret.rolling(n).corr(v.pct_change())`|
|volume_growth|`volume24 / previous_volume24 - 1`|
|volume_percentile|`rank(v)`|
|volume_z|`ratio(v - mean_v, v.shift().rolling(n).std())`|
|vwap_dev|`c / ratio(((c + h + low) / 3 * v).rolling(n).sum(), v.rolling(n).sum()) - 1`|

context bổ sung giá trị từ nguồn đã xác minh, delta, tỷ lệ thay đổi, gia tốc và phân vị theo các lần quan sát cùng nguồn. Độ sâu là tổng giá trị hai phía, concentration là tỷ trọng lệnh lớn nhất, impact là proxy 1.000 USD chia độ sâu. smart chỉ bật khi whale_net, CMF và Spot CVD cùng dương. Thiếu trường không suy ra tín hiệu. ATH và ATL chỉ trong lịch sử đã nạp. Chu kỳ thay đổi của OI phụ thuộc nhịp lấy mẫu.
