import { useState } from "react"
import { useQuery } from "@tanstack/react-query"

import { CategoryBadge, EmptyRow, LoadingRows, PageHeader, Pager } from "@/components/common"
import { ExportMenu } from "@/components/export-menu"
import { RecordSheet, type Panel } from "@/components/record-sheets"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, qs, type ContactRow, type Facets, type Paged } from "@/lib/api"
import { CONTACT_CATEGORIES, fmtRelative } from "@/lib/format"

const ALL = "__all"

export default function ContactsPage() {
  const [category, setCategory] = useState(ALL)
  const [country, setCountry] = useState(ALL)
  const [sort, setSort] = useState("last_seen")
  const [sendersOnly, setSendersOnly] = useState(false)
  const [q, setQ] = useState("")
  const [page, setPage] = useState(1)
  const [stack, setStack] = useState<Panel[]>([])
  const pageSize = 30
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api.get<Facets>("/facets") })
  const filters = {
    category: category === ALL ? "" : category,
    country: country === ALL ? "" : country,
    senders_only: sendersOnly,
    q,
  }
  const list = useQuery({
    queryKey: ["contacts", filters, sort, page],
    queryFn: () => api.get<Paged<ContactRow>>(`/contacts${qs({ ...filters, sort, page, page_size: pageSize })}`),
  })
  const reset = <T,>(fn: (x: T) => void) => (x: T) => {
    fn(x)
    setPage(1)
  }

  return (
    <>
      <PageHeader
        title="联系人"
        description="从有价值的邮件里清洗出的联系人：发件人、他抄送的人、签名里的同事。"
        actions={<ExportMenu kind="contacts" query={qs(filters)} />}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Input placeholder="搜索姓名、邮箱、公司、电话" className="w-full sm:w-72" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        <Select value={category} onValueChange={reset(setCategory)}>
          <SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部分类</SelectItem>
            {Object.entries(CONTACT_CATEGORIES).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
            <SelectItem value="unknown">未分类</SelectItem>
          </SelectContent>
        </Select>
        <Select value={country} onValueChange={reset(setCountry)}>
          <SelectTrigger className="w-32"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部国家</SelectItem>
            {(facets.data?.contact_countries ?? []).map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={sort} onValueChange={reset(setSort)}>
          <SelectTrigger className="w-32"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="last_seen">最近联系</SelectItem>
            <SelectItem value="sent">来信最多</SelectItem>
            <SelectItem value="created">最新加入</SelectItem>
          </SelectContent>
        </Select>
        <Label className="flex items-center gap-2 text-sm font-normal">
          <Checkbox checked={sendersOnly} onCheckedChange={(v) => reset(setSendersOnly)(v === true)} />
          只看给我们发过信的
        </Label>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>联系人</TableHead>
              <TableHead className="hidden md:table-cell">公司</TableHead>
              <TableHead className="w-24">分类</TableHead>
              <TableHead className="hidden lg:table-cell">国家</TableHead>
              <TableHead className="hidden xl:table-cell">电话</TableHead>
              <TableHead className="hidden sm:table-cell w-24 text-right">来信</TableHead>
              <TableHead className="w-28 text-right">最近</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.isLoading ? (
              <LoadingRows cols={7} />
            ) : !list.data?.items.length ? (
              <EmptyRow cols={7} text="还没有联系人，收到有价值的邮件后会自动出现在这里" />
            ) : (
              list.data.items.map((c) => (
                <TableRow key={c.id} className="cursor-pointer" onClick={() => setStack([{ kind: "contact", id: c.id }])}>
                  <TableCell className="max-w-[260px]">
                    <div className="truncate font-medium">{c.name || c.email.split("@")[0]}</div>
                    <div className="truncate text-xs text-muted-foreground">{c.email}</div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell max-w-[220px]">
                    <div className="truncate">{c.company_name || c.company_domain || "—"}</div>
                    <div className="truncate text-xs text-muted-foreground">{(c.main_products ?? []).slice(0, 3).join(", ")}</div>
                  </TableCell>
                  <TableCell><CategoryBadge value={c.category} contact /></TableCell>
                  <TableCell className="hidden lg:table-cell">{c.country || "—"}</TableCell>
                  <TableCell className="hidden xl:table-cell max-w-[160px] truncate text-xs">{c.phones.join("，") || "—"}</TableCell>
                  <TableCell className="hidden sm:table-cell text-right tabular-nums">{c.sent_count}</TableCell>
                  <TableCell className="text-right text-xs text-muted-foreground">{fmtRelative(c.last_seen_at)}</TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      {list.data && <Pager page={page} pageSize={pageSize} total={list.data.total} onPage={setPage} />}
      <RecordSheet stack={stack} setStack={setStack} />
    </>
  )
}
