import { useEffect, useMemo, useState, type ReactNode } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, Link2, Loader2, Save, XCircle } from "lucide-react"
import { toast } from "sonner"

import { PageHeader } from "@/components/common"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { api, type SettingField, type SettingsResponse, type TestResult } from "@/lib/api"

const MASK = "••••••••"
type Values = Record<string, unknown>

function FieldInput({ field, value, onChange }: { field: SettingField; value: unknown; onChange: (v: unknown) => void }) {
  const id = `f-${field.key}`
  let control: ReactNode
  if (field.type === "bool") {
    return (
      <div className="flex items-start justify-between gap-4 py-1">
        <div className="space-y-1">
          <Label htmlFor={id}>{field.label}</Label>
          {field.help && <p className="text-xs text-muted-foreground">{field.help}</p>}
        </div>
        <Switch id={id} checked={Boolean(value)} onCheckedChange={onChange} />
      </div>
    )
  }
  if (field.type === "select") {
    control = (
      <Select value={String(value ?? "")} onValueChange={onChange}>
        <SelectTrigger id={id} className="w-full sm:w-72"><SelectValue /></SelectTrigger>
        <SelectContent>
          {field.options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
        </SelectContent>
      </Select>
    )
  } else if (field.type === "text") {
    control = <Textarea id={id} rows={field.key === "reply_template" ? 7 : 3} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
  } else if (field.secret) {
    const isSet = value === MASK
    control = (
      <Input id={id} type="password" autoComplete="new-password" placeholder={isSet ? "已保存（不修改请留空）" : "未填写"}
        value={isSet ? "" : String(value ?? "")} onChange={(e) => onChange(e.target.value || (isSet ? MASK : ""))} />
    )
  } else if (field.type === "list") {
    const text = Array.isArray(value) ? value.join(", ") : String(value ?? "")
    control = <Input id={id} value={text} onChange={(e) => onChange(e.target.value)} placeholder="多个用逗号分隔" />
  } else {
    control = (
      <Input id={id} type={field.type === "int" || field.type === "float" ? "number" : "text"}
        step={field.type === "float" ? "0.01" : undefined} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
    )
  }
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{field.label}</Label>
      {control}
      {field.help && <p className="text-xs text-muted-foreground">{field.help}</p>}
    </div>
  )
}

function TestButton({ target, label, values, onResult }: { target: string; label: string; values: Values; onResult?: (r: TestResult) => void }) {
  const [result, setResult] = useState<TestResult | null>(null)
  const m = useMutation({
    mutationFn: () => api.post<TestResult>(`/settings/test/${target}`, { values }),
    onSuccess: (r) => {
      setResult(r)
      onResult?.(r)
    },
    onError: (e) => setResult({ ok: false, message: (e as Error).message }),
  })
  return (
    <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center">
      <Button type="button" variant="outline" size="sm" onClick={() => m.mutate()} disabled={m.isPending}>
        {m.isPending && <Loader2 className="animate-spin" />} {label}
      </Button>
      {result && (
        <span className={`flex items-start gap-1 text-sm ${result.ok ? "text-emerald-600 dark:text-emerald-400" : "text-destructive"}`}>
          {result.ok ? <CheckCircle2 className="mt-0.5 size-4 shrink-0" /> : <XCircle className="mt-0.5 size-4 shrink-0" />}
          <span className="break-all">{result.message}</span>
        </span>
      )}
    </div>
  )
}

function BindBox({ channel, bound }: { channel: "telegram" | "feishu"; bound: string }) {
  const [code, setCode] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => api.post<{ code: string }>(`/bind/${channel}`),
    onSuccess: (r) => setCode(r.code),
    onError: (e) => toast.error((e as Error).message),
  })
  return (
    <div className="space-y-2 rounded-lg border border-dashed p-3">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span>会话：</span>
        {bound ? <Badge variant="secondary">已绑定 {bound}</Badge> : <Badge variant="outline">未绑定</Badge>}
        <Button type="button" variant="outline" size="sm" onClick={() => m.mutate()} disabled={m.isPending}>
          <Link2 /> {bound ? "重新绑定" : "生成绑定码"}
        </Button>
      </div>
      {code && (
        <p className="text-sm">
          请先<strong>保存设置</strong>，然后在{channel === "telegram" ? " Telegram 里给你的机器人" : "飞书里给机器人（私聊或在群里 @它）"}
          发送：<code className="mx-1 rounded bg-muted px-1.5 py-0.5 font-mono text-base">绑定 {code}</code>
          10 分钟内有效，绑定后刷新本页即可看到。
        </p>
      )}
    </div>
  )
}

