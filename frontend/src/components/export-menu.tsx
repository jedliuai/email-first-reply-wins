import { Download } from "lucide-react"

import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"

/** Download the current filtered list as CSV or Excel. */
export function ExportMenu({ kind, query }: { kind: "contacts" | "companies"; query: string }) {
  const href = (format: string) => `/api/export/${kind}${query ? `${query}&` : "?"}format=${format}`
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="sm">
          <Download /> 导出
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem asChild>
          <a href={href("xlsx")}>Excel（.xlsx）</a>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <a href={href("csv")}>CSV</a>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
