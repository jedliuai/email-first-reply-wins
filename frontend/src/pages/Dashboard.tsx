import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { AlertTriangle, Pause, Play, RotateCw } from "lucide-react"
import { Link } from "react-router-dom"
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"
import { toast } from "sonner"

import { PageHeader } from "@/components/common"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { api, type StatusResponse, type WorkerStatus } from "@/lib/api"
import { JUNK, fmtMoney, fmtNumber, fmtRelative } from "@/lib/format"
import { cn } from "@/lib/utils"

const STATE: Record<WorkerStatus["state"], { label: string; dot: string }> = {
  running: { label: "运行中", dot: "bg-emerald-500" },
  idle: { label: "空闲", dot: "bg-emerald-500" },
  paused: { label: "已暂停", dot: "bg-amber-500" },
  error: { label: "异常", dot: "bg-red-500" },
  stopped: { label: "已停止", dot: "bg-muted-foreground" },
  disabled: { label: "未启用", dot: "bg-muted-foreground/40" },
}

const COUNTER_LABEL: Record<string, string> = {
  received: "收到",
  analyzed: "已分析",
  tickets: "询盘",
  retries: "重试",
  attempted: "推送",
  handled: "指令",
  messages: "消息",
}

const chartConfig = {
  inquiry: { label: "新询盘", color: "var(--chart-1)" },
  valuable: { label: "其他有价值", color: "var(--chart-2)" },
  junk: { label: "垃圾/通知", color: "var(--chart-4)" },
} satisfies ChartConfig

function Stat({ label, value, hint, to }: { label: string; value: string; hint?: string; to?: string }) {
  const body = (
    <Card className={cn("gap-1 py-4", to && "transition-colors hover:bg-muted/40")}>
      <CardHeader className="px-4">
        <CardDescription>{label}</CardDescription>
        <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      {hint && <CardContent className="px-4 text-xs text-muted-foreground">{hint}</CardContent>}
    </Card>
  )
  return to ? <Link to={to}>{body}</Link> : body
}

