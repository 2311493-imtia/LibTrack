// AdminOverview: headline statistics.

import { useEffect, useState } from "react"
import { fetchAdminStats } from "../../api"
import type { AdminStats } from "../../types"

export default function AdminOverview() {
  const [stats, setStats] = useState<AdminStats | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    fetchAdminStats()
      .then(setStats)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load statistics"))
  }, [])

  if (error) return <div className="error-box">{error}</div>
  if (!stats) return <div className="loading-block">Loading statistics…</div>

  const cards = [
    { label: "Users", value: stats.total_users, icon: "👤" },
    { label: "Admins", value: stats.admins, icon: "🛡️" },
    { label: "Banned users", value: stats.banned_users, icon: "🚫" },
    { label: "New users (7 days)", value: stats.new_users_7d, icon: "✨" },
    { label: "Books", value: stats.total_books, icon: "📚" },
    { label: "Hidden books", value: stats.hidden_books, icon: "🙈" },
    { label: "New books (7 days)", value: stats.new_books_7d, icon: "🆕" },
    { label: "Groups", value: stats.total_groups, icon: "👥" },
    { label: "New groups (7 days)", value: stats.new_groups_7d, icon: "➕" },
    { label: "Active sessions", value: stats.active_sessions, icon: "🔑" },
    { label: "Failed logins (24 h)", value: stats.failed_logins_24h, icon: "⚠️" },
  ]
  return (
    <div className="stat-grid">
      {cards.map((c) => (
        <div className="stat-card" key={c.label}>
          <div className="stat-icon">{c.icon}</div>
          <div className="stat-value">{c.value}</div>
          <div className="stat-label">{c.label}</div>
        </div>
      ))}
    </div>
  )
}
