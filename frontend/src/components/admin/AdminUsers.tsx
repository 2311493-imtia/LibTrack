// AdminUsers: user list (search, filters, pagination, bulk ban/unban, CSV)
// and a detail view with the user's books, groups, sessions and activity.

import { useCallback, useEffect, useState } from "react"
import {
  banUser,
  bulkBanUsers,
  changeUserRole,
  downloadCsv,
  fetchAdminUser,
  fetchAdminUsers,
  revokeUserSessions,
  unbanUser,
} from "../../api"
import type { AdminUser, CurrentUser, Page, UserDetail } from "../../types"
import Pager from "./Pager"

interface Props {
  currentUser: CurrentUser
  notify: (message: string, type?: "success" | "error") => void
}

const LIMIT = 20

export default function AdminUsers({ currentUser, notify }: Props) {
  const [q, setQ] = useState("")
  const [role, setRole] = useState("")
  const [status, setStatus] = useState("")
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Page<AdminUser> | null>(null)
  const [error, setError] = useState("")
  const [selected, setSelected] = useState<number[]>([])
  const [reason, setReason] = useState("")
  const [detail, setDetail] = useState<UserDetail | null>(null)
  const [busy, setBusy] = useState(false)

  const filters = { q, role, status }

  const load = useCallback(async () => {
    setError("")
    try {
      setPage(await fetchAdminUsers({ q, role, status, limit: LIMIT, offset }))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users")
    }
  }, [q, role, status, offset])

  useEffect(() => {
    load()
  }, [load])

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    try {
      await action()
      notify(success)
      await load()
      if (detail) setDetail(await fetchAdminUser(detail.user.id))
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error")
    } finally {
      setBusy(false)
    }
  }

  function needReason(): boolean {
    if (!reason.trim()) {
      notify("Please enter a reason first.", "error")
      return false
    }
    return true
  }

  async function openDetail(id: number) {
    try {
      setDetail(await fetchAdminUser(id))
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load user", "error")
    }
  }

  const toggle = (id: number) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]))

  return (
    <div>
      <div className="toolbar">
        <input
          className="search-input"
          placeholder="Search name or email…"
          value={q}
          onChange={(e) => {
            setQ(e.target.value)
            setOffset(0)
          }}
        />
        <select className="filter-select" value={role} onChange={(e) => { setRole(e.target.value); setOffset(0) }}>
          <option value="">All roles</option>
          <option value="user">Users</option>
          <option value="admin">Admins</option>
        </select>
        <select className="filter-select" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0) }}>
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="banned">Banned</option>
        </select>
        <button className="btn btn-secondary" onClick={() => downloadCsv("users", filters).catch((e) => notify(String(e.message), "error"))}>
          ⬇ Export CSV
        </button>
      </div>

      <div className="toolbar">
        <input
          className="search-input"
          placeholder="Reason (required for ban / unban)"
          value={reason}
          maxLength={500}
          onChange={(e) => setReason(e.target.value)}
        />
        <button
          className="btn btn-danger"
          disabled={busy || selected.length === 0}
          onClick={() => needReason() && run(async () => {
            const r = await bulkBanUsers("ban", selected, reason.trim())
            notify(`Banned ${r.succeeded}, skipped ${r.failed}.`)
            setSelected([])
          }, "Bulk ban finished.")}
        >
          Ban selected ({selected.length})
        </button>
        <button
          className="btn btn-secondary"
          disabled={busy || selected.length === 0}
          onClick={() => needReason() && run(async () => {
            const r = await bulkBanUsers("unban", selected, reason.trim())
            notify(`Unbanned ${r.succeeded}, skipped ${r.failed}.`)
            setSelected([])
          }, "Bulk unban finished.")}
        >
          Unban selected
        </button>
      </div>

      {error && <div className="error-box">{error}</div>}
      {!page && !error && <div className="loading-block">Loading users…</div>}
      {page && page.items.length === 0 && <div className="empty-state">No users match these filters.</div>}
      {page && page.items.length > 0 && (
        <>
          <div className="table-wrap">
            <table className="book-table">
              <thead>
                <tr>
                  <th></th>
                  <th>ID</th>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Joined</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((u) => (
                  <tr key={u.id}>
                    <td>
                      <input
                        type="checkbox"
                        aria-label={`Select ${u.email}`}
                        checked={selected.includes(u.id)}
                        disabled={u.id === currentUser.id}
                        onChange={() => toggle(u.id)}
                      />
                    </td>
                    <td>{u.id}</td>
                    <td>{u.name}</td>
                    <td>{u.email}</td>
                    <td><span className="badge">{u.role}</span></td>
                    <td>{u.is_banned ? <span className="copies-zero">Banned</span> : "Active"}</td>
                    <td>{u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}</td>
                    <td className="actions">
                      <button className="btn btn-sm btn-secondary" onClick={() => openDetail(u.id)}>
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager total={page.total} limit={page.limit} offset={page.offset} onChange={setOffset} />
        </>
      )}

      {detail && (
        <div className="panel">
          <div className="details-header">
            <h3>
              {detail.user.name} <span className="muted">({detail.user.email})</span>
            </h3>
            <button className="btn btn-secondary" onClick={() => setDetail(null)}>Close</button>
          </div>
          <p className="muted">
            Role: {detail.user.role} · {detail.user.is_banned ? `Banned: ${detail.user.ban_reason}` : "Active"}
          </p>

          {detail.user.id !== currentUser.id && (
            <div className="toolbar">
              {detail.user.role !== "admin" && !detail.user.is_banned && (
                <button className="btn btn-danger" disabled={busy}
                  onClick={() => needReason() && run(() => banUser(detail.user.id, reason.trim()), "User banned.")}>
                  Ban (uses reason above)
                </button>
              )}
              {detail.user.is_banned && (
                <button className="btn btn-secondary" disabled={busy}
                  onClick={() => needReason() && run(() => unbanUser(detail.user.id, reason.trim()), "User unbanned.")}>
                  Unban (uses reason above)
                </button>
              )}
              <button className="btn btn-secondary" disabled={busy || detail.user.is_banned}
                onClick={() => run(() => changeUserRole(detail.user.id, detail.user.role === "admin" ? "user" : "admin"),
                  "Role changed.")}>
                Make {detail.user.role === "admin" ? "user" : "admin"}
              </button>
              <button className="btn btn-secondary" disabled={busy}
                onClick={() => run(() => revokeUserSessions(detail.user.id), "Sessions revoked.")}>
                Revoke all sessions
              </button>
            </div>
          )}

          <h4>Books ({detail.books.length})</h4>
          {detail.books.length === 0 ? <p className="muted">No personal books.</p> : (
            <ul>{detail.books.map((b) => <li key={b.id}>{b.title} — {b.author}{b.is_hidden ? " (hidden)" : ""}</li>)}</ul>
          )}
          <h4>Groups ({detail.groups.length})</h4>
          {detail.groups.length === 0 ? <p className="muted">No groups.</p> : (
            <ul>{detail.groups.map((g) => <li key={`${g.role}-${g.id}`}>{g.name} ({g.role})</li>)}</ul>
          )}
          <h4>Active sessions ({detail.sessions.length})</h4>
          {detail.sessions.length === 0 ? <p className="muted">No active sessions.</p> : (
            <ul>{detail.sessions.map((s) => (
              <li key={s.id}>{s.user_agent || "Unknown"} · {s.last_ip || "—"} · last active {new Date(s.last_used_at).toLocaleString()}</li>
            ))}</ul>
          )}
          <h4>Recent activity</h4>
          {detail.activity.length === 0 ? <p className="muted">No activity yet.</p> : (
            <div className="table-wrap">
              <table className="book-table">
                <thead><tr><th>Time</th><th>Action</th><th>IP</th><th>Browser</th></tr></thead>
                <tbody>
                  {detail.activity.map((a) => (
                    <tr key={a.id}>
                      <td>{new Date(a.created_at).toLocaleString()}</td>
                      <td>{a.action}</td>
                      <td>{a.ip || "—"}</td>
                      <td>{a.user_agent || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
