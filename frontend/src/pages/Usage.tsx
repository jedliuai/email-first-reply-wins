import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"

import { EmptyRow, LoadingRows, PageHeader } from "@/components/common"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"
import { fmtMoney, fmtNumber } from "@/lib/format"

interface UsageRow {
  day: string
  calls: number
  failures: number
  prompt_tokens: number
  completion_tokens: number
  cache_hit_tokens: number
  cost: number
  avg_latency_ms: number | null
}

const costConfig = { cost: { label: "费用（元）", color: "var(--chart-1)" } } satisfies ChartConfig
const tokenConfig = {
  prompt_tokens: { label: "输入 tokens", color: "var(--chart-2)" },
  completion_tokens: { label: "输出 tokens", color: "var(--chart-3)" },
} satisfies ChartConfig

export default function UsagePage() {
  const [days, setDays] = useState("30")
  const q = useQuery({
    queryKey: ["stats-ai", days],
    queryFn: () => api.get<{ rows: UsageRow[]; month: { calls: number; cost: number; tokens: number } }>(`/stats/ai?days=${days}`),
  })
  const rows = (q.data?.rows ?? []).map((r) => ({ ...r, label: r.day.slice(5), cost: Number(r.cost) }))
  const total = rows.reduce(
    (a, r) => ({ calls: a.calls + r.calls, cost: a.cost + r.cost, failures: a.failures + r.failures }),
    { calls: 0, cost: 0, failures: 0 },
  )

  return (
    <>
      <PageHeader
        title="AI 用量"
        description="每次调用 DeepSeek 的 token 和费用。单价可在「设置 → AI 分析」中修改。"
        actions={
          <Tabs value={days} onValueChange={setDays}>
            <TabsList>
              <TabsTrigger value="7">7 天</TabsTrigger>
              <TabsTrigger value="30">30 天</TabsTrigger>
              <TabsTrigger value="90">90 天</TabsTrigger>
            </TabsList>
          </Tabs>
        }
      />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          ["本月费用", fmtMoney(q.data?.month.cost)],
          ["本月调用", fmtNumber(q.data?.month.calls)],
          [`近 ${days} 天费用`, fmtMoney(total.cost)],
          [`近 ${days} 天失败`, `${total.failures} / ${total.calls}`],
        ].map(([label, value]) => (
          <Card key={label} className="gap-1 py-4">
            <CardHeader className="px-4">
              <CardDescription>{label}</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>每日费用</CardTitle></CardHeader>
          <CardContent>
            <ChartContainer config={costConfig} className="h-56 w-full">
              <BarChart data={rows} margin={{ left: 0, right: 4 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={16} />
                <YAxis tickLine={false} axisLine={false} width={48} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <Bar dataKey="cost" fill="var(--color-cost)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ChartContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>每日 tokens</CardTitle></CardHeader>
          <CardContent>
            <ChartContainer config={tokenConfig} className="h-56 w-full">
              <BarChart data={rows} margin={{ left: 0, right: 4 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={16} />
                <YAxis tickLine={false} axisLine={false} width={56} />
                <ChartTooltip content={<ChartTooltipContent />} />
                <Bar dataKey="prompt_tokens" stackId="t" fill="var(--color-prompt_tokens)" />
                <Bar dataKey="completion_tokens" stackId="t" fill="var(--color-completion_tokens)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ChartContainer>
          </CardContent>
        </Card>
      </div>
      <div className="overflow-x-auto rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>日期</TableHead>
              <TableHead className="text-right">调用</TableHead>
              <TableHead className="text-right">失败</TableHead>
              <TableHead className="text-right">输入</TableHead>
              <TableHead className="text-right hidden sm:table-cell">缓存命中</TableHead>
              <TableHead className="text-right">输出</TableHead>
              <TableHead className="text-right hidden sm:table-cell">平均耗时</TableHead>
              <TableHead className="text-right">费用</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {q.isLoading ? (
              <LoadingRows cols={8} rows={4} />
            ) : !rows.length ? (
              <EmptyRow cols={8} />
            ) : (
              [...rows].reverse().map((r) => (
                <TableRow key={r.day}>
                  <TableCell>{r.day}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.calls}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.failures}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtNumber(r.prompt_tokens)}</TableCell>
                  <TableCell className="text-right tabular-nums hidden sm:table-cell">{fmtNumber(r.cache_hit_tokens)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtNumber(r.completion_tokens)}</TableCell>
                  <TableCell className="text-right tabular-nums hidden sm:table-cell">
                    {r.avg_latency_ms ? `${(Number(r.avg_latency_ms) / 1000).toFixed(1)} 秒` : "—"}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMoney(r.cost)}</TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
    </>
  )
}
