// AdminModeration: all books and groups with filters; hide/unhide books and
// delete one or many books or groups. Deleting a group keeps its books.

import { useCallback, useEffect, useState } from "react"
import { bulkDeleteBooks, bulkDeleteGroups, downloadCsv, fetchAdminBooks, fetchAdminGroups, hideBook, unhideBook } from "../../api"
import type { AdminGroupRow, Book, Page } from "../../types"
import Pager from "./Pager"

interface Props {
  notify: (message: string, type?: "success" | "error") => void
}

const LIMIT = 20

export default function AdminModeration({ notify }: Props) {
  // books
  const [bq, setBq] = useState("")
  const [scope, setScope] = useState("")
  const [hidden, setHidden] = useState("")
  const [bOffset, setBOffset] = useState(0)
  const [books, setBooks] = useState<Page<Book> | null>(null)
  const [bSel, setBSel] = useState<number[]>([])
  const [reason, setReason] = useState("")
  // groups
  const [gq, setGq] = useState("")
  const [gOffset, setGOffset] = useState(0)
  const [groups, setGroups] = useState<Page<AdminGroupRow> | null>(null)
  const [gSel, setGSel] = useState<number[]>([])
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const loadBooks = useCallback(async () => {
    try {
      setBooks(await fetchAdminBooks({ q: bq, scope, hidden, limit: LIMIT, offset: bOffset }))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load books")
    }
  }, [bq, scope, hidden, bOffset])

  const loadGroups = useCallback(async () => {
    try {
      setGroups(await fetchAdminGroups({ q: gq, limit: LIMIT, offset: gOffset }))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load groups")
    }
  }, [gq, gOffset])

  useEffect(() => { loadBooks() }, [loadBooks])
  useEffect(() => { loadGroups() }, [loadGroups])

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    try {
      await action()
      notify(success)
      await Promise.all([loadBooks(), loadGroups()])
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error")
    } finally {
      setBusy(false)
    }
  }

  const toggle = (list: number[], set: (v: number[]) => void, id: number) =>
    set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id])

  const needReason = () => {
    if (!reason.trim()) notify("Please enter a moderation reason first.", "error")
    return Boolean(reason.trim())
  }

  return (
    <div>
      {error && <div className="error-box">{error}</div>}

      {/* ---------------- Books ---------------- */}
      <div className="panel">
        <h3>Books</h3>
        <div className="toolbar">
          <input className="search-input" placeholder="Search title, author or ISBN…" value={bq}
            onChange={(e) => { setBq(e.target.value); setBOffset(0) }} />
          <select className="filter-select" value={scope} onChange={(e) => { setScope(e.target.value); setBOffset(0) }}>
            <option value="">All books</option>
            <option value="catalogue">Library catalogue</option>
            <option value="personal">Personal</option>
            <option value="group">Group</option>
          </select>
          <select className="filter-select" value={hidden} onChange={(e) => { setHidden(e.target.value); setBOffset(0) }}>
            <option value="">Visible and hidden</option>
            <option value="false">Visible only</option>
            <option value="true">Hidden only</option>
          </select>
          <button className="btn btn-secondary"
            onClick={() => downloadCsv("books", { q: bq, scope, hidden }).catch((e) => notify(String(e.message), "error"))}>
            ⬇ Export CSV
          </button>
        </div>
        <div className="toolbar">
          <input className="search-input" placeholder="Moderation reason (for hide / unhide)" value={reason}
            maxLength={500} onChange={(e) => setReason(e.target.value)} />
          <button className="btn btn-danger" disabled={busy || bSel.length === 0}
            onClick={() => {
              if (window.confirm(`Delete ${bSel.length} book(s)? This cannot be undone.`)) {
                run(async () => { await bulkDeleteBooks(bSel); setBSel([]) }, "Books deleted.")
              }
            }}>
            Delete selected ({bSel.length})
          </button>
        </div>
        {!books && <div className="loading-block">Loading books…</div>}
        {books && books.items.length === 0 && <div className="empty-state">No books match these filters.</div>}
        {books && books.items.length > 0 && (
          <>
            <div className="table-wrap">
              <table className="book-table">
                <thead>
                  <tr><th></th><th>ID</th><th>Title</th><th>Author</th><th>Type</th><th>Status</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {books.items.map((b) => (
                    <tr key={b.id}>
                      <td><input type="checkbox" aria-label={`Select ${b.title}`} checked={bSel.includes(b.id)}
                        onChange={() => toggle(bSel, setBSel, b.id)} /></td>
                      <td>{b.id}</td>
                      <td>{b.title}</td>
                      <td>{b.author}</td>
                      <td><span className="badge">{b.group_id ? "Group" : b.owner_id ? "Personal" : "Library"}</span></td>
                      <td>{b.is_hidden ? <span className="copies-zero">Hidden: {b.hidden_reason}</span> : "Visible"}</td>
                      <td className="actions">
                        {b.is_hidden ? (
                          <button className="btn btn-sm btn-secondary" disabled={busy}
                            onClick={() => needReason() && run(() => unhideBook(b.id, reason.trim()), "Book is visible again.")}>
                            Unhide
                          </button>
                        ) : (
                          <button className="btn btn-sm btn-secondary" disabled={busy}
                            onClick={() => needReason() && run(() => hideBook(b.id, reason.trim()), "Book hidden.")}>
                            Hide
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager total={books.total} limit={books.limit} offset={books.offset} onChange={setBOffset} />
          </>
        )}
      </div>

      {/* ---------------- Groups ---------------- */}
      <div className="panel">
        <h3>Groups</h3>
        <div className="toolbar">
          <input className="search-input" placeholder="Search group or owner…" value={gq}
            onChange={(e) => { setGq(e.target.value); setGOffset(0) }} />
          <button className="btn btn-danger" disabled={busy || gSel.length === 0}
            onClick={() => {
              if (window.confirm(`Delete ${gSel.length} group(s)? Their books are kept as the owners' personal books.`)) {
                run(async () => { await bulkDeleteGroups(gSel); setGSel([]) }, "Groups deleted.")
              }
            }}>
            Delete selected ({gSel.length})
          </button>
        </div>
        {!groups && <div className="loading-block">Loading groups…</div>}
        {groups && groups.items.length === 0 && <div className="empty-state">No groups match.</div>}
        {groups && groups.items.length > 0 && (
          <>
            <div className="table-wrap">
              <table className="book-table">
                <thead>
                  <tr><th></th><th>ID</th><th>Name</th><th>Owner</th><th>Members</th><th>Books</th><th>Created</th></tr>
                </thead>
                <tbody>
                  {groups.items.map((g) => (
                    <tr key={g.id}>
                      <td><input type="checkbox" aria-label={`Select ${g.name}`} checked={gSel.includes(g.id)}
                        onChange={() => toggle(gSel, setGSel, g.id)} /></td>
                      <td>{g.id}</td>
                      <td>{g.name}</td>
                      <td>{g.owner_email}</td>
                      <td>{g.member_count}</td>
                      <td>{g.book_count}</td>
                      <td>{new Date(g.created_at).toLocaleDateString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager total={groups.total} limit={groups.limit} offset={groups.offset} onChange={setGOffset} />
          </>
        )}
      </div>
    </div>
  )
}
