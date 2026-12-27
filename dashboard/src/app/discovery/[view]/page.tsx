import Link from "next/link";
import { notFound } from "next/navigation";
import { views, records, type Row } from "@/lib/discovery";
import Table from "./table";

export const dynamic = "force-dynamic";

type Data = { items: Row[], synthetic: boolean, t: number };
type Props = {params: Promise<{view: string}>, searchParams: Promise<{page?: string}>};
export default async function Page({ params, searchParams }: Props) {
  const {view} = await params;
  if (!Object.hasOwn(views, view)) notFound();
  const [title, path] = views[view];
  const page = Math.max(1, Math.min(100000, Number.parseInt((await searchParams).page ?? "1",10)||1));
  const base = process.env.DISCOVERY_API_URL || "http://127.0.0.1:8042";
  let data: Data | undefined;
  try {
    const res = await fetch(base + "/api/v2/" + path + "?limit=100&offset=" + (page-1)*100,
      {cache:"no-store",signal:AbortSignal.timeout(8000)});
    if(res.ok) data=await res.json();
  } catch { /* Show a local reconnect instruction below. */ }
  return <div lang="vi" className="mx-auto max-w-[1800px] space-y-5 p-4 md:p-8">
    <header className="flex flex-wrap gap-3 justify-between items-end">
      <div>
        <Link href="/" className="text-xs text-muted-foreground">Crypto Desk / Discovery V2</Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">{title}</h1>
      </div>
      <div className="text-xs flex flex-wrap items-center gap-3">
        <span className="rounded-full bg-amber-400/10 text-amber-300 px-3 py-1.5">
          {data?.synthetic ? "Dữ liệu tổng hợp · " : ""}Mô phỏng
        </span>
        {data && <time>{new Date(data.t*1000).toLocaleString("vi-VN",{timeZone:"Asia/Ho_Chi_Minh"})} ICT</time>}
      </div>
    </header>
    <nav aria-label="Discovery" className="flex flex-wrap gap-1.5">
      {Object.entries(views).map(([slug,[name]])=><Link key={slug} href={"/discovery/"+slug}
        aria-current={view===slug?"page":undefined}
        className={"rounded-md px-2 py-1.5 text-xs transition-colors " + (view===slug?
          "bg-emerald-400/15 text-emerald-300 ring-1 ring-emerald-400/30":"text-muted-foreground hover:bg-foreground/10")}>
        {name}</Link>)}
    </nav>
    {!data ? <div role="alert" className="p-6 border border-amber-500/30 rounded-xl">
      Không đọc được Discovery API. Chạy <code>make dev</code> tại thư mục gốc và kiểm tra DISCOVERY_API_URL.
    </div> : <>
      <Table key={view+page} view={view} rows={records(data.items,view)} />
      <footer className="flex items-center justify-end gap-4 text-sm">
        {page>1 && <Link href={"?page="+(page-1)}>← Trước</Link>}
        <span className="text-muted-foreground">Trang {page}</span>
        {data.items.length===100 && <Link href={"?page="+(page+1)}>Tiếp →</Link>}
      </footer>
    </>}
  </div>;
}
