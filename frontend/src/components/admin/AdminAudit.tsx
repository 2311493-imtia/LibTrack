// AdminAudit: the activity log with filters, search, pagination and CSV export.

import { useCallback, useEffect, useState } from "react"
import { downloadCsv, fetchAuditLogs } from "../../api"
import type { AuditEntry, Page } from "../../types"
import Pager from "./Pager"

interface Props {
  notify: (message: string, type?: "success" | "error") => void
}

const ACTIONS = [
  "login_success", "login_failure", "login_rate_limited", "logout", "signup", "password_changed",
  "password_change_failed", "profile_updated", "role_changed", "user_banned", "user_unbanned",
  "session_revoked", "refresh_token_reuse", "book_deleted", "book_hidden", "book_unhidden",
  "group_created", "group_renamed", "group_deleted", "group_member_added", "group_member_removed",
  "group_member_updated", "export",
]
const LIMIT = 25

export default function AdminAudit({ notify }: Props) {
  const [action, setAction] = useState("")
  const [q, setQ] = useState("")
  const [ip, setIp] = useState("")
  const [dateFrom, setDateFrom] = useState("")
  const [dateTo, setDateTo] = useState("")
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Page<AuditEntry> | null>(null)
  const [error, setError] = useState("")

  // Dates are sent as the start / end of the chosen day.
  const filters = {
    action, q, ip,
    date_from: dateFrom ? `${dateFrom}T00:00:00` : "",
    date_to: dateTo ? `${dateTo}T23:59:59` : "",
  }

  const load = useCallback(async () => {
    setError("")
    try {
      setPage(await fetchAuditLogs({ ...filters, limit: LIMIT, offset }))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load the activity log")
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [action, q, ip, dateFrom, dateTo, offset])

  useEffect(() => { load() }, [load])

  const reset = (fn: (v: string) => void) => (v: string) => { fn(v); setOffset(0) }

  return (
    <div className="panel">
      <div className="toolbar">
        <select className="filter-select" value={action} onChange={(e) => reset(setAction)(e.target.value)}>
          <option value="">All events</option>
          {ACTIONS.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
        <input className="search-input" placeholder="Search email, IP or browser…" value={q}
          onChange={(e) => reset(setQ)(e.target.value)} />
        <input className="search-input" placeholder="IP address" value={ip} onChange={(e) => reset(setIp)(e.target.value)} />
        <input type="date" aria-label="From date" value={dateFrom} onChange={(e) => reset(setDateFrom)(e.target.value)} />
        <input type="date" aria-label="To date" value={dateTo} onChange={(e) => reset(setDateTo)(e.target.value)} />
        <button className="btn btn-secondary"
          onClick={() => downloadCsv("audit-logs", filters).catch((e) => notify(String(e.message), "error"))}>
          ⬇ Export CSV
        </button>
      </div>
      {error && <div className="error-box">{error}</div>}
      {!page && !error && <div className="loading-block">Loading activity…</div>}
      {page && page.items.length === 0 && <div className="empty-state">No events match these filters.</div>}
      {page && page.items.length > 0 && (
        <>
          <div className="table-wrap">
            <table className="book-table">
              <thead>
                <tr><th>Time</th><th>Event</th><th>User</th><th>Target</th><th>IP</th><th>Browser</th><th>Details</th></tr>
              </thead>
              <tbody>
                {page.items.map((a) => (
                  <tr key={a.id}>
                    <td>{new Date(a.created_at).toLocaleString()}</td>
                    <td><span className="badge">{a.action}</span></td>
                    <td>{a.actor_email || (a.actor_id ? `#${a.actor_id}` : "—")}</td>
                    <td>{a.target_type ? `${a.target_type} ${a.target_id ?? ""}` : "—"}</td>
                    <td>{a.ip || "—"}</td>
                    <td>{a.user_agent || "—"}</td>
                    <td className="muted">{a.details ? JSON.stringify(a.details) : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager total={page.total} limit={page.limit} offset={page.offset} onChange={setOffset} />
        </>
      )}
    </div>
  )
}
