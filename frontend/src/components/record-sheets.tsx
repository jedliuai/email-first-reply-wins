import { useEffect, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { CategoryBadge, KV, Section } from "@/components/common"
import { EmailDetailView } from "@/components/email-detail"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { Textarea } from "@/components/ui/textarea"
import { api, type CompanyRow, type ContactRow } from "@/lib/api"
import { CONTACT_CATEGORIES, EMAIL_CATEGORIES, ROLE, fmtTime } from "@/lib/format"

/** Stack of drill-down panels: email -> contact -> company -> ... */
export type Panel = { kind: "email" | "contact" | "company"; id: number }

interface ContactDetail {
  contact: ContactRow
  emails: { id: number; received_at: string; subject: string; subject_zh: string | null; category: string | null; role: string }[]
  cc_contacts: { id: number; email: string; name: string; category: string | null; times: number }[]
}

interface CompanyDetail {
  company: CompanyRow
  contacts: ContactRow[]
  emails: { id: number; received_at: string; subject: string; subject_zh: string | null; category: string | null; from_email: string }[]
}

function EditMeta({ kind, id, category, notes }: { kind: "contacts" | "companies"; id: number; category: string | null; notes: string }) {
  const qc = useQueryClient()
  const [cat, setCat] = useState(category ?? "")
  const [text, setText] = useState(notes)
  useEffect(() => {
    setCat(category ?? "")
    setText(notes)
  }, [category, notes, id])
  const save = useMutation({
    mutationFn: () => api.patch(`/${kind}/${id}`, { category: cat || undefined, notes: text }),
    onSuccess: () => {
      toast.success("已保存")
      qc.invalidateQueries({ queryKey: [kind] })
      qc.invalidateQueries({ queryKey: [kind === "contacts" ? "contact" : "company", id] })
    },
    onError: (e) => toast.error((e as Error).message),
  })
  return (
    <Section title="分类与备注">
      <div className="space-y-2">
        <Select value={cat} onValueChange={setCat}>
          <SelectTrigger className="w-40"><SelectValue placeholder="未分类" /></SelectTrigger>
          <SelectContent>
            {Object.entries(CONTACT_CATEGORIES).map(([k, v]) => (
              <SelectItem key={k} value={k}>{v}</SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Textarea placeholder="备注，例如：老客户介绍、已报价……" value={text} onChange={(e) => setText(e.target.value)} rows={3} />
        <Button size="sm" onClick={() => save.mutate()} disabled={save.isPending}>保存</Button>
      </div>
    </Section>
  )
}

function EmailList({ items, onOpen }: { items: { id: number; received_at: string; subject: string; subject_zh: string | null; category: string | null; role?: string }[]; onOpen: (p: Panel) => void }) {
  if (!items.length) return <p className="text-sm text-muted-foreground">暂无</p>
  return (
    <div className="divide-y rounded-lg border">
      {items.map((e) => (
        <button key={`${e.id}-${e.role ?? ""}`} type="button" onClick={() => onOpen({ kind: "email", id: e.id })}
          className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-muted/50">
          <span className="min-w-0 flex-1 truncate">{e.subject_zh || e.subject || "（无标题）"}</span>
          {e.role && <span className="text-xs text-muted-foreground">{ROLE[e.role]}</span>}
          <Badge variant="outline" className="font-normal">{EMAIL_CATEGORIES[e.category ?? ""] ?? "—"}</Badge>
          <span className="w-24 shrink-0 text-right text-xs text-muted-foreground">{fmtTime(e.received_at).slice(0, 10)}</span>
        </button>
      ))}
    </div>
  )
}

function ContactView({ id, onOpen }: { id: number; onOpen: (p: Panel) => void }) {
  const q = useQuery({ queryKey: ["contact", id], queryFn: () => api.get<ContactDetail>(`/contacts/${id}`) })
  if (!q.data) return <Skeleton className="h-64" />
  const { contact: c, emails, cc_contacts } = q.data
  return (
    <div className="space-y-5">
      <dl className="divide-y rounded-lg border px-3">
        <KV label="邮箱">{c.email}</KV>
        <KV label="职位">{c.title}</KV>
        <KV label="公司">
          {c.company_id ? (
            <button type="button" className="underline underline-offset-4" onClick={() => onOpen({ kind: "company", id: c.company_id! })}>
              {c.company_name || c.company_domain}
            </button>
          ) : null}
        </KV>
        <KV label="国家">{c.country}</KV>
        <KV label="电话">{c.phones.join("，")}</KV>
        <KV label="公司主营">{(c.main_products ?? []).join(", ")}</KV>
        <KV label="来信 / 被抄送">{`${c.sent_count} 次 / ${c.cc_count} 次`}</KV>
        <KV label="首次 / 最近">{`${fmtTime(c.first_seen_at)} / ${fmtTime(c.last_seen_at)}`}</KV>
      </dl>
      <EditMeta kind="contacts" id={c.id} category={c.category} notes={c.notes} />
      <Section title={`他来信时一起发送/抄送的人（${cc_contacts.length}）`}>
        {cc_contacts.length ? (
          <div className="flex flex-wrap gap-2">
            {cc_contacts.map((p) => (
              <button key={p.id} type="button" onClick={() => onOpen({ kind: "contact", id: p.id })}
                className="rounded-md border px-2 py-1 text-xs hover:bg-muted">
                {p.name ? `${p.name} ` : ""}{p.email}
                <span className="ml-1 text-muted-foreground">×{p.times}</span>
              </button>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">暂无</p>
        )}
      </Section>
      <Section title="相关邮件">
        <EmailList items={emails} onOpen={onOpen} />
      </Section>
    </div>
  )
}

function CompanyView({ id, onOpen }: { id: number; onOpen: (p: Panel) => void }) {
  const q = useQuery({ queryKey: ["company", id], queryFn: () => api.get<CompanyDetail>(`/companies/${id}`) })
  if (!q.data) return <Skeleton className="h-64" />
  const { company: co, contacts, emails } = q.data
  return (
    <div className="space-y-5">
      <dl className="divide-y rounded-lg border px-3">
        <KV label="域名">{co.domain}</KV>
        <KV label="国家">{co.country}</KV>
        <KV label="网站">{co.website}</KV>
        <KV label="简介">{co.description}</KV>
        <KV label="主要产品">
          {co.main_products.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {co.main_products.map((p) => <Badge key={p} variant="secondary" className="font-normal">{p}</Badge>)}
            </div>
          )}
        </KV>
        <KV label="来信数">{co.email_count}</KV>
        <KV label="首次 / 最近">{`${fmtTime(co.first_seen_at)} / ${fmtTime(co.last_seen_at)}`}</KV>
      </dl>
      <EditMeta kind="companies" id={co.id} category={co.category} notes={co.notes} />
      <Section title={`联系人（${contacts.length}）`}>
        <div className="divide-y rounded-lg border">
          {contacts.map((c) => (
            <button key={c.id} type="button" onClick={() => onOpen({ kind: "contact", id: c.id })}
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-muted/50">
              <span className="min-w-0 flex-1 truncate">{c.name ? `${c.name} · ` : ""}{c.email}</span>
              <span className="text-xs text-muted-foreground">来信 {c.sent_count}</span>
            </button>
          ))}
        </div>
      </Section>
      <Section title="来信记录">
        <EmailList items={emails} onOpen={onOpen} />
      </Section>
    </div>
  )
}

export function RecordSheet({ stack, setStack }: { stack: Panel[]; setStack: (s: Panel[]) => void }) {
  const top = stack[stack.length - 1]
  const push = (p: Panel) => setStack([...stack, p])
  const contactQ = useQuery({
    queryKey: ["contact", top?.id],
    queryFn: () => api.get<ContactDetail>(`/contacts/${top!.id}`),
    enabled: top?.kind === "contact",
  })
  const companyQ = useQuery({
    queryKey: ["company", top?.id],
    queryFn: () => api.get<CompanyDetail>(`/companies/${top!.id}`),
    enabled: top?.kind === "company",
  })
  let title = ""
  let badge: React.ReactNode = null
  if (top?.kind === "email") title = `邮件 #${top.id}`
  if (top?.kind === "contact") {
    const c = contactQ.data?.contact
    title = c ? c.name || c.email : "联系人"
    badge = c && <CategoryBadge value={c.category} contact />
  }
  if (top?.kind === "company") {
    const c = companyQ.data?.company
    title = c ? c.name || c.domain || "公司" : "公司"
    badge = c && <CategoryBadge value={c.category} contact />
  }
  return (
    <Sheet open={stack.length > 0} onOpenChange={(o) => !o && setStack([])}>
      <SheetContent className="w-full overflow-y-auto sm:max-w-2xl">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2 pr-8">
            <span className="truncate">{title}</span>
            {badge}
          </SheetTitle>
          <SheetDescription asChild>
            <div>
              {stack.length > 1 && (
                <button type="button" className="text-sm underline underline-offset-4" onClick={() => setStack(stack.slice(0, -1))}>
                  ← 返回上一层
                </button>
              )}
            </div>
          </SheetDescription>
        </SheetHeader>
        <div className="px-4 pb-8">
          {top?.kind === "email" && <EmailDetailView id={top.id} onOpenContact={(id) => push({ kind: "contact", id })} />}
          {top?.kind === "contact" && <ContactView id={top.id} onOpen={push} />}
          {top?.kind === "company" && <CompanyView id={top.id} onOpen={push} />}
        </div>
      </SheetContent>
    </Sheet>
  )
}
