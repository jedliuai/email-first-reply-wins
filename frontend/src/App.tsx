import { useEffect } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Navigate, Route, Routes } from "react-router-dom"

import { AppLayout } from "@/components/layout"
import { Skeleton } from "@/components/ui/skeleton"
import { api } from "@/lib/api"
import CompaniesPage from "@/pages/Companies"
import ContactsPage from "@/pages/Contacts"
import DashboardPage from "@/pages/Dashboard"
import EmailsPage from "@/pages/Emails"
import EventsPage from "@/pages/Events"
import LoginPage from "@/pages/Login"
import SettingsPage from "@/pages/Settings"
import TicketsPage from "@/pages/Tickets"
import UsagePage from "@/pages/Usage"

interface Me {
  setup_required: boolean
  authenticated: boolean
  version: string
}

export default function App() {
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get<Me>("/auth/me"), staleTime: 60_000 })

  useEffect(() => {
    const onExpired = () => qc.setQueryData<Me>(["me"], (old) => (old ? { ...old, authenticated: false } : old))
    window.addEventListener("auth:expired", onExpired)
    return () => window.removeEventListener("auth:expired", onExpired)
  }, [qc])

  if (me.isLoading) {
    return (
      <div className="grid min-h-svh place-items-center">
        <Skeleton className="h-8 w-40" />
      </div>
    )
  }
  if (me.isError || !me.data) {
    return (
      <div className="grid min-h-svh place-items-center p-6 text-center text-sm text-muted-foreground">
        无法连接到服务，请确认容器正在运行后刷新页面。
      </div>
    )
  }
  if (!me.data.authenticated) {
    return <LoginPage setup={me.data.setup_required} onDone={() => qc.invalidateQueries()} />
  }

  return (
    <Routes>
      <Route element={<AppLayout version={me.data.version} />}>
        <Route index element={<DashboardPage />} />
        <Route path="tickets" element={<TicketsPage />} />
        <Route path="emails" element={<EmailsPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="companies" element={<CompaniesPage />} />
        <Route path="usage" element={<UsagePage />} />
        <Route path="events" element={<EventsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
