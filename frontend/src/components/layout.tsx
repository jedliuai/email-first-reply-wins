import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Bot,
  Building2,
  ClipboardCheck,
  Gauge,
  LogOut,
  Mail,
  MailCheck,
  ScrollText,
  Settings,
  Users,
} from "lucide-react"
import { NavLink, Outlet, useLocation } from "react-router-dom"

import { Separator } from "@/components/ui/separator"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar"
import { api, type StatusResponse } from "@/lib/api"

const NAV = [
  {
    label: "工作台",
    items: [
      { to: "/", label: "运行总览", icon: Gauge },
      { to: "/tickets", label: "询盘审核", icon: ClipboardCheck, badge: "pending" as const },
      { to: "/emails", label: "邮件记录", icon: Mail },
    ],
  },
  {
    label: "客户资源库",
    items: [
      { to: "/contacts", label: "联系人", icon: Users },
      { to: "/companies", label: "公司", icon: Building2 },
    ],
  },
  {
    label: "系统",
    items: [
      { to: "/usage", label: "AI 用量", icon: Bot },
      { to: "/events", label: "运行日志", icon: ScrollText },
      { to: "/settings", label: "设置", icon: Settings },
    ],
  },
]

function NavItems() {
  const { pathname } = useLocation()
  const { setOpenMobile } = useSidebar()
  const status = useQuery({
    queryKey: ["status"],
    queryFn: () => api.get<StatusResponse>("/status"),
    refetchInterval: 10_000,
  })
  const pending = status.data?.totals.pending_tickets ?? 0
  return (
    <>
      {NAV.map((group) => (
        <SidebarGroup key={group.label}>
          <SidebarGroupLabel>{group.label}</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {group.items.map((item) => {
                const active = item.to === "/" ? pathname === "/" : pathname.startsWith(item.to)
                return (
                  <SidebarMenuItem key={item.to}>
                    <SidebarMenuButton asChild isActive={active} tooltip={item.label}>
                      <NavLink to={item.to} onClick={() => setOpenMobile(false)}>
                        <item.icon />
                        <span>{item.label}</span>
                      </NavLink>
                    </SidebarMenuButton>
                    {"badge" in item && pending > 0 && <SidebarMenuBadge>{pending}</SidebarMenuBadge>}
                  </SidebarMenuItem>
                )
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      ))}
    </>
  )
}

export function AppLayout({ version }: { version: string }) {
  const qc = useQueryClient()
  const { pathname } = useLocation()
  const current = NAV.flatMap((g) => g.items).find((i) => (i.to === "/" ? pathname === "/" : pathname.startsWith(i.to)))

  async function logout() {
    await api.post("/auth/logout")
    qc.clear()
    window.location.href = "/"
  }

  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton size="lg" asChild>
                <NavLink to="/">
                  <div className="grid aspect-square size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
                    <MailCheck className="size-4" />
                  </div>
                  <div className="grid flex-1 text-left leading-tight">
                    <span className="truncate font-semibold">询盘助手</span>
                    <span className="truncate text-xs text-muted-foreground">v{version}</span>
                  </div>
                </NavLink>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>
        <SidebarContent>
          <NavItems />
        </SidebarContent>
        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton onClick={logout} tooltip="退出登录">
                <LogOut />
                <span>退出登录</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
      </Sidebar>
      <SidebarInset className="min-w-0">
        <header className="sticky top-0 z-10 flex h-12 shrink-0 items-center gap-2 border-b bg-background/90 px-4 backdrop-blur">
          <SidebarTrigger className="-ml-1" />
          <Separator orientation="vertical" className="mr-1 data-[orientation=vertical]:h-4" />
          <span className="text-sm font-medium">{current?.label ?? ""}</span>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 space-y-5 p-4 md:p-6">
          <Outlet />
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
