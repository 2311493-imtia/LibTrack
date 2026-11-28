// GroupDetail: one group's members and its shared books.
// Owner-only controls are shown only to the owner, and book actions follow the
// per-book permissions the server returns (can_edit / can_assign / can_delete).
// The backend enforces every rule anyway; hiding a button is only for convenience.

import { useCallback, useEffect, useState, type FormEvent } from "react"
import {
  addGroupMember,
  deleteBook,
  deleteGroup,
  fetchGroup,
  fetchGroupBooks,
  removeGroupMember,
  renameGroup,
  updateBook,
  updateGroupMember,
} from "../api"
import type { Book, GroupDetail as Detail, MemberPermissions, UserBrief } from "../types"
import BookForm from "./BookForm"

interface Props {
  groupId: number
  notify: (message: string, type?: "success" | "error") => void
  onBack: () => void
}

const PERMISSIONS: { key: keyof MemberPermissions; label: string }[] = [
  { key: "can_create", label: "Create" },
  { key: "can_update", label: "Edit" },
  { key: "can_assign", label: "Assign" },
]

const ALL_ON: MemberPermissions = { can_create: true, can_update: true, can_assign: true }

export default function GroupDetail({ groupId, notify, onBack }: Props) {
  const [group, setGroup] = useState<Detail | null>(null)
  const [books, setBooks] = useState<Book[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  // owner forms
  const [newName, setNewName] = useState("")
  const [memberEmail, setMemberEmail] = useState("")
  const [memberPerms, setMemberPerms] = useState<MemberPermissions>(ALL_ON)

  // book forms: "new" = adding a book, a Book = editing that book
  const [editing, setEditing] = useState<Book | "new" | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      const [g, b] = await Promise.all([fetchGroup(groupId), fetchGroupBooks(groupId)])
      setGroup(g)
      setBooks(b)
      setNewName(g.name)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load group")
    } finally {
      setLoading(false)
    }
  }, [groupId])

  useEffect(() => {
    load()
  }, [load])

  // Run an action, show a message, and reload on success.
  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true)
    try {
      await action()
      notify(success)
      await load()
      return true
    } catch (err) {
      notify(err instanceof Error ? err.message : "Action failed", "error")
      return false
    } finally {
      setBusy(false)
    }
  }

  if (loading && !group) return <div className="loading-block">Loading group…</div>
  if (error)
    return (
      <div>
        <button className="btn btn-secondary" onClick={onBack}>← Back to groups</button>
        <div className="error-box">{error}</div>
      </div>
    )
  if (!group) return null

  const me = group.my_permissions
  const people: UserBrief[] = [group.owner, ...group.members.map((m) => m.user)]
  const nameOf = (id: number | null) => people.find((p) => p.id === id)?.name ?? "—"

  async function handleRename(e: FormEvent) {
    e.preventDefault()
    if (newName.trim() && newName.trim() !== group!.name) {
      await run(() => renameGroup(groupId, newName.trim()), "Group renamed.")
    }
  }

  async function handleDeleteGroup() {
    if (!window.confirm(`Delete the group "${group!.name}"? Its books are kept as your personal books.`)) return
    setBusy(true)
    try {
      await deleteGroup(groupId)
      notify("Group deleted.")
      onBack()
    } catch (err) {
      notify(err instanceof Error ? err.message : "Delete failed", "error")
      setBusy(false)
    }
  }

  async function handleAddMember(e: FormEvent) {
    e.preventDefault()
    if (!memberEmail.trim()) return
    if (await run(() => addGroupMember(groupId, memberEmail.trim(), memberPerms), "Member added.")) {
      setMemberEmail("")
      setMemberPerms(ALL_ON)
    }
  }

  return (
    <div>
      <div className="details-header">
        <button className="btn btn-secondary" onClick={onBack}>← Back to groups</button>
        {me.is_owner && (
          <button className="btn btn-danger" onClick={handleDeleteGroup} disabled={busy}>
            Delete group
          </button>
        )}
      </div>

      {/* ---------------- Group info ---------------- */}
      <div className="panel">
        <h3>{group.name}</h3>
        <p className="muted">
          Owner: {group.owner.name} · Created {new Date(group.created_at).toLocaleDateString()} · You are{" "}
          {me.is_owner ? "the owner" : "a member"}
        </p>
        {me.is_owner && (
          <form className="toolbar" onSubmit={handleRename}>
            <input
              className="search-input"
              value={newName}
              maxLength={100}
              onChange={(e) => setNewName(e.target.value)}
              aria-label="Group name"
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !newName.trim()}>
              Rename
            </button>
          </form>
        )}
      </div>

      {/* ---------------- Members ---------------- */}
      <div className="panel">
        <h3>Members</h3>
        <div className="table-wrap">
          <table className="book-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                {PERMISSIONS.map((p) => (
                  <th key={p.key}>{p.label}</th>
                ))}
                {me.is_owner && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>
                  {group.owner.name} <span className="badge">Owner</span>
                </td>
                <td>{group.owner.email}</td>
                {PERMISSIONS.map((p) => (
                  <td key={p.key}>✅</td>
                ))}
                {me.is_owner && <td>—</td>}
              </tr>
              {group.members.map((m) => (
                <tr key={m.user.id}>
                  <td>{m.user.name}</td>
                  <td>{m.user.email}</td>
                  {PERMISSIONS.map((p) => (
                    <td key={p.key}>
                      {me.is_owner ? (
                        <input
                          type="checkbox"
                          checked={m[p.key]}
                          disabled={busy}
                          aria-label={`${p.label} permission for ${m.user.name}`}
                          onChange={(e) =>
                            run(
                              () => updateGroupMember(groupId, m.user.id, { [p.key]: e.target.checked }),
                              "Permissions updated.",
                            )
                          }
                        />
                      ) : m[p.key] ? (
                        "✅"
                      ) : (
                        "—"
                      )}
                    </td>
                  ))}
                  {me.is_owner && (
                    <td className="actions">
                      <button
                        className="btn btn-sm btn-danger"
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm(`Remove ${m.user.name} from this group?`)) {
                            run(() => removeGroupMember(groupId, m.user.id), "Member removed.")
                          }
                        }}
                      >
                        Remove
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {group.members.length === 0 && <p className="muted">No other members yet.</p>}

        {me.is_owner && (
          <form className="book-form" onSubmit={handleAddMember}>
            <div className="form-row">
              <label>
                Add member by email
                <input
                  type="email"
                  value={memberEmail}
                  onChange={(e) => setMemberEmail(e.target.value)}
                  placeholder="user@example.com"
                />
              </label>
              {/* A div, not a label: the checkboxes below have their own labels. */}
              <div role="group" aria-label="New member permissions">
                Permissions
                <div>
                  {PERMISSIONS.map((p) => (
                    <label key={p.key} style={{ display: "inline-flex", gap: "0.3rem", marginRight: "0.8rem" }}>
                      <input
                        type="checkbox"
                        checked={memberPerms[p.key]}
                        onChange={(e) => setMemberPerms({ ...memberPerms, [p.key]: e.target.checked })}
                      />
                      {p.label}
                    </label>
                  ))}
                </div>
              </div>
            </div>
            <div className="form-actions">
              <button type="submit" className="btn btn-primary" disabled={busy || !memberEmail.trim()}>
                Add member
              </button>
            </div>
          </form>
        )}
      </div>

      {/* ---------------- Group books (the shared resource) ---------------- */}
      <div className="panel">
        <div className="details-header">
          <h3>Group books</h3>
          {me.can_create && editing === null && (
            <button className="btn btn-primary" onClick={() => setEditing("new")}>
              ➕ Add book to group
            </button>
          )}
        </div>

        {editing !== null && (
          <div className="panel">
            <h3>{editing === "new" ? "Add a book to this group" : `Edit "${editing.title}"`}</h3>
            <BookForm
              key={editing === "new" ? "new" : editing.id}
              book={editing === "new" ? null : editing}
              groupId={editing === "new" ? groupId : undefined}
              onDone={(message) => {
                notify(message)
                setEditing(null)
                load()
              }}
            />
            <div className="form-actions">
              <button className="btn btn-secondary" onClick={() => setEditing(null)}>
                Cancel
              </button>
            </div>
          </div>
        )}

        {books.length === 0 ? (
          <div className="empty-state">
            <p>No books in this group yet.</p>
            {me.can_create && <p className="muted">Add the first one with the button above.</p>}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="book-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Author</th>
                  <th>ISBN</th>
                  <th>Available</th>
                  <th>Assigned to</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {books.map((book) => (
                  <tr key={book.id}>
                    <td>{book.title}</td>
                    <td>{book.author}</td>
                    <td>{book.isbn}</td>
                    <td>
                      <span className={book.available_copies === 0 ? "copies-zero" : ""}>
                        {book.available_copies} / {book.total_copies}
                      </span>
                    </td>
                    <td>
                      {book.can_assign ? (
                        <select
                          value={book.assigned_to_id ?? ""}
                          disabled={busy}
                          aria-label={`Assign ${book.title}`}
                          onChange={(e) =>
                            run(
                              () =>
                                updateBook(book.id, {
                                  assigned_to_id: e.target.value ? Number(e.target.value) : null,
                                }),
                              "Assignment updated.",
                            )
                          }
                        >
                          <option value="">— nobody —</option>
                          {people.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name}
                            </option>
                          ))}
                        </select>
                      ) : (
                        nameOf(book.assigned_to_id)
                      )}
                    </td>
                    <td className="actions">
                      {book.can_edit && (
                        <button
                          className="btn btn-sm btn-primary"
                          disabled={busy}
                          onClick={() => setEditing(book)}
                        >
                          Edit
                        </button>
                      )}
                      {book.can_delete && (
                        <button
                          className="btn btn-sm btn-danger"
                          disabled={busy}
                          onClick={() => {
                            if (window.confirm(`Delete "${book.title}"? This cannot be undone.`)) {
                              run(() => deleteBook(book.id), "Book deleted.")
                            }
                          }}
                        >
                          Delete
                        </button>
                      )}
                      {!book.can_edit && !book.can_delete && <span className="muted">View only</span>}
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
