import { useState } from "react"
import { useQuery } from "@tanstack/react-query"

import { CategoryBadge, EmptyRow, LoadingRows, PageHeader, Pager } from "@/components/common"
import { ExportMenu } from "@/components/export-menu"
import { RecordSheet, type Panel } from "@/components/record-sheets"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, qs, type CompanyRow, type Facets, type Paged } from "@/lib/api"
import { CONTACT_CATEGORIES, fmtRelative } from "@/lib/format"

const ALL = "__all"

export default function CompaniesPage() {
  const [category, setCategory] = useState(ALL)
  const [country, setCountry] = useState(ALL)
  const [sort, setSort] = useState("last_seen")
  const [q, setQ] = useState("")
  const [page, setPage] = useState(1)
  const [stack, setStack] = useState<Panel[]>([])
  const pageSize = 30
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api.get<Facets>("/facets") })
  const filters = { category: category === ALL ? "" : category, country: country === ALL ? "" : country, q }
  const list = useQuery({
    queryKey: ["companies", filters, sort, page],
    queryFn: () => api.get<Paged<CompanyRow>>(`/companies${qs({ ...filters, sort, page, page_size: pageSize })}`),
  })
  const reset = <T,>(fn: (x: T) => void) => (x: T) => {
    fn(x)
    setPage(1)
  }

  return (
    <>
      <PageHeader
        title="公司"
        description="按邮箱域名（或公司名）自动合并，持续累积主营产品。可按产品名搜索，例如 Paracetamol。"
        actions={<ExportMenu kind="companies" query={qs(filters)} />}
      />
      <div className="flex flex-wrap items-center gap-2">
        <Input placeholder="搜索公司、域名、产品" className="w-full sm:w-72" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        <Select value={category} onValueChange={reset(setCategory)}>
          <SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部分类</SelectItem>
            {Object.entries(CONTACT_CATEGORIES).filter(([k]) => k !== "internal").map(([k, l]) => (
              <SelectItem key={k} value={k}>{l}</SelectItem>
            ))}
            <SelectItem value="unknown">未分类</SelectItem>
          </SelectContent>
        </Select>
        <Select value={country} onValueChange={reset(setCountry)}>
          <SelectTrigger className="w-32"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部国家</SelectItem>
            {(facets.data?.company_countries ?? []).map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select value={sort} onValueChange={reset(setSort)}>
          <SelectTrigger className="w-32"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="last_seen">最近联系</SelectItem>
            <SelectItem value="emails">来信最多</SelectItem>
            <SelectItem value="created">最新加入</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>公司</TableHead>
              <TableHead className="w-24">分类</TableHead>
              <TableHead className="hidden md:table-cell">国家</TableHead>
              <TableHead className="hidden lg:table-cell">主要产品</TableHead>
              <TableHead className="hidden sm:table-cell w-20 text-right">联系人</TableHead>
              <TableHead className="hidden sm:table-cell w-20 text-right">来信</TableHead>
              <TableHead className="w-28 text-right">最近</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.isLoading ? (
              <LoadingRows cols={7} />
            ) : !list.data?.items.length ? (
              <EmptyRow cols={7} text="还没有公司记录" />
            ) : (
              list.data.items.map((c) => (
                <TableRow key={c.id} className="cursor-pointer" onClick={() => setStack([{ kind: "company", id: c.id }])}>
                  <TableCell className="max-w-[260px]">
                    <div className="truncate font-medium">{c.name || c.domain}</div>
                    <div className="truncate text-xs text-muted-foreground">{c.domain || c.description}</div>
                  </TableCell>
                  <TableCell><CategoryBadge value={c.category} contact /></TableCell>
                  <TableCell className="hidden md:table-cell">{c.country || "—"}</TableCell>
                  <TableCell className="hidden lg:table-cell max-w-[320px]">
                    <div className="flex flex-wrap gap-1">
                      {c.main_products.slice(0, 4).map((p) => (
                        <Badge key={p} variant="secondary" className="font-normal">{p}</Badge>
                      ))}
                      {c.main_products.length > 4 && <span className="text-xs text-muted-foreground">+{c.main_products.length - 4}</span>}
                    </div>
                  </TableCell>
                  <TableCell className="hidden sm:table-cell text-right tabular-nums">{c.contact_count}</TableCell>
                  <TableCell className="hidden sm:table-cell text-right tabular-nums">{c.email_count}</TableCell>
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
