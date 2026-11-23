import { useState, type FormEvent } from "react"
import { MailCheck } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

export default function LoginPage({ setup, onDone }: { setup: boolean; onDone: () => void }) {
  const [password, setPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError("")
    if (setup && password !== confirm) {
      setError("两次输入的密码不一致")
      return
    }
    setBusy(true)
    try {
      await api.post(setup ? "/auth/setup" : "/auth/login", { password })
      onDone()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid min-h-svh place-items-center bg-muted/40 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="text-center">
          <div className="mx-auto mb-2 grid size-10 place-items-center rounded-lg bg-primary text-primary-foreground">
            <MailCheck className="size-5" />
          </div>
          <CardTitle>询盘助手</CardTitle>
          <CardDescription>{setup ? "第一次使用，请设置管理员密码" : "请输入管理员密码"}</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="pw">{setup ? "新密码（至少 8 位）" : "密码"}</Label>
              <Input id="pw" type="password" autoFocus autoComplete={setup ? "new-password" : "current-password"}
                value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            {setup && (
              <div className="space-y-2">
                <Label htmlFor="pw2">再输入一次</Label>
                <Input id="pw2" type="password" autoComplete="new-password" value={confirm}
                  onChange={(e) => setConfirm(e.target.value)} />
              </div>
            )}
            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy || !password}>
              {setup ? "设置并进入" : "登录"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
