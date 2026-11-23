export const EMAIL_CATEGORIES: Record<string, string> = {
  inquiry: "新客户询盘",
  customer: "客户往来",
  forwarder: "货代物流",
  supplier: "供应商",
  service: "服务商",
  other_business: "其他商务",
  internal: "内部邮件",
  notification: "系统通知",
  marketing: "营销推广",
  spam: "垃圾邮件",
  scam: "诈骗钓鱼",
}

export const JUNK = new Set(["notification", "marketing", "spam", "scam"])

export const CONTACT_CATEGORIES: Record<string, string> = {
  customer: "客户",
  forwarder: "货代",
  supplier: "供应商",
  service: "服务商",
  other: "其他",
  internal: "内部",
}

export const TICKET_STATUS: Record<string, string> = {
  pending_review: "待审核",
  sending: "发送中",
  replied: "已回复",
  skipped: "已跳过",
  error: "发送失败",
}

export const EMAIL_STATUS: Record<string, string> = {
  pending: "排队中",
  analyzing: "分析中",
  done: "已分析",
  failed: "失败",
  skipped: "已跳过",
}

export const SKIP_REASON: Record<string, string> = {
  own_auto_reply: "本系统发出的自动回复",
  duplicate: "重复邮件（其他文件夹已有）",
}

export const CONFIDENCE: Record<string, string> = {
  high: "高",
  medium: "中",
  low: "低",
  uncertain: "拿不准",
}

export const ROLE: Record<string, string> = { from: "发件人", to: "收件人", cc: "抄送", signature: "签名中" }

export const CHANNEL: Record<string, string> = { telegram: "Telegram", feishu: "飞书", web: "网页" }

/** Category -> tailwind classes for a soft tinted badge. */
export function categoryTone(cat: string | null | undefined): string {
  switch (cat) {
    case "inquiry":
    case "customer":
      return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
    case "forwarder":
      return "bg-sky-500/10 text-sky-700 dark:text-sky-400"
    case "supplier":
      return "bg-violet-500/10 text-violet-700 dark:text-violet-400"
    case "service":
    case "other_business":
    case "other":
      return "bg-amber-500/10 text-amber-700 dark:text-amber-400"
    case "scam":
      return "bg-red-500/10 text-red-700 dark:text-red-400"
    case "spam":
    case "marketing":
    case "notification":
    case "internal":
      return "bg-muted text-muted-foreground"
    default:
      return "bg-muted text-muted-foreground"
  }
}

export function ticketTone(status: string): string {
  switch (status) {
    case "pending_review":
      return "bg-amber-500/10 text-amber-700 dark:text-amber-400"
    case "replied":
      return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
    case "error":
      return "bg-red-500/10 text-red-700 dark:text-red-400"
    default:
      return "bg-muted text-muted-foreground"
  }
}

const dtf = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
})

export function fmtTime(value: string | null | undefined): string {
  if (!value) return "—"
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? value : dtf.format(d).replace(/\//g, "-")
}

export function fmtRelative(value: string | null | undefined): string {
  if (!value) return "—"
  const diff = (Date.now() - new Date(value).getTime()) / 1000
  if (diff < 60) return "刚刚"
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  return fmtTime(value)
}

export const fmtTicket = (no: number) => String(no).padStart(3, "0")

export const fmtNumber = (n: number | null | undefined) => (n ?? 0).toLocaleString("zh-CN")

export const fmtMoney = (n: number | null | undefined) => `¥${(Number(n) || 0).toFixed((Number(n) || 0) < 1 ? 4 : 2)}`
