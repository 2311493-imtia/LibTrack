// Shared TypeScript types for the LibTrack Book Management module.

export interface Book {
  id: number
  title: string
  author: string
  isbn: string
  category: string
  publisher: string | null
  published_year: number | null
  total_copies: number
  available_copies: number
  description: string | null
  created_at: string
  owner_id: number | null        // personal book of this user
  group_id: number | null        // shared group book
  assigned_to_id: number | null  // group member the book is assigned to
  is_hidden: boolean             // hidden by an admin (moderation)
  hidden_reason: string | null
  // What the signed-in user may do with this book (computed by the server).
  can_edit: boolean
  can_delete: boolean
  can_assign: boolean
}

// Payload for creating a book.
export interface BookInput {
  title: string
  author: string
  isbn: string
  category: string
  publisher: string
  published_year: number | null
  total_copies: number
  available_copies: number | null
  description: string
  group_id?: number | null       // set to add the book to a group
  assigned_to_id?: number | null // group member to assign it to
}

// Dashboard statistics returned by GET /api/books/stats.
export interface Stats {
  total_titles: number
  total_copies: number
  available_copies: number
  unavailable_copies: number
}

// ----- Authentication -----
export interface CurrentUser {
  id: number
  email: string
  name: string
  role: "user" | "admin"
  is_banned: boolean
  created_at: string | null
}

// ----- Shared groups -----
export interface UserBrief {
  id: number
  name: string
  email: string
}

export interface MemberPermissions {
  can_create: boolean
  can_update: boolean
  can_assign: boolean
}

export interface GroupSummary {
  id: number
  name: string
  created_at: string
  owner: UserBrief
  is_owner: boolean
  member_count: number
}

export interface GroupMember extends MemberPermissions {
  user: UserBrief
  added_at: string
}

export interface GroupDetail {
  id: number
  name: string
  created_at: string
  owner: UserBrief
  members: GroupMember[]
  my_permissions: MemberPermissions & { is_owner: boolean }
}

// ----- Account -----
export interface SessionInfo {
  id: number
  created_at: string
  last_used_at: string
  expires_at: string
  created_ip: string | null
  last_ip: string | null
  user_agent: string | null
  current: boolean
}

// ----- Admin dashboard -----
export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export interface AdminStats {
  total_users: number
  admins: number
  banned_users: number
  new_users_7d: number
  total_books: number
  hidden_books: number
  new_books_7d: number
  total_groups: number
  new_groups_7d: number
  active_sessions: number
  failed_logins_24h: number
}

export interface AdminUser {
  id: number
  email: string
  name: string
  role: "user" | "admin"
  is_banned: boolean
  ban_reason: string | null
  banned_at: string | null
  created_at: string | null
}

export interface AuditEntry {
  id: number
  created_at: string
  action: string
  actor_id: number | null
  actor_email: string | null
  target_type: string | null
  target_id: string | null
  ip: string | null
  user_agent: string | null
  details: Record<string, unknown> | null
}

export interface UserDetail {
  user: AdminUser
  books: Book[]
  groups: { id: number; name: string; role: "owner" | "member"; created_at: string }[]
  sessions: SessionInfo[]
  activity: AuditEntry[]
}

export interface BulkResponse {
  action: string
  succeeded: number
  failed: number
  results: { user_id: number; ok: boolean; detail: string }[]
}

export interface BulkDeleteResponse {
  deleted: number[]
  not_found: number[]
}

export interface AdminGroupRow {
  id: number
  name: string
  owner_id: number
  owner_email: string
  member_count: number
  book_count: number
  created_at: string
}

export interface FailedLoginCount {
  key: string | null
  failures: number
  last_attempt: string
  blocked_now: boolean
}

export interface SecurityOverview {
  window_hours: number
  failed_logins: number
  rate_limited_attempts: number
  by_ip: FailedLoginCount[]
  by_account: FailedLoginCount[]
  recent_token_reuse: AuditEntry[]
  banned_users: number
}
