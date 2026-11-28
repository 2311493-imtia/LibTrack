// AdminDashboard: tabs for the admin-only pages. The server checks the admin
// role on every /api/admin request; this page is only shown to admins.

import { useState } from "react"
import type { CurrentUser } from "../../types"
import AdminAudit from "./AdminAudit"
import AdminModeration from "./AdminModeration"
import AdminOverview from "./AdminOverview"
import AdminSecurity from "./AdminSecurity"
import AdminUsers from "./AdminUsers"

type Tab = "overview" | "users" | "moderation" | "audit" | "security"

const TABS: { key: Tab; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "users", label: "Users" },
  { key: "moderation", label: "Moderation" },
  { key: "audit", label: "Activity log" },
  { key: "security", label: "Security" },
]

interface Props {
  currentUser: CurrentUser
  notify: (message: string, type?: "success" | "error") => void
}

export default function AdminDashboard({ currentUser, notify }: Props) {
  const [tab, setTab] = useState<Tab>("overview")
  return (
    <div>
      <div className="toolbar">
        {TABS.map((t) => (
          <button
            key={t.key}
            className={`btn ${tab === t.key ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "overview" && <AdminOverview />}
      {tab === "users" && <AdminUsers currentUser={currentUser} notify={notify} />}
      {tab === "moderation" && <AdminModeration notify={notify} />}
      {tab === "audit" && <AdminAudit notify={notify} />}
      {tab === "security" && <AdminSecurity />}
    </div>
  )
}
