import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Send, SkipForward } from "lucide-react"
import { toast } from "sonner"

import { EmptyRow, LoadingRows, PageHeader, Pager, Section, TicketBadge } from "@/components/common"
import { EmailDetailView } from "@/components/email-detail"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, qs, type Paged, type TicketRow } from "@/lib/api"
import { CHANNEL, CONFIDENCE, fmtRelative, fmtTicket, fmtTime } from "@/lib/format"

interface TicketDetail {
  ticket: TicketRow
  preview: { to: string[]; cc: string[]; subject: string; body: string; dry_run: boolean } | null
}

function TicketSheet({ no, onClose }: { no: number | null; onClose: () => void }) {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ["ticket", no],
    queryFn: () => api.get<TicketDetail & { email: unknown }>(`/tickets/${no}`),
    enabled: no !== null,
  })
  const act = useMutation({
    mutationFn: (action: "approve" | "skip") => api.post<{ ok: boolean; message: string }>(`/tickets/${no}/${action}`),
    onSuccess: (r) => {
      if (r.ok) toast.success(r.message)
      else toast.error(r.message)
      qc.invalidateQueries({ queryKey: ["tickets"] })
      qc.invalidateQueries({ queryKey: ["ticket", no] })
      qc.invalidateQueries({ queryKey: ["status"] })
    },
    onError: (e) => toast.error((e as Error).message),
  })
  const t = q.data?.ticket
  const p = q.data?.preview
  const open = t && (t.status === "pending_review" || t.status === "error")

  return (
    <Sheet open={no !== null} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        <SheetHeader>
          <SheetTitle>询盘 {no !== null && fmtTicket(no)}</SheetTitle>
          <SheetDescription>
            {t ? (
              <span className="flex flex-wrap items-center gap-2">
                <TicketBadge status={t.status} />
                {t.decided_via && <span>由{CHANNEL[t.decided_via] ?? t.decided_via}处理 · {fmtTime(t.decided_at)}</span>}
              </span>
            ) : (
              "加载中"
            )}
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-6 px-4 pb-8">
          {!q.data ? (
            <Skeleton className="h-40" />
          ) : (
            <>
              {t?.last_error && <p className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">上次发送失败：{t.last_error}</p>}
              {p && (
                <Section title={t?.status === "replied" ? "已发送的回复" : "将要发送的回复"}>
                  <div className="space-y-2 rounded-lg border p-3 text-sm">
                    <div><span className="text-muted-foreground">收件人：</span>{t?.reply_to || p.to.join(", ")}</div>
                    <div><span className="text-muted-foreground">抄送：</span>{t?.reply_cc ?? p.cc.join(", ") ?? "—"}</div>
                    <div><span className="text-muted-foreground">标题：</span>{p.subject}</div>
                    <pre className="whitespace-pre-wrap rounded-md bg-muted p-2 font-sans">{p.body}</pre>
                    {p.dry_run && <Badge variant="secondary">演练模式：不会真正发信</Badge>}
                  </div>
                  {open && (
                    <div className="flex gap-2">
                      <Button onClick={() => act.mutate("approve")} disabled={act.isPending}>
                        <Send /> {t?.status === "error" ? "重新发送" : "确认回复所有人"}
                      </Button>
                      <Button variant="outline" onClick={() => act.mutate("skip")} disabled={act.isPending}>
                        <SkipForward /> 跳过
                      </Button>
                    </div>
                  )}
                </Section>
              )}
              {t && (
                <Section title="原始询盘">
                  <EmailDetailView id={t.email_id} />
                </Section>
              )}
            </>
          )}
        </div>
      </SheetContent>
    </Sheet>
  )
}

export default function TicketsPage() {
  const [status, setStatus] = useState("open")
  const [q, setQ] = useState("")
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<number | null>(null)
  const pageSize = 20
  const list = useQuery({
    queryKey: ["tickets", status, q, page],
    queryFn: () => api.get<Paged<TicketRow>>(`/tickets${qs({ status: status === "all" ? "" : status, q, page, page_size: pageSize })}`),
    refetchInterval: 15_000,
  })

  return (
    <>
      <PageHeader title="询盘审核" description="AI 识别出的新客户询盘。在这里或 Telegram/飞书里回复编号，都会自动回复所有人。" />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Tabs value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
          <TabsList>
            <TabsTrigger value="open">待处理</TabsTrigger>
            <TabsTrigger value="replied">已回复</TabsTrigger>
            <TabsTrigger value="skipped">已跳过</TabsTrigger>
            <TabsTrigger value="all">全部</TabsTrigger>
          </TabsList>
        </Tabs>
        <Input placeholder="搜索标题或发件人" className="sm:w-64" value={q} onChange={(e) => { setQ(e.target.value); setPage(1) }} />
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-16">编号</TableHead>
              <TableHead className="w-24">状态</TableHead>
              <TableHead>询盘内容</TableHead>
              <TableHead className="hidden md:table-cell">发件人</TableHead>
              <TableHead className="hidden lg:table-cell w-20">置信度</TableHead>
              <TableHead className="w-28 text-right">收到</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {list.isLoading ? (
              <LoadingRows cols={6} />
            ) : !list.data?.items.length ? (
              <EmptyRow cols={6} text={status === "open" ? "没有待处理的询盘 🎉" : "暂无数据"} />
            ) : (
              list.data.items.map((t) => (
                <TableRow key={t.id} className="cursor-pointer" onClick={() => setSelected(t.ticket_no)}>
                  <TableCell className="font-mono">{fmtTicket(t.ticket_no)}</TableCell>
                  <TableCell><TicketBadge status={t.status} /></TableCell>
                  <TableCell className="max-w-[420px]">
                    <div className="truncate font-medium">{t.subject_zh || t.subject}</div>
                    <div className="truncate text-xs text-muted-foreground">{t.summary_zh}</div>
                  </TableCell>
                  <TableCell className="hidden md:table-cell max-w-[220px]">
                    <div className="truncate">{t.from_name || t.from_email}</div>
                    <div className="truncate text-xs text-muted-foreground">{t.country || t.from_email}</div>
                  </TableCell>
                  <TableCell className="hidden lg:table-cell">{CONFIDENCE[t.confidence ?? ""] ?? "—"}</TableCell>
                  <TableCell className="text-right text-xs text-muted-foreground">{fmtRelative(t.received_at)}</TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
      {list.data && <Pager page={page} pageSize={pageSize} total={list.data.total} onPage={setPage} />}
      <TicketSheet no={selected} onClose={() => setSelected(null)} />
    </>
  )
}
