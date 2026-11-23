import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Paperclip } from "lucide-react"

import { CategoryBadge, EmptyRow, LoadingRows, PageHeader, Pager } from "@/components/common"
import { RecordSheet, type Panel } from "@/components/record-sheets"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, qs, type EmailRow, type Facets, type Paged } from "@/lib/api"
import { EMAIL_CATEGORIES, EMAIL_STATUS, fmtRelative, fmtTicket } from "@/lib/format"

const ALL = "__all"

export default function EmailsPage() {
  const [category, setCategory] = useState(ALL)
  const [status, setStatus] = useState(ALL)
  const [folder, setFolder] = useState(ALL)
  const [q, setQ] = useState("")
  const [page, setPage] = useState(1)
  const [stack, setStack] = useState<Panel[]>([])
  const pageSize = 30
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api.get<Facets>("/facets") })
  const v = (x: string) => (x === ALL ? "" : x)
  const list = useQuery({
    queryKey: ["emails", category, status, folder, q, page],
    queryFn: () =>
      api.get<Paged<EmailRow>>(`/emails${qs({ category: v(category), status: v(status), folder: v(folder), q, page, page_size: pageSize })}`),
    refetchInterval: 15_000,
  })
  const reset = <T,>(fn: (x: T) => void) => (x: T) => {
    fn(x)
    setPage(1)
  }

  return (
    <>
      <PageHeader title="邮件记录" description="部署后收到的每一封邮件，以及 AI 的分类结果。垃圾和诈骗邮件只做记录，不进入客户资源库。" />
      <div className="flex flex-wrap gap-2">
        <Select value={category} onValueChange={reset(setCategory)}>
          <SelectTrigger className="w-36"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部分类</SelectItem>
            <SelectItem value="valuable">有价值的</SelectItem>
            <SelectItem value="junk">垃圾/诈骗/通知</SelectItem>
            <SelectSeparator />
            <SelectGroup>
              <SelectLabel>具体分类</SelectLabel>
              {Object.entries(EMAIL_CATEGORIES).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={reset(setStatus)}>
          <SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部状态</SelectItem>
            {Object.entries(EMAIL_STATUS).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
          </SelectContent>
        </Select>
        {(facets.data?.folders.length ?? 0) > 1 && (
          <Select value={folder} onValueChange={reset(setFolder)}>
            <SelectTrigger className="w-32"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={ALL}>全部文件夹</SelectItem>
              {facets.data!.folders.map((f) => <SelectItem key={f} value={f}>{f}</SelectItem>)}
            </SelectContent>
          </Select>
        )}
        <Input placeholder="搜索标题、发件人" className="w-full sm:w-64" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-28">分类</TableHead>
              <TableHead>标题</TableHead>
              <TableHead className="hidden md:table-cell">发件人</TableHead>
              <TableHead className="hidden lg:table-cell w-24">文件夹</TableHead>
              <TableHead className="w-28 text-right">收到</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.isLoading ? (
              <LoadingRows cols={5} />
            ) : !list.data?.items.length ? (
              <EmptyRow cols={5} text="还没有收到新邮件" />
            ) : (
              list.data.items.map((e) => (
                <TableRow key={e.id} className="cursor-pointer" onClick={() => setStack([{ kind: "email", id: e.id }])}>
                  <TableCell>
                    {e.status === "done" ? (
                      <CategoryBadge value={e.category} />
                    ) : (
                      <Badge variant="outline" className="font-normal">{EMAIL_STATUS[e.status] ?? e.status}</Badge>
                    )}
                  </TableCell>
                  <TableCell className="max-w-[480px]">
                    <div className="flex items-center gap-1.5">
                      {e.ticket_no && <Badge variant="secondary" className="font-mono">#{fmtTicket(e.ticket_no)}</Badge>}
                      <span className="truncate font-medium">{e.subject_zh || e.subject || "（无标题）"}</span>
                      {e.attachment_count > 0 && <Paperclip className="size-3.5 shrink-0 text-muted-foreground" />}
                    </div>
                    <div className="truncate text-xs text-muted-foreground">{e.summary_zh || e.subject}</div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell max-w-[240px]">
                    <div className="truncate">{e.from_name || e.from_email}</div>
                    <div className="truncate text-xs text-muted-foreground">{e.country ? `${e.country} · ` : ""}{e.from_email}</div>
                  </TableCell>
                  <TableCell className="hidden lg:table-cell text-xs text-muted-foreground">{e.folder}</TableCell>
                  <TableCell className="text-right text-xs text-muted-foreground">{fmtRelative(e.received_at)}</TableCell>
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
