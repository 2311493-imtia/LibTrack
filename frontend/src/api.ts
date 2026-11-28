// API helper: every call talks to the real FastAPI backend through the
// Vite `/api` proxy (see frontend/vite.config.ts). No mock data anywhere.

import type {
  AdminGroupRow,
  AdminStats,
  AdminUser,
  AuditEntry,
  Book,
  BookInput,
  BulkDeleteResponse,
  BulkResponse,
  CurrentUser,
  GroupDetail,
  GroupSummary,
  MemberPermissions,
  Page,
  SecurityOverview,
  SessionInfo,
  Stats,
  UserDetail,
} from "./types"

// Read a human-friendly error message from a failed response.
async function errorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (typeof data.detail === "string") return data.detail
    if (Array.isArray(data.detail)) return "Please check the form fields."
  } catch {
    // fall through to generic message
  }
  return `Request failed (${res.status})`
}

// GET /api/books — books the signed-in user may see (search + category filter).
export function fetchBooks(search = "", category = ""): Promise<Book[]> {
  const params = new URLSearchParams()
  if (search) params.set("search", search)
  if (category) params.set("category", category)
  return authJson<Book[]>(`/api/books?${params.toString()}`)
}

// GET /api/books/stats — dashboard statistics over the visible books.
export function fetchStats(): Promise<Stats> {
  return authJson<Stats>("/api/books/stats")
}

// GET /api/books/{id} — single book.
export function fetchBook(id: number): Promise<Book> {
  return authJson<Book>(`/api/books/${id}`)
}

// POST /api/books — create a personal book, or a group book when group_id is set.
export function createBook(payload: BookInput): Promise<Book> {
  return authJson<Book>("/api/books", { method: "POST", body: JSON.stringify(payload) })
}

// PUT /api/books/{id} — update a book (assigned_to_id needs the assign permission).
export function updateBook(id: number, payload: Partial<BookInput>): Promise<Book> {
  return authJson<Book>(`/api/books/${id}`, { method: "PUT", body: JSON.stringify(payload) })
}

// DELETE /api/books/{id} — delete a book.
export function deleteBook(id: number): Promise<void> {
  return authNoContent(`/api/books/${id}`, { method: "DELETE" })
}

// ---------------------------------------------------------------------------
// Authentication
// ---------------------------------------------------------------------------
// The short-lived access token is kept in memory only (never localStorage).
// The refresh token is an HttpOnly cookie the browser sends automatically to
// /api/auth/*; JavaScript can never read it.

let accessToken: string | null = null
let refreshInFlight: Promise<boolean> | null = null
let onSessionExpired: (() => void) | null = null

// App registers this so the UI returns to the login panel when the session
// can no longer be refreshed (expired, revoked, or logged out elsewhere).
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler
}

// Rotate the refresh cookie and get a new access token. Concurrent callers
// share ONE request: two parallel refreshes would look like token reuse to
// the server and end the session.
export function refreshSession(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = fetch("/api/auth/refresh", { method: "POST" })
      .then(async (res) => {
        if (!res.ok) {
          accessToken = null
          return false
        }
        accessToken = (await res.json()).access_token
        return true
      })
      .catch(() => {
        accessToken = null
        return false
      })
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

// fetch() with the access token; on 401 it refreshes once and retries.
async function authFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const send = () =>
    fetch(path, {
      ...init,
      headers: {
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...init.headers,
      },
    })
  let res = await send()
  if (res.status === 401) {
    if (await refreshSession()) res = await send()
    if (res.status === 401) onSessionExpired?.()   // still not signed in: back to login
  }
  return res
}

async function authJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await authFetch(path, init)
  if (!res.ok) throw new Error(await errorMessage(res))
  return res.json()
}

async function authNoContent(path: string, init: RequestInit = {}): Promise<void> {
  const res = await authFetch(path, init)
  if (!res.ok) throw new Error(await errorMessage(res))
}

// POST /api/auth/login — sets the refresh cookie and returns an access token.
export async function login(email: string, password: string): Promise<CurrentUser> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  })
  if (!res.ok) throw new Error(await errorMessage(res))
  accessToken = (await res.json()).access_token
  return fetchCurrentUser()
}

// POST /api/auth/signup — creates a normal user account (then log in).
export async function signup(email: string, name: string, password: string): Promise<void> {
  const res = await fetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, name, password }),
  })
  if (!res.ok) throw new Error(await errorMessage(res))
}

// POST /api/auth/logout — revokes the session and clears the cookie.
export async function logout(): Promise<void> {
  accessToken = null
  await fetch("/api/auth/logout", { method: "POST" })
}

// GET /api/users/me
export function fetchCurrentUser(): Promise<CurrentUser> {
  return authJson<CurrentUser>("/api/users/me")
}

// On page load: try to restore the session from the refresh cookie.
export async function restoreSession(): Promise<CurrentUser | null> {
  if (!(await refreshSession())) return null
  try {
    return await fetchCurrentUser()
  } catch {
    return null
  }
}

// ---------------------------------------------------------------------------
// Shared groups
// ---------------------------------------------------------------------------
const json = (body: unknown) => JSON.stringify(body)

export const fetchGroups = () => authJson<GroupSummary[]>("/api/groups")

