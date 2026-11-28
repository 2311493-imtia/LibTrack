// GroupsPage: the groups the signed-in user belongs to, plus group creation.
// Selecting a group opens GroupDetail.

import { useCallback, useEffect, useState, type FormEvent } from "react"
import { createGroup, fetchGroups } from "../api"
import type { GroupSummary } from "../types"
import GroupDetail from "./GroupDetail"

interface Props {
  notify: (message: string, type?: "success" | "error") => void
}

export default function GroupsPage({ notify }: Props) {
  const [groups, setGroups] = useState<GroupSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [name, setName] = useState("")
  const [creating, setCreating] = useState(false)
  const [selectedId, setSelectedId] = useState<number | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setGroups(await fetchGroups())
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load groups")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function handleCreate(e: FormEvent) {
    e.preventDefault()
    if (!name.trim()) return
    setCreating(true)
    try {
      const group = await createGroup(name.trim())
      setName("")
      notify(`Group "${group.name}" created.`)
      await load()
      setSelectedId(group.id)
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not create group", "error")
    } finally {
      setCreating(false)
    }
  }

  if (selectedId !== null) {
    return (
      <GroupDetail
        groupId={selectedId}
        notify={notify}
        onBack={() => {
          setSelectedId(null)
          load()
        }}
      />
    )
  }

  return (
    <div className="book-list">
      <form className="toolbar" onSubmit={handleCreate}>
        <input
          className="search-input"
          placeholder="New group name…"
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
        />
        <button type="submit" className="btn btn-primary" disabled={creating || !name.trim()}>
          {creating ? "Creating…" : "➕ Create group"}
        </button>
        <button type="button" className="btn btn-secondary" onClick={load}>
          ↻ Refresh
        </button>
      </form>

      {loading && <div className="loading-block">Loading groups…</div>}
      {!loading && error && <div className="error-box">{error}</div>}
      {!loading && !error && groups.length === 0 && (
        <div className="empty-state">
          <p>You are not in any groups yet.</p>
          <p className="muted">Create one above, or ask a group owner to add you.</p>
        </div>
      )}
      {!loading && !error && groups.length > 0 && (
        <div className="table-wrap">
          <table className="book-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Owner</th>
                <th>Members</th>
                <th>Created</th>
                <th>Your role</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {groups.map((g) => (
                <tr key={g.id}>
                  <td>
                    <button className="link-btn" onClick={() => setSelectedId(g.id)}>
                      {g.name}
                    </button>
                  </td>
                  <td>{g.owner.name}</td>
                  <td>{g.member_count}</td>
                  <td>{new Date(g.created_at).toLocaleDateString()}</td>
                  <td>
                    <span className="badge">{g.is_owner ? "Owner" : "Member"}</span>
                  </td>
                  <td className="actions">
                    <button className="btn btn-sm btn-secondary" onClick={() => setSelectedId(g.id)}>
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
