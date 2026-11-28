// AccountPage: the signed-in user's profile, password and active sessions.

import { useCallback, useEffect, useState, type FormEvent } from "react"
import { changePassword, fetchMySessions, revokeMySession, revokeOtherSessions, updateProfile } from "../api"
import type { CurrentUser, SessionInfo } from "../types"

interface Props {
  currentUser: CurrentUser
  onUserChange: (user: CurrentUser) => void
  notify: (message: string, type?: "success" | "error") => void
}

export default function AccountPage({ currentUser, onUserChange, notify }: Props) {
  const [name, setName] = useState(currentUser.name)
  const [email, setEmail] = useState(currentUser.email)
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const loadSessions = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setSessions(await fetchMySessions())
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sessions")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadSessions()
  }, [loadSessions])

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    try {
      await action()
      notify(success)
      return true
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error")
      return false
    } finally {
      setBusy(false)
    }
  }

  async function handleProfile(e: FormEvent) {
    e.preventDefault()
    const changes: { name?: string; email?: string } = {}
    if (name.trim() && name.trim() !== currentUser.name) changes.name = name.trim()
    if (email.trim() && email.trim().toLowerCase() !== currentUser.email) changes.email = email.trim()
    if (!changes.name && !changes.email) return
    await run(async () => onUserChange(await updateProfile(changes)), "Profile updated.")
  }

  async function handlePassword(e: FormEvent) {
    e.preventDefault()
    if (!currentPassword || !newPassword) return
    const ok = await run(() => changePassword(currentPassword, newPassword), "Password changed. Other sessions were signed out.")
    setCurrentPassword("")
    setNewPassword("")
    if (ok) loadSessions()
  }

  return (
    <div>
      <div className="panel">
        <h3>Profile</h3>
        <p className="muted">Role: {currentUser.role}</p>
        <form className="book-form" onSubmit={handleProfile}>
          <div className="form-row">
            <label>
              Name
              <input value={name} maxLength={100} onChange={(e) => setName(e.target.value)} />
            </label>
            <label>
              Email
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
          </div>
          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={busy}>
              Save profile
            </button>
          </div>
        </form>
      </div>

      <div className="panel">
        <h3>Change password</h3>
        <form className="book-form" onSubmit={handlePassword}>
          <div className="form-row">
            <label>
              Current password
              <input
                type="password"
                value={currentPassword}
                autoComplete="current-password"
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </label>
            <label>
              New password
              <input
                type="password"
                value={newPassword}
                autoComplete="new-password"
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </label>
          </div>
          <p className="muted">At least 8 characters, with a letter and a digit.</p>
          <div className="form-actions">
            <button type="submit" className="btn btn-primary" disabled={busy || !currentPassword || !newPassword}>
              Change password
            </button>
          </div>
        </form>
      </div>

      <div className="panel">
        <div className="details-header">
          <h3>Active sessions</h3>
          <button
            className="btn btn-secondary"
            disabled={busy || sessions.length < 2}
            onClick={() => run(revokeOtherSessions, "Other sessions signed out.").then(loadSessions)}
          >
            Sign out all other sessions
          </button>
        </div>
        {loading && <div className="loading-block">Loading sessions…</div>}
        {!loading && error && <div className="error-box">{error}</div>}
        {!loading && !error && sessions.length === 0 && <div className="empty-state">No active sessions.</div>}
        {!loading && !error && sessions.length > 0 && (
          <div className="table-wrap">
            <table className="book-table">
              <thead>
                <tr>
                  <th>Device / browser</th>
                  <th>IP</th>
                  <th>Signed in</th>
                  <th>Last active</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map((s) => (
                  <tr key={s.id}>
                    <td>
                      {s.user_agent || "Unknown"} {s.current && <span className="badge">This device</span>}
                    </td>
                    <td>{s.last_ip || "—"}</td>
                    <td>{new Date(s.created_at).toLocaleString()}</td>
                    <td>{new Date(s.last_used_at).toLocaleString()}</td>
                    <td className="actions">
                      {!s.current && (
                        <button
                          className="btn btn-sm btn-danger"
                          disabled={busy}
                          onClick={() => run(() => revokeMySession(s.id), "Session signed out.").then(loadSessions)}
                        >
                          Sign out
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