function Group({ title, description, fields, values, set, children }: {
  title: string; description?: string; fields: SettingField[]; values: Values; set: (k: string, v: unknown) => void; children?: ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-4 md:grid-cols-2">
          {fields.map((f) => (
            <div key={f.key} className={f.type === "text" || f.type === "bool" ? "md:col-span-2" : ""}>
              <FieldInput field={f} value={values[f.key]} onChange={(v) => set(f.key, v)} />
            </div>
          ))}
        </div>
        {children}
      </CardContent>
    </Card>
  )
}

function PasswordCard() {
  const [oldPw, setOld] = useState("")
  const [newPw, setNew] = useState("")
  const m = useMutation({
    mutationFn: () => api.post("/auth/password", { old_password: oldPw, new_password: newPw }),
    onSuccess: () => {
      toast.success("密码已修改")
      setOld("")
      setNew("")
    },
    onError: (e) => toast.error((e as Error).message),
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>管理员密码</CardTitle>
        <CardDescription>修改后其他已登录的浏览器需要重新登录。</CardDescription>
      </CardHeader>
      <CardContent className="grid max-w-md gap-3">
        <Input type="password" placeholder="原密码" value={oldPw} onChange={(e) => setOld(e.target.value)} autoComplete="current-password" />
        <Input type="password" placeholder="新密码（至少 8 位）" value={newPw} onChange={(e) => setNew(e.target.value)} autoComplete="new-password" />
        <Button className="w-fit" onClick={() => m.mutate()} disabled={m.isPending || !oldPw || newPw.length < 8}>修改密码</Button>
      </CardContent>
    </Card>
  )
}

export default function SettingsPage() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["settings"], queryFn: () => api.get<SettingsResponse>("/settings") })
  const [draft, setDraft] = useState<Values>({})
  const [folders, setFolders] = useState<string[]>([])
  useEffect(() => setDraft({}), [q.data])

  const values = useMemo(() => ({ ...(q.data?.values ?? {}), ...draft }), [q.data, draft])
  const set = (k: string, v: unknown) => setDraft((d) => ({ ...d, [k]: v }))
  const dirty = Object.keys(draft).length > 0
  const byGroup = (g: string) => (q.data?.fields ?? []).filter((f) => f.group === g)
  const pick = (keys: string[]) => (q.data?.fields ?? []).filter((f) => keys.includes(f.key))

  const save = useMutation({
    mutationFn: () => api.put<{ changed: string[] }>("/settings", { values: draft }),
    onSuccess: (r) => {
      toast.success(r.changed.length ? `已保存 ${r.changed.length} 项，后台任务会自动重启` : "没有变化")
      qc.invalidateQueries({ queryKey: ["settings"] })
      qc.invalidateQueries({ queryKey: ["status"] })
    },
    onError: (e) => toast.error((e as Error).message),
  })

  if (!q.data) return <Skeleton className="h-96" />
  const channel = String(values.notify_channel)
  const monitor = Array.isArray(values.monitor_folders) ? (values.monitor_folders as string[]) : String(values.monitor_folders ?? "").split(",").map((s) => s.trim()).filter(Boolean)

  return (
    <>
      <PageHeader
        title="设置"
        description="修改后点「保存」才会生效。测试按钮会使用当前填写的内容（包括未保存的）。"
        actions={
          <Button onClick={() => save.mutate()} disabled={!dirty || save.isPending}>
            {save.isPending ? <Loader2 className="animate-spin" /> : <Save />} 保存{dirty ? `（${Object.keys(draft).length} 项修改）` : ""}
          </Button>
        }
      />
      <Tabs defaultValue="mail" className="space-y-1">
        <TabsList className="flex h-auto flex-wrap justify-start">
          <TabsTrigger value="mail">邮箱</TabsTrigger>
          <TabsTrigger value="notify">通知渠道</TabsTrigger>
          <TabsTrigger value="ai">AI 分析</TabsTrigger>
          <TabsTrigger value="reply">自动回复</TabsTrigger>
          <TabsTrigger value="data">数据保留</TabsTrigger>
          <TabsTrigger value="account">账户</TabsTrigger>
        </TabsList>

        <TabsContent value="mail" className="space-y-4">
          <Group title="邮箱账号" description="系统只读取新邮件，不会改动邮件的已读/未读状态。" fields={byGroup("mail")} values={values} set={set}>
            <div className="flex flex-col gap-2">
              <TestButton target="imap" label="测试 IMAP（收信）" values={draft} onResult={(r) => setFolders(r.folders ?? [])} />
              <TestButton target="smtp" label="测试 SMTP（发信）" values={draft} />
            </div>
            {folders.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-sm text-muted-foreground">服务器上的文件夹（点击加入/移出监控）：</p>
                <div className="flex flex-wrap gap-1.5">
                  {folders.map((f) => {
                    const on = monitor.includes(f)
                    return (
                      <Badge key={f} variant={on ? "default" : "outline"} className="cursor-pointer font-normal"
                        onClick={() => set("monitor_folders", on ? monitor.filter((x) => x !== f) : [...monitor, f])}>
                        {f}
                      </Badge>
                    )
                  })}
                </div>
              </div>
            )}
          </Group>
        </TabsContent>

        <TabsContent value="notify" className="space-y-4">
          <Group title="通知与审核" description="新询盘推送到哪里；在对应的聊天里回复编号即可自动回复客户。" fields={byGroup("notify")} values={values} set={set} />
          {(channel === "telegram" || channel === "both") && (
            <Group title="Telegram" description="在 Telegram 找 @BotFather 创建机器人，拿到 Bot Token。" fields={byGroup("telegram")} values={values} set={set}>
              <BindBox channel="telegram" bound={String(q.data.values.telegram_chat_id ?? "")} />
              <TestButton target="telegram" label="测试 Telegram" values={draft} />
            </Group>
          )}
          {(channel === "feishu" || channel === "both") && (
            <Group title="飞书" fields={byGroup("feishu")} values={values} set={set}>
              <Alert>
                <AlertDescription className="space-y-1 text-xs leading-relaxed">
                  <p>1. 在飞书开放平台创建「企业自建应用」，在「应用能力」里开启<b>机器人</b>。</p>
                  <p>2. 「权限管理」开通：获取与发送单聊、群组消息（im:message）、接收群聊中@机器人消息、读取用户发给机器人的单聊消息。</p>
                  <p>3. 「事件与回调」选择<b>使用长连接接收事件</b>，添加事件「接收消息 v2.0（im.message.receive_v1）」。不需要公网地址。</p>
                  <p>4. 发布应用版本，把 App ID / App Secret 填到这里并保存，再用绑定码绑定会话。</p>
                </AlertDescription>
              </Alert>
              <BindBox channel="feishu" bound={String(q.data.values.feishu_chat_id ?? "")} />
              <TestButton target="feishu" label="测试飞书" values={draft} />
            </Group>
          )}
        </TabsContent>

        <TabsContent value="ai" className="space-y-4">
          <Group title="DeepSeek" description="每封新邮件调用一次 AI：判断分类、翻译总结、提取联系人与公司信息。"
            fields={pick(["deepseek_api_key", "deepseek_base_url", "deepseek_model", "max_email_chars", "analyzer_concurrency", "company_profile"])}
            values={values} set={set}>
            <TestButton target="deepseek" label="测试 DeepSeek" values={draft} />
          </Group>
          <Group title="计费单价" description="用于统计费用，请按 DeepSeek 官网当前价格填写。"
            fields={pick(["price_input_cache_hit", "price_input_cache_miss", "price_output"])} values={values} set={set} />
        </TabsContent>

        <TabsContent value="reply" className="space-y-4">
          <Group title="自动回复" description="审核通过后，以监控邮箱的身份回复所有人（发件人 + 原抄送 + 额外抄送），并附上原邮件。"
            fields={byGroup("reply")} values={values} set={set} />
        </TabsContent>

        <TabsContent value="data" className="space-y-4">
          <Group title="数据保留" description="联系人、公司和有价值的邮件记录永久保留；下面这些会按天数自动清理。"
            fields={byGroup("data")} values={values} set={set} />
        </TabsContent>

        <TabsContent value="account" className="space-y-4">
          <PasswordCard />
        </TabsContent>
      </Tabs>
    </>
  )
}