function DailyChart() {
  const q = useQuery({
    queryKey: ["stats-daily"],
    queryFn: () => api.get<{ rows: { day: string; category: string; n: number }[] }>("/stats/daily?days=30"),
    refetchInterval: 60_000,
  })
  const byDay = new Map<string, { day: string; inquiry: number; valuable: number; junk: number }>()
  for (const r of q.data?.rows ?? []) {
    const d = byDay.get(r.day) ?? { day: r.day, inquiry: 0, valuable: 0, junk: 0 }
    if (r.category === "inquiry") d.inquiry += r.n
    else if (JUNK.has(r.category)) d.junk += r.n
    else if (r.category !== "pending") d.valuable += r.n
    byDay.set(r.day, d)
  }
  const data = [...byDay.values()].map((d) => ({ ...d, label: d.day.slice(5) }))
  return (
    <Card>
      <CardHeader>
        <CardTitle>近 30 天邮件</CardTitle>
        <CardDescription>按 AI 分类统计</CardDescription>
      </CardHeader>
      <CardContent>
        {q.isLoading ? (
          <Skeleton className="h-56 w-full" />
        ) : data.length === 0 ? (
          <div className="grid h-56 place-items-center text-sm text-muted-foreground">还没有收到新邮件</div>
        ) : (
          <ChartContainer config={chartConfig} className="h-56 w-full">
            <BarChart data={data} margin={{ left: 0, right: 4 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={16} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={40} />
              <ChartTooltip content={<ChartTooltipContent />} />
              <ChartLegend content={<ChartLegendContent />} />
              <Bar dataKey="inquiry" stackId="a" fill="var(--color-inquiry)" />
              <Bar dataKey="valuable" stackId="a" fill="var(--color-valuable)" />
              <Bar dataKey="junk" stackId="a" fill="var(--color-junk)" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ChartContainer>
        )}
      </CardContent>
    </Card>
  )
}

export default function DashboardPage() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["status"], queryFn: () => api.get<StatusResponse>("/status"), refetchInterval: 5_000 })
  const control = useMutation({
    mutationFn: (action: string) => api.post(`/control/${action}`),
    onSuccess: (_d, action) => {
      toast.success({ pause: "已暂停邮件处理", resume: "已恢复邮件处理", restart: "后台任务正在重启" }[action] ?? "完成")
      setTimeout(() => qc.invalidateQueries({ queryKey: ["status"] }), 1500)
    },
    onError: (e) => toast.error((e as Error).message),
  })
  const s = q.data

  return (
    <>
      <PageHeader
        title="运行总览"
        description={s ? `服务启动于 ${fmtRelative(s.started_at)}，每 5 秒自动刷新` : undefined}
        actions={
          s && (
            <>
              {s.paused ? (
                <Button size="sm" onClick={() => control.mutate("resume")} disabled={control.isPending}>
                  <Play /> 恢复处理
                </Button>
              ) : (
                <Button size="sm" variant="outline" onClick={() => control.mutate("pause")} disabled={control.isPending}>
                  <Pause /> 暂停处理
                </Button>
              )}
              <Button size="sm" variant="outline" onClick={() => control.mutate("restart")} disabled={control.isPending}>
                <RotateCw /> 重启后台任务
              </Button>
            </>
          )
        }
      />

      {s && s.warnings.length > 0 && (
        <Alert>
          <AlertTriangle />
          <AlertTitle>需要处理</AlertTitle>
          <AlertDescription>
            <ul className="list-inside list-disc">
              {s.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
            <Link to="/settings" className="mt-1 inline-block underline underline-offset-4">
              前往设置
            </Link>
          </AlertDescription>
        </Alert>
      )}

      {!s ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="待审核询盘" value={fmtNumber(s.totals.pending_tickets)} to="/tickets" hint="含发送失败待重试" />
          <Stat label="今日收到邮件" value={fmtNumber(s.today.received)} to="/emails"
            hint={`询盘 ${s.today.inquiries} · 有价值 ${s.today.valuable} · 垃圾 ${s.today.junk}`} />
          <Stat label="今日新增联系人" value={fmtNumber(s.today.new_contacts)} to="/contacts"
            hint={`累计 ${fmtNumber(s.totals.contacts)} 人 · ${fmtNumber(s.totals.companies)} 家公司`} />
          <Stat label="今日 AI 费用" value={fmtMoney(s.today.ai_cost)} to="/usage" hint={`调用 ${s.today.ai_calls} 次`} />
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[1fr_420px]">
        <DailyChart />
        <Card>
          <CardHeader>
            <CardTitle>后台任务</CardTitle>
            <CardDescription>
              {s ? `分析队列 ${s.totals.queue} 封 · 待推送 ${s.totals.outbox} 条` : "加载中"}
              {s?.dry_run && <Badge variant="secondary" className="ml-2">演练模式</Badge>}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {(s?.workers ?? []).map((w) => (
              <div key={w.name} className="flex items-start gap-3">
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", STATE[w.state]?.dot)} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2 text-sm">
                    <span className="font-medium">{w.label}</span>
                    <span className="shrink-0 text-xs text-muted-foreground">{STATE[w.state]?.label ?? w.state}</span>
                  </div>
                  <p className="truncate text-xs text-muted-foreground" title={w.detail}>
                    {w.detail || (w.last_ok_at ? `最近正常 ${fmtRelative(w.last_ok_at)}` : "")}
                  </p>
                  {w.state === "error" && w.last_error && (
                    <p className="mt-0.5 line-clamp-2 text-xs text-destructive" title={w.last_error}>
                      {w.last_error}
                    </p>
                  )}
                  {Object.keys(w.counters).length > 0 && (
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      {Object.entries(w.counters)
                        .map(([k, v]) => `${COUNTER_LABEL[k] ?? k} ${v}`)
                        .join(" · ")}
                      <span className="opacity-60">（本次启动）</span>
                    </p>
                  )}
                </div>
              </div>
            ))}
            {s && s.mailboxes.length > 0 && (
              <div className="border-t pt-3 text-xs text-muted-foreground">
                {s.mailboxes.map((m) => (
                  <div key={m.folder} className="flex justify-between">
                    <span>{m.folder}</span>
                    <span>已处理到 UID {m.last_uid}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  )
}