export const createGroup = (name: string) =>
  authJson<GroupDetail>("/api/groups", { method: "POST", body: json({ name }) })

export const fetchGroup = (id: number) => authJson<GroupDetail>(`/api/groups/${id}`)

export const renameGroup = (id: number, name: string) =>
  authJson<GroupDetail>(`/api/groups/${id}`, { method: "PATCH", body: json({ name }) })

export const deleteGroup = (id: number) => authNoContent(`/api/groups/${id}`, { method: "DELETE" })

export const addGroupMember = (id: number, email: string, permissions: MemberPermissions) =>
  authJson<GroupDetail>(`/api/groups/${id}/members`, {
    method: "POST",
    body: json({ email, ...permissions }),
  })

export const updateGroupMember = (id: number, userId: number, permissions: Partial<MemberPermissions>) =>
  authJson<GroupDetail>(`/api/groups/${id}/members/${userId}`, {
    method: "PATCH",
    body: json(permissions),
  })

export const removeGroupMember = (id: number, userId: number) =>
  authNoContent(`/api/groups/${id}/members/${userId}`, { method: "DELETE" })

// GET /api/groups/{id}/books — the group's shared books (members only).
// Create / edit / assign / delete them with the normal book functions above.
export const fetchGroupBooks = (id: number) => authJson<Book[]>(`/api/groups/${id}/books`)

// ---------------------------------------------------------------------------
// Own account: profile, password, sessions
// ---------------------------------------------------------------------------
export const updateProfile = (changes: { name?: string; email?: string }) =>
  authJson<CurrentUser>("/api/users/me", { method: "PATCH", body: json(changes) })

export const changePassword = (current_password: string, new_password: string) =>
  authNoContent("/api/users/me/password", { method: "POST", body: json({ current_password, new_password }) })

export const fetchMySessions = () => authJson<SessionInfo[]>("/api/sessions/me")

export const revokeMySession = (id: number) => authNoContent(`/api/sessions/${id}`, { method: "DELETE" })

export const revokeOtherSessions = () =>
  authJson<{ revoked: number }>("/api/sessions/others", { method: "DELETE" })

// ---------------------------------------------------------------------------
// Admin dashboard
// ---------------------------------------------------------------------------
type Params = Record<string, string | number | boolean | null | undefined>

// Query string without empty values.
function qs(params: Params = {}): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value))
  }
  const text = search.toString()
  return text ? `?${text}` : ""
}

export const fetchAdminStats = () => authJson<AdminStats>("/api/admin/stats")

export const fetchAdminUsers = (params: Params) => authJson<Page<AdminUser>>(`/api/admin/users${qs(params)}`)

export const fetchAdminUser = (id: number) => authJson<UserDetail>(`/api/admin/users/${id}`)

export const banUser = (id: number, reason: string) =>
  authJson<AdminUser>(`/api/admin/users/${id}/ban`, { method: "POST", body: json({ reason }) })

export const unbanUser = (id: number, reason: string) =>
  authJson<AdminUser>(`/api/admin/users/${id}/unban`, { method: "POST", body: json({ reason }) })

export const bulkBanUsers = (action: "ban" | "unban", user_ids: number[], reason: string) =>
  authJson<BulkResponse>("/api/admin/users/bulk", { method: "POST", body: json({ action, user_ids, reason }) })

export const changeUserRole = (id: number, role: "user" | "admin") =>
  authJson<AdminUser>(`/api/admin/users/${id}/role`, { method: "PATCH", body: json({ role }) })

export const revokeUserSessions = (id: number) =>
  authJson<{ revoked: number }>(`/api/admin/users/${id}/sessions/revoke`, { method: "POST" })

export const fetchAdminBooks = (params: Params) => authJson<Page<Book>>(`/api/admin/books${qs(params)}`)

export const hideBook = (id: number, reason: string) =>
  authJson<Book>(`/api/admin/books/${id}/hide`, { method: "POST", body: json({ reason }) })

export const unhideBook = (id: number, reason: string) =>
  authJson<Book>(`/api/admin/books/${id}/unhide`, { method: "POST", body: json({ reason }) })

export const bulkDeleteBooks = (ids: number[]) =>
  authJson<BulkDeleteResponse>("/api/admin/books/bulk-delete", { method: "POST", body: json({ ids }) })

export const fetchAdminGroups = (params: Params) =>
  authJson<Page<AdminGroupRow>>(`/api/admin/groups${qs(params)}`)

export const bulkDeleteGroups = (ids: number[]) =>
  authJson<BulkDeleteResponse>("/api/admin/groups/bulk-delete", { method: "POST", body: json({ ids }) })

export const fetchAuditLogs = (params: Params) => authJson<Page<AuditEntry>>(`/api/admin/audit-logs${qs(params)}`)

export const fetchSecurity = (hours: number) => authJson<SecurityOverview>(`/api/admin/security${qs({ hours })}`)

// Download a CSV export (needs the access token, so it is fetched, then saved).
export async function downloadCsv(kind: "users" | "books" | "audit-logs", params: Params = {}): Promise<void> {
  const res = await authFetch(`/api/admin/export/${kind}.csv${qs(params)}`)
  if (!res.ok) throw new Error(await errorMessage(res))
  const url = URL.createObjectURL(await res.blob())
  const link = document.createElement("a")
  link.href = url
  link.download = `${kind}.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
