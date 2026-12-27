"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { cell, columns, market, select, type Row } from "@/lib/discovery";

const names: Record<string,string> = {
  rank:"#",symbol:"Mã",price:"Giá",quality:"Dữ liệu",stale:"Quá hạn",opportunity_score:"Điểm",
  "probabilities.up10":"P(+10% / 72h)","probabilities.down10":"P(−10% / 7d)",expected_return:"Ước tính ròng 7d",
  risk_score:"Rủi ro",stage:"Giai đoạn",verdict:"Quyết định",t:"Cập nhật",as_of:"Đóng nến",
  "features.ret_168h":"7d","features.ret_24h":"24h","features.ret_1h":"1h",sectors:"Ngành",
};
function show(value:unknown, key:string) {
  if(value==null)return "—";
  if(typeof value==="boolean")return value?"Có":"Không";
  if(Array.isArray(value) && value.every(x=>typeof x!=="object"))return value.join(", ")||"—";
  if(typeof value==="object")return Object.keys(value).length+" mục ↗";
  if(typeof value==="number"){
    if(["t","time","as_of","created","opened","decision_time"].includes(key))
      return new Date(value*1000).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"});
    if(/probabilities\.|features\.(ret_|rs_|funding|oi_change)|^(mae|mfe|net|cost|expected_return|net_return|drawdown|max_drawdown)$/.test(key))
      return (100*value).toFixed(2)+"%";
    return value.toLocaleString("vi-VN",{maximumSignificantDigits:7});
  }
  return String(value);
}
function Calibration({row}:{row:Row}) {
  const bins = cell(row,"metrics.reliability") as {n:number,expected:number,actual:number}[] | undefined;
  if(!bins?.length) return null;
  return <figure className="my-4 max-w-sm">
    <figcaption className="text-sm">Hiệu chuẩn · trục ngang là xác suất dự báo, trục đứng là tần suất thực tế</figcaption>
    <svg viewBox="0 0 244 240" role="img" aria-label="Biểu đồ hiệu chuẩn" className="mt-2">
      {[0,0.25,0.5,0.75,1].map(q=><g key={q}>
        <path d={"M30 "+(210-200*q)+"H230"} stroke="currentColor" opacity=".15" />
        <text x="1" y={214-200*q} fontSize="9" fill="currentColor">{100*q}%</text>
        <text x={30+200*q} y="226" textAnchor="middle" fontSize="9" fill="currentColor">{100*q}%</text>
      </g>)}
      <path d="M30 210L230 10" stroke="currentColor" opacity=".5" strokeDasharray="4 4" />
      {bins.map((b,i)=><circle key={i} cx={30+b.expected*200} cy={210-b.actual*200}
        r={Math.min(8,2+Math.log10(b.n))} fill="#34d399"><title>{b.n} mẫu · {show(b.actual,"net")}</title></circle>)}
    </svg>
  </figure>;
}

export default function Table({rows,view}:{rows:Row[],view:string}){
  const router=useRouter();
  const [query,setQuery]=useState("");
  const [sort,setSort]=useState("");
  const [asc,setAsc]=useState(true);
  const [selected,pick]=useState<Row|null>(null);
  const fields=columns[view] ?? (rows[0]?.detectors ? market : Object.keys(rows[0]??{}).filter(k=>!["available_at","tag"].includes(k)));
  const shown=select(rows,query,sort,asc);
  return <section className="space-y-3">
    <div className="flex flex-wrap gap-3 items-center text-xs">
      <input placeholder="Lọc mã, trạng thái, tín hiệu…" aria-label="Lọc trang này" value={query}
        onChange={e=>{setQuery(e.target.value);pick(null)}}
        className="min-w-52 flex-1 max-w-sm rounded-lg border bg-card/70 p-3 outline-emerald-400"/>
      <span className="text-muted-foreground">{shown.length} / {rows.length} dòng trên trang</span>
      <button className="ml-auto rounded-md border px-3 py-2" onClick={()=>{pick(null);router.refresh()}}>Làm mới</button>
    </div>
    <div className="overflow-auto max-h-[58vh] rounded-xl bg-card/50 border border-border/60">
      {shown.length===0 ? <p className="p-10 text-center text-sm text-muted-foreground">
        {rows.length?"Không có kết quả phù hợp.":view==="top"?"Chưa có dự báo đủ điều kiện từ mô hình đã duyệt.":"Chưa có bản ghi trên trang này."}
      </p> : <table className="w-full text-xs tabular-nums whitespace-nowrap">
        <thead className="sticky top-0 bg-card text-muted-foreground"><tr>
          {fields.map(k=><th key={k} className="text-left font-medium" aria-sort={sort===k?(asc?"ascending":"descending"):"none"}>
            <button className="px-3 py-3.5" onClick={()=>{setAsc(sort===k?!asc:true);setSort(k)}}>
              {names[k]||k.replace("features.","")} {sort===k?(asc?"↑":"↓"):"↕"}
            </button></th>)}
        </tr></thead>
        <tbody>{shown.map((r,i)=><tr key={i} className="cursor-pointer border-t border-border/40 hover:bg-emerald-400/5"
          tabIndex={0} onKeyDown={e=>{if(e.key==="Enter")pick(r)}} onClick={()=>pick(r)}>
          {fields.map(k=>{
            const v=cell(r,k);
            const tone=v==null?"text-muted-foreground":(k==="stale"&&v)||v==="REJECT"||v==="gap"||v==="stale"?"text-amber-300":
              v==="APPROVED"||v==="ok"?"text-emerald-300":"";
            return <td key={k} className={"px-3 py-3 max-w-72 truncate "+tone}>{show(v,k)}</td>
          })}
        </tr>)}</tbody>
      </table>}
    </div>
    <p className="text-xs text-muted-foreground">Chọn dòng để xem bằng chứng. Dấu — chỉ dữ liệu thiếu. Điểm cơ hội từ 0 đến 100. Xác suất và lợi nhuận dự báo là ước tính.</p>
    {selected && <div className="rounded-xl border p-4">
      <button className="float-right text-sm" onClick={()=>pick(null)}>Đóng ×</button>
      <h2 className="mb-4 font-medium">Chi tiết {String(selected.symbol??"")}</h2>
      {view==="models" && <Calibration row={selected}/>}
      <pre className="max-h-96 overflow-auto text-xs leading-5">{JSON.stringify(selected,null,2)}</pre>
    </div>}
  </section>;
}
