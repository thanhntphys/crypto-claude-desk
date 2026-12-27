export const views: Record<string, [string,string]> = {
  overview: ["Toàn thị trường","market/overview"],
  scanner: ["Quét cơ hội","scanner/opportunities"],
  top: ["Dự báo tăng 10%","scanner/top"],
  early: ["Động lượng sớm","scanner/early-momentum"],
  volume: ["Khối lượng bất thường","scanner/volume-anomalies"],
  smart: ["Smart Money","scanner/smart-money"],
  squeeze: ["Short squeeze","scanner/short-squeeze"],
  sectors: ["Luân chuyển ngành","market/sectors"],
  growth: ["MultiBagger","scanner/multibagger"],
  watch: ["Theo dõi","watchlist"],
  signals: ["Tín hiệu","signals"],
  trades: ["Lệnh mô phỏng","paper-trades"],
  rejected: ["Đã từ chối","rejected-opportunities"],
  missed: ["Bỏ lỡ","missed-opportunities"],
  portfolio: ["Danh mục","portfolio"],
  risk: ["Rủi ro","risk"],
  backtest: ["Backtest","backtests"],
  models: ["Hiệu suất ML","models/performance"],
  agents: ["Phân tích agent","analysis"],
  health: ["Sức khỏe hệ thống","health"],
  config: ["Cấu hình","configuration"],
  daily: ["Hằng ngày","reports/daily"],
  weekly: ["Hằng tuần","reports/weekly"],
  outcomes: ["Kết quả","outcomes"],
  fills: ["Nhật ký khớp","fills"],
  alerts: ["Thông báo","alerts"],
};

export type Row = Record<string, unknown>;
export function cell(row: Row, path: string): unknown {
  return path.split(".").reduce<unknown>((value,key) =>
    value && typeof value === "object" ? (value as Row)[key] : undefined, row);
}
export function select(rows: Row[], filter: string, key: string, ascending: boolean) {
  const q = filter.trim().toLowerCase();
  return rows.filter(row=>!q || JSON.stringify(row).toLowerCase().includes(q)).sort((a,b)=>{
    const x = cell(a,key), y = cell(b,key);
    if(x == null || y == null) return Number(x==null)-Number(y==null);
    const comparison = typeof x==="number" && typeof y==="number" ? x-y :
      String(x).localeCompare(String(y),"vi",{numeric:true});
    return ascending ? comparison : -comparison;
  });
}
export const market = ["rank","symbol","tf","price","quality","stale","opportunity_score","probabilities.up10",
  "probabilities.down10","expected_return","risk_score","stage","verdict","signals","reasons","features.cap",
  "features.ret_1h","features.ret_24h","features.ret_168h","features.rvol","features.rs_btc","features.oi_change",
  "features.funding","features.spot_cvd","sectors","as_of","t"];
export const columns: Record<string,string[]> = {
  models:["target","tf","status","metrics.brier","metrics.ece","metrics.mae","samples","cohort","version","t"],
  agents:["symbol","t","tag","reports"],
  missed:["symbol","decision_time","hours","rules","opportunity_cost","net","cost","reason","agents","rank"],
  health:["status","mode","pending","schema","jobs","providers","coverage"],
  overview:["symbols","stale","approved","regime.regime","time","latest_report"],
  outcomes:["symbol","decision_time","hours","classification","mfe","mae","net","errors","reason"],
  backtest:["strategy","tf","cohort","samples","net_return","drawdown","sharpe","t","status"],
  risk:["kill","enabled","risk","drawdown","daily","stress_loss","loss_streak","stale","open"],
};
export function records(items:Row[],view:string){
  if(view!=="backtest")return items;
  return items.flatMap(r=>r.results ? Object.entries(r.results as Record<string,Row>).map(
    ([strategy,metrics])=>({...metrics,strategy,tf:r.tf,t:r.t,cohort:r.cohort,status:r.status,assumptions:r.assumptions})
  ):[r]);
}
