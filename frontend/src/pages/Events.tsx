import { Fragment, useState } from "react"
import { useQuery } from "@tanstack/react-query"

import { EmptyRow, LoadingRows, PageHeader, Pager } from "@/components/common"
import { Badge } from "@/components/ui/badge"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { api, qs, type Paged } from "@/lib/api"
import { fmtTime } from "@/lib/format"
import { cn } from "@/lib/utils"

interface EventRow {
  id: number
  ts: string
  level: string
  source: string
  message: string
  detail: string | null
}

const ALL = "__all"
const LEVEL: Record<string, { label: string; cls: string }> = {
  info: { label: "信息", cls: "bg-muted text-muted-foreground" },
  warning: { label: "警告", cls: "bg-amber-500/10 text-amber-700 dark:text-amber-400" },
  error: { label: "错误", cls: "bg-red-500/10 text-red-700 dark:text-red-400" },
}
const SOURCE: Record<string, string> = {
  system: "系统", mail: "收信", ai: "AI", ticket: "询盘", reply: "回复", notify: "推送", channel: "渠道",
  settings: "设置", cleanup: "清理",
}

export default function EventsPage() {
  const [level, setLevel] = useState(ALL)
  const [source, setSource] = useState(ALL)
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<number | null>(null)
  const pageSize = 50
  const q = useQuery({
    queryKey: ["events", level, source, page],
    queryFn: () =>
      api.get<Paged<EventRow> & { sources: string[] }>(
        `/events${qs({ level: level === ALL ? "" : level, source: source === ALL ? "" : source, page, page_size: pageSize })}`,
      ),
    refetchInterval: 10_000,
  })

  return (
    <>
      <PageHeader title="运行日志" description="收信、分析、推送、回复等关键事件。点击带详情的行可展开。" />
      <div className="flex flex-wrap gap-2">
        <Select value={level} onValueChange={(v) => { setLevel(v); setPage(1) }}>
          <SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部级别</SelectItem>
            <SelectItem value="info">信息</SelectItem>
            <SelectItem value="warning">警告</SelectItem>
            <SelectItem value="error">错误</SelectItem>
          </SelectContent>
        </Select>
        <Select value={source} onValueChange={(v) => { setSource(v); setPage(1) }}>
          <SelectTrigger className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>全部来源</SelectItem>
            {(q.data?.sources ?? []).map((s) => <SelectItem key={s} value={s}>{SOURCE[s] ?? s}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-40">时间</TableHead>
              <TableHead className="w-20">级别</TableHead>
              <TableHead className="w-20">来源</TableHead>
              <TableHead>内容</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {q.isLoading ? (
              <LoadingRows cols={4} />
            ) : !q.data?.items.length ? (
              <EmptyRow cols={4} />
            ) : (
              q.data.items.map((e) => (
                <Fragment key={e.id}>
                  <TableRow className={cn(e.detail && "cursor-pointer")} onClick={() => e.detail && setOpen(open === e.id ? null : e.id)}>
                    <TableCell className="text-xs tabular-nums text-muted-foreground">{fmtTime(e.ts)}</TableCell>
                    <TableCell>
                      <Badge variant="secondary" className={cn("font-normal", LEVEL[e.level]?.cls)}>{LEVEL[e.level]?.label ?? e.level}</Badge>
                    </TableCell>
                    <TableCell className="text-xs">{SOURCE[e.source] ?? e.source}</TableCell>
                    <TableCell className="whitespace-normal text-sm">
                      {e.message}
                      {e.detail && <span className="ml-1 text-xs text-muted-foreground">{open === e.id ? "▲" : "▼"}</span>}
                    </TableCell>
                  </TableRow>
                  {open === e.id && e.detail && (
                    <TableRow className="hover:bg-transparent">
                      <TableCell colSpan={4}>
                        <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 text-xs">{e.detail}</pre>
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      {q.data && <Pager page={page} pageSize={pageSize} total={q.data.total} onPage={setPage} />}
    </>
  )
}
