// AdminSecurity: failed logins by IP and by account, and token-reuse alerts.

import { useEffect, useState } from "react"
import { fetchSecurity } from "../../api"
import type { FailedLoginCount, SecurityOverview } from "../../types"

function FailureTable({ title, rows, keyLabel }: { title: string; rows: FailedLoginCount[]; keyLabel: string }) {
  return (
    <div className="panel">
      <h3>{title}</h3>
      {rows.length === 0 ? <p className="muted">No failed logins in this period.</p> : (
        <div className="table-wrap">
          <table className="book-table">
            <thead><tr><th>{keyLabel}</th><th>Failures</th><th>Last attempt</th><th>Blocked now</th></tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={`${r.key}-${i}`}>
                  <td>{r.key || "unknown"}</td>
                  <td>{r.failures}</td>
                  <td>{new Date(r.last_attempt).toLocaleString()}</td>
                  <td>{r.blocked_now ? <span className="copies-zero">Yes</span> : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function AdminSecurity() {
  const [hours, setHours] = useState(24)
  const [data, setData] = useState<SecurityOverview | null>(null)
  const [error, setError] = useState("")

  useEffect(() => {
    setData(null)
    setError("")
    fetchSecurity(hours)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load security data"))
  }, [hours])

  return (
    <div>
      <div className="toolbar">
        <select className="filter-select" value={hours} onChange={(e) => setHours(Number(e.target.value))}>
          <option value={24}>Last 24 hours</option>
          <option value={168}>Last 7 days</option>
          <option value={720}>Last 30 days</option>
        </select>
      </div>
      {error && <div className="error-box">{error}</div>}
      {!data && !error && <div className="loading-block">Loading security data…</div>}
      {data && (
        <>
          <div className="stat-grid">
            <div className="stat-card"><div className="stat-value">{data.failed_logins}</div><div className="stat-label">Failed logins</div></div>
            <div className="stat-card"><div className="stat-value">{data.rate_limited_attempts}</div><div className="stat-label">Blocked by rate limit</div></div>
            <div className="stat-card"><div className="stat-value">{data.banned_users}</div><div className="stat-label">Banned users</div></div>
            <div className="stat-card"><div className="stat-value">{data.recent_token_reuse.length}</div><div className="stat-label">Token reuse alerts</div></div>
          </div>
          <FailureTable title="Failed logins by IP address" rows={data.by_ip} keyLabel="IP address" />
          <FailureTable title="Failed logins by account" rows={data.by_account} keyLabel="Email" />
          <div className="panel">
            <h3>Refresh-token reuse (possible stolen sessions)</h3>
            {data.recent_token_reuse.length === 0 ? <p className="muted">No reuse detected.</p> : (
              <ul>
                {data.recent_token_reuse.map((a) => (
                  <li key={a.id}>{new Date(a.created_at).toLocaleString()} — session {a.target_id} · IP {a.ip || "—"}</li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  )
}
