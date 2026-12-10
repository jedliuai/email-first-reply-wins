import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, RefreshCw } from "lucide-react"
import { toast } from "sonner"

import { CategoryBadge, KV, Section, TicketBadge } from "@/components/common"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, type EmailDetail } from "@/lib/api"
import { CONFIDENCE, EMAIL_STATUS, ROLE, SKIP_REASON, fmtTicket, fmtTime } from "@/lib/format"

export function useEmail(id: number | null) {
  return useQuery({
    queryKey: ["email", id],
    queryFn: () => api.get<EmailDetail>(`/emails/${id}`),
    enabled: id !== null,
  })
}

export function EmailDetailView({ id, onOpenContact }: { id: number; onOpenContact?: (id: number) => void }) {
  const qc = useQueryClient()
  const q = useEmail(id)
  const reanalyze = useMutation({
    mutationFn: () => api.post(`/emails/${id}/reanalyze`),
    onSuccess: () => {
      toast.success("已重新加入分析队列")
      qc.invalidateQueries({ queryKey: ["email", id] })
      qc.invalidateQueries({ queryKey: ["emails"] })
    },
    onError: (e) => toast.error((e as Error).message),
  })

  if (q.isLoading || !q.data) return <Skeleton className="h-64 w-full" />
  const e = q.data
  const a = e.analysis ?? {}
  const phones = a.sender?.phones ?? []

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <CategoryBadge value={e.category} />
        {e.confidence && <Badge variant="outline">置信度：{CONFIDENCE[e.confidence] ?? e.confidence}</Badge>}
        <Badge variant="outline">{EMAIL_STATUS[e.status] ?? e.status}</Badge>
        {e.used_fallback && <Badge variant="outline">关键词兜底</Badge>}
        {e.ticket && (
          <span className="flex items-center gap-1 text-sm">
            询盘 {fmtTicket(e.ticket.ticket_no)} <TicketBadge status={e.ticket.status} />
          </span>
        )}
        {e.thread_ticket && (
          <Badge variant="outline">询盘 {fmtTicket(e.thread_ticket.ticket_no)} 的后续邮件</Badge>
        )}
      </div>

      {e.skip_reason && <p className="text-sm text-muted-foreground">未做 AI 分析：{SKIP_REASON[e.skip_reason] ?? e.skip_reason}</p>}
      {e.last_error && e.status !== "done" && <p className="text-sm text-destructive">最近错误：{e.last_error}</p>}
      {a.junk_reason && <p className="text-sm text-muted-foreground">判定原因：{a.junk_reason}</p>}

      <dl className="divide-y rounded-lg border px-3">
        <KV label="发件人">{e.from_name ? `${e.from_name} <${e.from_email}>` : e.from_email}</KV>
        <KV label="收件人">{e.to_emails.join(", ")}</KV>
        <KV label="抄送">{e.cc_emails.join(", ")}</KV>
        <KV label="收到时间">{fmtTime(e.received_at)}（{e.folder}）</KV>
        {e.attachments.length > 0 && <KV label="附件">{e.attachments.join("、")}</KV>}
      </dl>

      <Tabs defaultValue={a.subject_zh || a.summary_zh ? "zh" : "raw"}>
        <TabsList>
          <TabsTrigger value="zh" disabled={!a.subject_zh && !a.summary_zh}>中文要点</TabsTrigger>
          <TabsTrigger value="raw">原文</TabsTrigger>
          <TabsTrigger value="extract" disabled={!e.analysis}>提取信息</TabsTrigger>
        </TabsList>
        <TabsContent value="zh" className="space-y-3">
          <p className="font-medium">{a.subject_zh}</p>
          {a.summary_zh && <p className="rounded-md bg-muted px-3 py-2 text-sm">💡 {a.summary_zh}</p>}
          {(a.key_points ?? []).length > 0 && (
            <ul className="space-y-1.5 text-sm">
              {(a.key_points ?? []).map((p) => <li key={p} className="flex gap-2"><span className="text-muted-foreground">•</span>{p}</li>)}
            </ul>
          )}
          <p className="text-xs text-muted-foreground">完整内容见「原文」。</p>
        </TabsContent>
        <TabsContent value="raw" className="space-y-2">
          <p className="font-medium">{e.subject || "（无标题）"}</p>
          <pre className="max-h-[50vh] overflow-auto whitespace-pre-wrap rounded-md bg-muted p-3 font-sans text-sm">
            {e.body_text || "（无正文）"}
          </pre>
        </TabsContent>
        <TabsContent value="extract">
          <dl className="divide-y rounded-lg border px-3">
            <KV label="联系人">{[a.sender?.name, a.sender?.title].filter(Boolean).join(" · ")}</KV>
            <KV label="公司">{a.company?.name || a.sender?.company}</KV>
            <KV label="国家">{a.company?.country || a.sender?.country}</KV>
            <KV label="电话">
              {phones.length > 0 && phones.map((p) => <div key={p.number}>{p.number}{p.country && `（${p.country}）`}</div>)}
            </KV>
            <KV label="网站">{a.company?.website || a.sender?.website}</KV>
            <KV label="地址">{a.sender?.address}</KV>
            <KV label="公司主营">{(a.company?.main_products ?? []).join(", ")}</KV>
            <KV label="本邮件产品">{(a.products ?? []).join(", ")}</KV>
            <KV label="公司简介">{a.company?.description}</KV>
          </dl>
        </TabsContent>
      </Tabs>

      {e.contacts.length > 0 && (
        <Section title="已写入联系人库">
          <div className="flex flex-wrap gap-2">
            {e.contacts.map((c) => (
              <button key={`${c.id}-${c.role}`} type="button" onClick={() => onOpenContact?.(c.id)}
                className="rounded-md border px-2 py-1 text-left text-xs hover:bg-muted">
                <span className="text-muted-foreground">{ROLE[c.role] ?? c.role}：</span>
                {c.name ? `${c.name} ` : ""}
                {c.email}
              </button>
            ))}
          </div>
        </Section>
      )}

      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={() => reanalyze.mutate()}
          disabled={reanalyze.isPending || e.status === "pending" || e.status === "analyzing"}>
          <RefreshCw /> 重新分析
        </Button>
        {e.raw_available && (
          <Button variant="outline" size="sm" asChild>
            <a href={`/api/emails/${e.id}/raw`}>
              <Download /> 下载原始邮件
            </a>
          </Button>
        )}
      </div>
    </div>
  )
}
