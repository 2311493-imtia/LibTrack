Independent University, Bangladesh
CSE309 Web Application & Internet

# Final Project Submission Report

**Submitted by:**
Name: Imtia Amir Nisha
Student ID: 2311493
Section: 05

Project Title: LibTrack — Secure Multi-User Library Management
Vercel URL: https://libtrack-n.vercel.app/
GitHub Repository: https://github.com/2311493-imtia/LibTrack

**Submitted To:**
Sayef Reyadh
Adjunct Lecturer
Department of Computer Science & Engineering
Independent University, Bangladesh

Semester: Autumn 2026
Date of Submission: 28 November 2026

---

## Table of Contents

- [1. Executive Summary](#1-executive-summary)
- [Part A. Product Requirements (PRD)](#part-a-product-requirements-prd)
  - [A1. Problem Statement](#a1-problem-statement) · [A2. Users and Roles](#a2-users-and-roles) · [A3. Goals and Success Measures](#a3-goals-and-success-measures) · [A4. Scope and Non-Goals](#a4-scope-and-non-goals) · [A5. User Stories](#a5-user-stories)
- [Part B. Software Requirements (SRS)](#part-b-software-requirements-srs)
  - [B1. Introduction](#b1-introduction) · [B2. Functional Requirements](#b2-functional-requirements) · [B3. Non-Functional Requirements](#b3-non-functional-requirements) · [B4. Roles and Permission Matrix](#b4-roles-and-permission-matrix) · [B5. Use Cases](#b5-use-cases) · [B6. Acceptance Criteria](#b6-acceptance-criteria) · [B7. Traceability Matrix](#b7-traceability-matrix)
- [Part C. Technical Design (TDD)](#part-c-technical-design-tdd)
  - [C1. Technology Stack](#c1-technology-stack) · [C2. System Architecture](#c2-system-architecture) · [C3. Backend and Frontend Structure](#c3-backend-and-frontend-structure) · [C4. Data Model](#c4-data-model) · [C5. API Design](#c5-api-design) · [C6. JWT Authentication Design](#c6-jwt-authentication-design) · [C7. RBAC Design](#c7-rbac-design) · [C8. Admin Dashboard Design](#c8-admin-dashboard-design) · [C9. Security Design and Threats](#c9-security-design-and-threats) · [C10. Deployment on Vercel](#c10-deployment-on-vercel) · [C11. Testing](#c11-testing)
- [Part D. Evidence: Screenshots](#part-d-evidence-screenshots-of-the-running-application)
- [Part E. Project Management and Conclusion](#part-e-project-management-and-conclusion)

### List of Figures

| No. | Caption | Section |
|---|---|---|
| Figure 1 | Use case diagram | B5 |
| Figure 2 | System architecture | C2 |
| Figure 3 | Entity-relationship diagram | C4 |
| Figure 4 | JWT sequence: login, request, expiry, refresh, reuse, logout | C6 |
| Figure 5 | Authorisation flow for one request | C7 |
| Figure 6 | Admin pages and the endpoints they call | C8 |
| Figure 7 | Deployment layout on Vercel | C10 |

### List of Screenshots

21 screenshots, one per item required by the template. Where one item needs several views, the image contains parts (a), (b), (c). Page numbers are added in the PDF version.

| No. | Caption | Requirement | File |
|---|---|---|---|
| S1 | (a) signup refuses a weak password, (b) wrong password gives a generic error, (c) network: 422 and identical 401s | FR-AUTH-01, 02, 03 | `screenshots/S01-signup-login-validation.png` |
| S2 | (a) user1's books, (b) user2's books without user1's personal book, (c) network: 404 for another user's book | FR-RBAC-03 | `screenshots/S02-user-sees-only-own-records.png` |
| S3 | Profile and change-password form; wrong current password rejected | FR-AUTH-10, 11 | `screenshots/S03-profile-change-password.png` |
| S4 | (a) active sessions list, (b) another session signed out | FR-AUTH-08, 09 | `screenshots/S04-sessions-list-revoke.png` |
| S5 | Group page with members and their permissions | FR-RBAC-05 – 08 | `screenshots/S05-group-members-permissions.png` |
| S6 | (a) edit denied in the app, (b) network: 403 | FR-RBAC-06 | `screenshots/S06-rbac-denied-403.png` |
| S7 | Authorization header (masked), expired token 401, tampered token 401 | FR-AUTH-04, 05 | `screenshots/S07-auth-header-expired-token-401.png` |
| S8 | Refresh returns a new access token; HttpOnly cookie | FR-AUTH-06 | `screenshots/S08-refresh-httponly-cookie.png` |
| S9 | (a) banned user rejected in the app, (b) network: 403 | FR-RBAC-10 | `screenshots/S09-banned-user-rejected.png` |
| S10 | Admin overview statistics | FR-ADM-01 | `screenshots/S10-admin-overview.png` |
| S11 | Users list with search, role filter and pagination | FR-ADM-02 | `screenshots/S11-admin-users-list.png` |
| S12 | User detail with books, groups, sessions and activity | FR-ADM-03 | `screenshots/S12-admin-user-detail.png` |
| S13 | (a) ban with a reason, (b) banned state, (c) unbanned again | FR-ADM-04 | `screenshots/S13-ban-dialog-and-banned-state.png` |
| S14 | (a) moderation filters and selection, (b) bulk delete result with groups list | FR-ADM-07, 08 | `screenshots/S14-moderation-bulk-action.png` |
| S15 | (a) activity log, (b) filtered by `login_failure` | FR-ADM-09 | `screenshots/S15-activity-log.png` |
| S16 | Security view: failed logins by IP and by account | FR-ADM-10 | `screenshots/S16-security-view.png` |
| S17 | CSV export downloaded and opened | FR-ADM-11 | `screenshots/S17-csv-export.png` |
| S18 | Vercel project with production deployment and domain | NFR-REL-02 | `screenshots/S18-vercel-frontend-project.png` |
| S19 | Vercel environment variable names (values hidden) | NFR-SEC-01 | `screenshots/S19-vercel-environment-variables.png` |
| S20 | API documentation page | — | `screenshots/S20-api-docs.png` |
| S21 | Automated test run | NFR-MNT-02 | `screenshots/S21-test-run.png` |

---

## 1. Executive Summary

### 1.1 Project overview

**LibTrack** is a multi-user library management web application. People sign up and keep their own book records. They can form groups (for example a book club or a study circle) to share and assign books. All signed-in users can browse a shared library catalogue. Administrators manage users, moderate content, read a complete activity log and watch for attacks such as password guessing. All access rules are enforced on the server.

**Stack:** React 19 + TypeScript (Vite) frontend · FastAPI (Python 3.13) backend · PostgreSQL on Supabase via SQLAlchemy + Alembic · deployed on Vercel.

### 1.2 What was built since the mid assessment

The midterm version was a single-user book CRUD API and dashboard with no login. Since then:

- **JWT authentication with refresh and logout:** signup and login, Argon2id password hashing with a server-side pepper, 15-minute access tokens, a rotating refresh token in an HttpOnly cookie with reuse detection, logout, a session list with revoke, profile update and password change.
- **Role-based access control:** `user` and `admin` roles stored in the database and checked on every request. Books are personal, group or catalogue books, and ownership is filtered in SQL. Group members have their own *Create / Edit / Assign* permissions, and only the owner can manage the group.
- **Admin dashboard:** overview statistics, a user list with search, filters and pagination, user detail, ban/unban with reason, bulk ban/unban, role change, session revocation, moderation of books and groups (hide, unhide, bulk delete), an activity log with filters, a security view and CSV exports.
- **Audit logging, brute-force protection, deployment:** every security-relevant action is written to `audit_logs`. Logins are rate-limited per email and per IP. Security headers and strict CORS are applied. Frontend and API are deployed together on Vercel with Supabase as the database.

### 1.3 Live links

**Table 1: Links**

| Item | Link |
|---|---|
| GitHub repository | https://github.com/2311493-imtia/LibTrack |
| Vercel frontend | https://libtrack-n.vercel.app/ |
| API base | https://libtrack-n.vercel.app/api/ |
| API documentation (Swagger UI) | https://libtrack-n.vercel.app/api/docs |
| Video demo | *add the video link here* |

Test account emails and passwords are provided to the instructor separately and are never stored in this repository.

> **Deployment status at the time of writing (28 Nov 2026):** the Vercel URL still serves the **midterm build**: `/api/auth/login` and `/api/docs` answer 404 there. All screenshots in Part D were therefore taken on the local run of the final build (`http://localhost:5173`), connected to the same Supabase database. The final build on branch `feature/final-assessment-auth-rbac` must be merged and redeployed before the live links above show the features described here.

---

## Part A. Product Requirements (PRD)

### A1. Problem Statement

Small libraries, student book clubs and study groups keep track of books with spreadsheets, paper registers or chat messages. Today they cope by sharing one spreadsheet, so everyone who has the link can see and change every row. Nobody can tell who changed a record or when. When a member leaves, their access cannot be taken away without making a new copy of the file. Personal collections and shared collections end up mixed in the same place.

This matters because the records are shared but the people are not equally trusted. A member should be able to add or lend books in their club without being able to delete the club or read other people's private lists. The organiser needs to remove an abusive account quickly and see what happened. An online system without proper accounts and server-side checks would make these problems worse, because anyone on the internet could read or change the data.

### A2. Users and Roles

**Table 2: Users and roles**

| Role | Who they are | Main tasks | Must never be able to |
|---|---|---|---|
| Visitor | Anyone who opens the site without signing in | Sign up, log in | See any book, group or user data; call any API except signup/login/refresh/logout |
| User | A signed-up reader | Keep personal books; browse the library catalogue; create groups; manage own profile, password and sessions | See or change another user's personal books; change catalogue books; open groups they do not belong to; give themselves the admin role |
| Group member | A user added to a group by its owner | View the group and its books; add / edit / assign group books **only if** the owner granted *Create / Edit / Assign* | Rename or delete the group; add, remove or change members; delete group books; act without the matching permission |
| Group owner | The user who created the group | Everything a member can do, plus rename/delete the group, add/remove members, set member permissions, delete group books | Change anything outside their own group |
| Admin | Library staff account (created by the `create_admin` script or promoted by another admin) | Statistics; manage users (ban, unban, roles, sessions); moderate books and groups; read the activity log and security view; export CSV | Change their own role; ban themselves or another admin; promote a banned user; open a group's page without being a member (they moderate groups only through the admin pages) |

### A3. Goals and Success Measures

**Table 3: Goal and measure**

| # | Goal | Measure (testable) |
|---|---|---|
| G1 | Only signed-in users can use the system | Every book, group, user, session and admin endpoint returns **401** without a valid access token (yes/no; `test_books_require_login`, `test_groups_require_login`, `test_no_token_401`) |
| G2 | **Security:** no user can read another user's data | Requesting another user's personal book, session or group returns **404**; the book list never contains another user's personal books (`test_personal_books_are_private`, `test_cannot_revoke_another_users_session`, `test_outsider_gets_404_on_group_routes`) |
| G3 | **Security:** sessions are short-lived and revocable | Access tokens expire after **≤ 15 minutes**. Logout, session revoke, ban or password change makes the old access token fail with 401/403 on the **next request** (`test_token_lifetime_at_most_15_minutes`, `test_logout_revokes_session_clears_cookie_and_kills_access_token`) |
| G4 | **Security:** password guessing is slowed down | After **5** failed logins for one email (or **20** from one IP) within 15 minutes, further attempts get **429** (`test_login_locked_after_repeated_failures`) |
| G5 | Groups can share books with fine-grained rights | A member without *Edit* gets **403** on editing a group book; with *Edit* gets 200 (`test_member_permission_flags_enforced`) |
| G6 | Admins can act on abuse and see what happened | A ban takes effect on the next request (403), and every admin action appears in the activity log (`test_ban_requires_reason_and_takes_effect_immediately`, `test_csv_exports_are_audited_and_formula_safe`) |

### A4. Scope and Non-Goals

**In scope (built):**
- Authentication: signup, login, logout, refresh with rotation, session list and revoke, profile update, password change, login rate limiting.
- RBAC: roles `user`/`admin`, personal/group/catalogue books, group permissions, owner-only actions, admin rules, bans.
- Shared groups with members and per-member permissions; group books and assignment to members.
- Admin dashboard: overview, users, moderation, activity log, security, CSV exports.
- Audit log of security events and admin actions.
- Domain features: book CRUD with validation, search, category filter, dashboard statistics.
- Deployment on Vercel with Supabase PostgreSQL; Alembic migrations.

**Out of scope (decided not to build, and why):**
- *Borrowing/return transactions, due dates and overdue tracking* (planned in the midterm PRD). The final assessment centred on authentication, RBAC and the admin side, so the time went there. Group *assignment* covers the "who has this book" need for now.
- *Email verification and "forgot password" email:* needs an email provider and secret handling; not required by the brief.
- *Multi-factor authentication and OAuth (Google) login:* extra complexity beyond the course scope.
- *More roles (librarian, student):* the two-role model plus group permissions was enough for the use cases. Section C7 explains how a role would be added.
- *Real-time updates (WebSockets):* lists refresh on each action.

**Assumptions and constraints:**
- Current desktop and mobile browsers with JavaScript and cookies enabled (Chrome, Edge, Firefox, Safari).
- Vercel serverless functions are stateless and short-lived, so rate-limit counters are kept in the database (audit log), not in memory.
- Supabase free tier: one database shared by local development and the deployed app; connection through the Supabase transaction pooler (no server-side prepared statements).
- One developer, one semester.

### A5. User Stories

**Table 4: User stories**

| ID | Role | Story |
|---|---|---|
| US-01 | Visitor | As a visitor I want to create an account with my email and a password so that I can keep my own book records. |
| US-02 | User | As a user I want to log in and stay logged in while I work so that I do not have to type my password on every page. |
| US-03 | User | As a user I want to see my active sessions and sign out a device so that a lost or shared computer cannot keep using my account. |
| US-04 | User | As a user I want to change my password (after confirming the current one) so that other devices are signed out if my password leaked. |
| US-05 | User | As a user I want my personal books to be visible only to me so that my private list stays private. |
| US-06 | Group owner | As a group owner I want to add members and choose whether each can create, edit or assign books so that I control who changes our shared list. |
| US-07 | Group member | As a group member with *Assign* I want to assign a group book to a member so that everyone knows who has it. |
| US-08 | Group member | As a view-only group member I want to see the group's books without being able to change them so that I stay informed without risk of mistakes. |
| US-09 | Group owner | As a group owner I want deleting the group to keep the books as my personal books so that no data is lost. |
| US-10 | Admin | As an admin I want to search and filter users and open a user's details so that I can investigate a report quickly. |
| US-11 | Admin | As an admin I want to ban a user with a reason and have it take effect immediately so that abuse stops at once. |
| US-12 | Admin | As an admin I want to hide or delete inappropriate books and groups, one or many at a time, so that the library stays clean. |
| US-13 | Admin | As an admin I want an activity log and a security view of failed logins so that I can see who did what and spot attacks. |
| US-14 | Admin | As an admin I want to export users, books and the activity log as CSV with the current filters so that I can report or archive them. |

---

## Part B. Software Requirements (SRS)

### B1. Introduction

**Purpose.** This part says exactly what LibTrack shall do in its final release. Every requirement has an ID that is used again in the tests (C11), the screenshots (Part D) and the traceability matrix (B7).

**Intended readers.** The course instructor (assessment), the developer (implementation and testing), and anyone who deploys or maintains the system.

**Definitions**

| Term | Meaning in LibTrack |
|---|---|
| JWT | JSON Web Token (RFC 7519): a signed JSON object. LibTrack signs access tokens with HMAC-SHA256 (HS256). |
| Access token | Short-lived JWT (max 15 minutes) sent in the `Authorization: Bearer` header to call protected endpoints. Kept only in browser memory. |
| Refresh token | Long random secret (256 bits) in an HttpOnly cookie, used only at `/api/auth/refresh` to get a new access token. Rotated on every use; only its SHA-256 hash is stored. |
| Session | One login on one device (`user_sessions` row). Every access token is tied to a session through the `sid` claim. |
| RBAC | Role-Based Access Control: what a user may do depends on their role and, for groups, on their membership permissions. |
| Role | `user` or `admin`, stored in `users.role`. |
| Permission | An application permission granted by role (`access_admin`, `manage_users`, …) or a group permission of a member (`can_create`, `can_update`, `can_assign`). |
| Audit log | Append-only table `audit_logs` recording who did what, from which IP and browser, and when. |
| Catalogue / personal / group book | A book with no owner and no group (shared library, admin-managed) / with `owner_id` (private) / with `group_id` (shared with the group). |

**References**
- RFC 7519 — JSON Web Token; RFC 6265 — HTTP State Management (cookies); RFC 9106 — Argon2.
- OWASP Application Security Verification Standard (ASVS) 4.0 — V2 Authentication, V3 Session Management, V4 Access Control.
- OWASP Cheat Sheets: Password Storage, JSON Web Token for Java (concepts), CSRF Prevention, CSV Injection.
- FastAPI documentation (security, dependencies, testing); SQLAlchemy 2 and Alembic documentation; Supabase documentation (connection pooling, Row Level Security); Vercel documentation (services, rewrites).

### B2. Functional Requirements

**Table 5: FR-AUTH — authentication and accounts**

| ID | Requirement |
|---|---|
| FR-AUTH-01 | The system shall let a visitor sign up with email, name and password, always create the account with role `user`, and reject any extra field (such as `role`). |
| FR-AUTH-02 | The system shall require passwords of 8–128 characters containing at least one letter and one digit, and shall store only an Argon2id hash of the password combined with a server-side pepper (HMAC-SHA256). |
| FR-AUTH-03 | The system shall answer a wrong password and an unknown email with the same 401 message ("Invalid email or password") and similar response time, and reveal a ban only after a correct password. |
| FR-AUTH-04 | The system shall issue on login an HS256-signed access token containing `sub` (user id), `sid` (session id), `role`, `type`, `iss`, `iat`, `exp` and `jti`, valid for at most 15 minutes. |
| FR-AUTH-05 | The system shall reject with 401 any request whose token is missing, malformed, expired, tampered, signed with another key or algorithm, of the wrong type or issuer, or linked to an ended session. |
| FR-AUTH-06 | The system shall issue a refresh token in an `HttpOnly; Secure; SameSite=Strict; Path=/api/auth` cookie and, on `POST /api/auth/refresh`, replace it with a new one and return a new access token. |
| FR-AUTH-07 | The system shall detect reuse of an already-rotated refresh token, revoke the whole session and write a `refresh_token_reuse` audit event. |
| FR-AUTH-08 | The system shall list the current user's active sessions (browser, IP, signed-in and last-active time) and mark the current one. |
| FR-AUTH-09 | The system shall let a user revoke one of their own sessions or all other sessions, and answer 404 for a session that is not theirs. |
| FR-AUTH-10 | The system shall let a user update their own name and email (unique), and never role or ban status. |
| FR-AUTH-11 | The system shall require the current password to change the password, audit failed attempts, and sign out all other sessions after a change. |
| FR-AUTH-12 | The system shall on logout revoke the session, clear the refresh cookie and make the session's access token invalid immediately. |
| FR-AUTH-13 | The system shall refuse logins with 429 after 5 failed attempts for one email (since its last success) or 20 from one IP within 15 minutes. |
| FR-AUTH-14 | The system shall keep at most 10 active sessions per user, revoking the oldest when a new login exceeds the limit. |

**Table 6: FR-RBAC — roles, ownership and group permissions**

| ID | Requirement |
|---|---|
| FR-RBAC-01 | The system shall support the roles `user` and `admin`, stored in the database; public signup shall never create an admin. |
| FR-RBAC-02 | The system shall check authentication and permissions on the server for every request, using the role loaded from the database (never the role claim in the token). |
| FR-RBAC-03 | The system shall show a personal book only to its owner (and admins), filter book lists in the database query, and answer 404 when another user requests it. |
| FR-RBAC-04 | The system shall let every signed-in user read catalogue books and let only admins create, change or delete them; admins may manage every book. |
| FR-RBAC-05 | The system shall show a group, its members and its books only to its owner and members, and answer 404 to anyone else. |
| FR-RBAC-06 | The system shall require the member permission `can_create` to add a book to a group, `can_update` to edit a group book and `can_assign` to assign it, answering 403 otherwise; the owner has all three. |
| FR-RBAC-07 | The system shall let only the group owner rename or delete the group, add or remove members, change member permissions and delete group books. |
| FR-RBAC-08 | The system shall only allow assigning a group book to a member of that group, and clear a removed member's assignments. |
| FR-RBAC-09 | The system shall prevent an admin from changing their own role, banning themselves or banning another admin. |
| FR-RBAC-10 | The system shall reject a banned user's next request with 403 and revoke all of their sessions when they are banned. |
| FR-RBAC-11 | The system shall show a book hidden by a moderator only to admins and to the owner of that personal book. |

**Table 7: FR-ADM — admin dashboard**

| ID | Requirement |
|---|---|
| FR-ADM-01 | The system shall show admins statistics: users, admins, banned users, new users (7 days), books, hidden books, new books (7 days), groups, new groups (7 days), active sessions and failed logins (24 h). |
| FR-ADM-02 | The system shall list users with search by name/email, filters by role and status (active/banned), and pagination (default 20, max 100 per page). |
| FR-ADM-03 | The system shall show a user's detail: profile, personal books, groups (owner/member), active sessions and the last 50 activity entries. |
| FR-ADM-04 | The system shall let an admin ban and unban a user with a required reason (1–500 characters), store reason and time, and audit both actions. |
| FR-ADM-05 | The system shall let an admin change another user's role, and refuse to promote a banned user. |
| FR-ADM-06 | The system shall let an admin revoke all sessions of a user or one session. |
| FR-ADM-07 | The system shall list all books (search; scope catalogue/personal/group; visible/hidden) and all groups (search by name or owner), and let an admin hide/unhide a book with a reason or delete books and groups. |
| FR-ADM-08 | The system shall support bulk ban/unban of up to 100 users and bulk delete of up to 100 books or groups, reporting for each item whether it succeeded, was skipped (with the reason) or was not found. |
| FR-ADM-09 | The system shall show the activity log with filters by action, actor, target, IP, free text and date range, with pagination. |
| FR-ADM-10 | The system shall show a security view with failed logins by IP and by account (with "blocked now"), rate-limited attempts, banned users and recent refresh-token reuse alerts, for a chosen time window. |
| FR-ADM-11 | The system shall export users, books and the activity log as CSV using the same filters as the lists, protect cells against formula injection, and audit each export. |
| FR-ADM-12 | The system shall write an audit event for every admin action (ban, unban, role change, session revoke, hide, unhide, delete, export). |

**Table 8: FR-DOMAIN — books (the main resource)**

| ID | Requirement |
|---|---|
| FR-DOMAIN-01 | The system shall let users create, view, edit and delete books with title, author, ISBN, category, publisher, published year (1000–2100), total copies (> 0), available copies and description, according to the RBAC rules. |
| FR-DOMAIN-02 | The system shall reject a duplicate ISBN with 409 and available copies greater than total copies with 422. |
| FR-DOMAIN-03 | The system shall search the visible books by title, author or ISBN and filter by category. |
| FR-DOMAIN-04 | The system shall show dashboard statistics (titles, total, available and unavailable copies) computed only over the books the user may see. |
| FR-DOMAIN-05 | The system shall create a user's new book as a personal book, a book with `group_id` as a group book, and an admin's book without a group as a catalogue book. |
| FR-DOMAIN-06 | The system shall keep a deleted group's books as the owner's personal books. |
| FR-DOMAIN-07 | The system shall return, with every book, the current user's `can_edit`, `can_delete` and `can_assign` flags so the UI only offers allowed actions. |

### B3. Non-Functional Requirements

**Table 9: Non-functional requirements**

| ID | Category | Requirement | How it is measured |
|---|---|---|---|
| NFR-SEC-01 | Security | All secrets (`DATABASE_URL`, `JWT_SECRET`, `PASSWORD_PEPPER`) come from environment variables, are ≥ 32 characters, and the app refuses to start without them. | `test_config_refuses_missing_or_short_secrets`; `.env` is git-ignored |
| NFR-SEC-02 | Security | Login errors are generic; validation errors on credential routes never echo the submitted input; 500 errors never contain stack traces. | `test_login_wrong_password_and_unknown_email_identical`, `test_signup_validation_error_never_echoes_password` |
| NFR-SEC-03 | Security | No password, hash or token is ever stored in the audit log. | `test_no_password_or_hash_in_any_audit_row`, `test_no_raw_refresh_token_anywhere_in_audit` |
| NFR-SEC-04 | Security | Every API response carries `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Strict-Transport-Security`, `Permissions-Policy` and a restrictive CSP. | Response headers in S8 / browser tools |
| NFR-PERF-01 | Performance | Admin lists are paginated (default 20, maximum 100 items); CSV exports are capped at 10 000 rows. | Query parameter validation (`le=100`) |
| NFR-PERF-02 | Performance | A typical API call answers in under 1.5 s from Bangladesh to the Supabase region (observed ≈ 1.2 s for admin lists in local runs, mostly database latency). | Timings in browser network tools |
| NFR-USE-01 | Usability | The layout works on desktop and mobile widths; each list shows loading, empty and error states; actions show a toast message. | Screenshots S2, S9, S14 |
| NFR-USE-02 | Usability | The UI only shows buttons the user may use (based on `can_*` flags and role), but the server still enforces every rule. | S6 / S6 |
| NFR-REL-01 | Reliability | All data is stored in Supabase PostgreSQL and survives server restarts and redeploys; schema changes are applied with Alembic migrations. | `alembic current` = 0006 (head) |
| NFR-REL-02 | Reliability | The app is deployed on Vercel and reachable over HTTPS. | S18 |
| NFR-MNT-01 | Maintainability | Roles and permissions are defined in one module (`core/rbac.py`); group/book access rules in one module (`core/group_access.py`). | Code review |
| NFR-MNT-02 | Maintainability | An automated pytest suite (533 tests) runs against in-memory SQLite and can never touch the real database. | S21 |

### B4. Roles and Permission Matrix

This matrix matches the implementation (`core/rbac.py`, `core/group_access.py`, routers). "own" = only the caller's own records; "404" = the resource is hidden.

**Table 10: Endpoint groups by role**

| Endpoint group | Visitor | User | Group member | Group owner | Admin |
|---|---|---|---|---|---|
| `POST /api/auth/signup`, `/login` | yes | yes | yes | yes | yes |
| `POST /api/auth/refresh`, `/logout` (cookie) | own cookie | own | own | own | own |
| `/api/users/me` (profile, password) | no (401) | own | own | own | own |
| `/api/sessions/*` | no (401) | own | own | own | own |
| `GET /api/books`, `/stats` | no (401) | catalogue + own personal + groups' books | + that group's books | + that group's books | all books |
| `GET /api/books/{id}` | no | catalogue, own (else 404) | group books | group books | all |
| `POST /api/books` (no group) | no | yes → personal book | — | — | yes → catalogue book |
| `POST /api/books` with `group_id` | no | 404 unless member | needs `can_create` | yes | yes |
| `PUT /api/books/{id}` | no | own personal | group book: needs `can_update` (assign: `can_assign`) | yes | yes |
| `DELETE /api/books/{id}` | no | own personal | no (403) | group books: yes | yes |
| `GET /api/groups` | no | groups they own or belong to | — | — | own memberships only |
| `GET /api/groups/{id}`, `/books` | no | 404 | yes | yes | 404 unless member |
| `PATCH/DELETE /api/groups/{id}`, `/members/*` | no | 404 | 403 | yes | 404 unless owner (uses admin pages instead) |
| `/api/admin/*` | no (401) | no (403) | no (403) | no (403) | yes |

**Table 11: Group permissions**

| Permission (column) | Allows a member to | Default when added |
|---|---|---|
| *Create* (`can_create`) | Add a new book to the group (`POST /api/books` with `group_id`) | on (owner can untick) |
| *Edit* (`can_update`) | Change the fields of the group's books (`PUT /api/books/{id}`) | on |
| *Assign* (`can_assign`) | Set or clear `assigned_to_id` of a group book to a member of the group | on |
| *(no flag)* | View the group, its members and its books | always, for every member |
| **Owner only** | Rename the group, delete the group (books become the owner's personal books), add/remove members, change member permissions, delete group books | — |

**Table 12: Admin rules**

| Rule | Behaviour |
|---|---|
| Change own role | Refused — 403 "You cannot change your own role" |
| Ban self | Refused — 403 "You cannot ban yourself" |
| Ban another admin | Refused — 403 "Admins cannot be banned" (in bulk ban: reported as skipped) |
| Promote a banned user to admin | Refused — 409 "Unban the user before making them an admin" |
| Demote another admin | Allowed (see Limitations E3) |
| Admin rights inside a group | **None through the group pages:** an admin who is not a member gets 404 on `/api/groups/{id}`. Admins moderate through `/api/admin/groups` (list, delete) and `/api/admin/books` / `/api/books` (view, hide, edit, delete any book). |
| Admin becomes banned | Not possible (admins cannot be banned); a demoted admin loses admin access on the next request because the role is read from the database. |

### B5. Use Cases

**Figure 1: Use case diagram**

```mermaid
flowchart LR
    V([Visitor]):::actor
    U([User]):::actor
    M([Group member]):::actor
    O([Group owner]):::actor
    A([Admin]):::actor
    subgraph LibTrack
      UC1[UC-1 Log in and refresh]
      UC2[UC-2 Create a book]
      UC3[UC-3 Change a member's permissions]
      UC4[UC-4 Denied action]
      UC5[UC-5 Ban a user]
      UC6[UC-6 Read the audit log]
      UC7[Sign up]
      UC8[Manage sessions / password]
    end
    V --> UC7
    V --> UC1
    U --> UC1
    U --> UC2
    U --> UC8
    M --> UC2
    M --> UC4
    O --> UC3
    A --> UC5
    A --> UC6
    classDef actor fill:#eef,stroke:#669
```

**Table 13: Use case descriptions**

| | UC-1 Log in and refresh |
|---|---|
| Actor | Visitor / User |
| Preconditions | Account exists and is not banned; fewer than 5 recent failures for the email. |
| Main flow | 1. User enters email and password and presses *Log in*. 2. `POST /api/auth/login` checks the rate limit, verifies the password, creates a session and returns an access token (body) and the refresh cookie. 3. The frontend keeps the token in memory and loads `/api/users/me`. 4. After 15 minutes a request returns 401. 5. The frontend calls `POST /api/auth/refresh` once; the server rotates the cookie and returns a new access token. 6. The original request is retried and succeeds. |
| Alternative / error flows | 2a. Wrong password or unknown email → 401 "Invalid email or password". 2b. Banned (correct password) → 403. 2c. Too many failures → 429 with `Retry-After: 900`. 5a. Refresh cookie expired/revoked → 401, the UI returns to the login panel. 5b. An old (already rotated) cookie is replayed → session revoked, 401, `refresh_token_reuse` audited. |
| Postconditions | A `user_sessions` row and a `refresh_tokens` row exist; `login_success` is audited. |

| | UC-2 Create a record (book) |
|---|---|
| Actor | User, Group member, Admin |
| Preconditions | Signed in. For a group book: member with *Create* (or owner). |
| Main flow | 1. User opens *Add Book* (or *Add book to group*). 2. Fills the form and submits. 3. `POST /api/books` validates the fields and permissions. 4. Server stores the book as personal (user), group (with `group_id`) or catalogue (admin) and returns 201 with the `can_*` flags. 5. The list refreshes. |
| Alternative / error flows | 3a. Missing/invalid field → 422. 3b. Available > total → 422. 3c. Duplicate ISBN → 409. 3d. Member without *Create* → 403. 3e. Not a member of the group → 404. 3f. Assigning to a non-member → 422. |
| Postconditions | The book is visible only to the people allowed by FR-RBAC-03/04/05. |

| | UC-3 Change a member's permissions |
|---|---|
| Actor | Group owner |
| Preconditions | Signed in; owner of the group; the user is a member. |
| Main flow | 1. Owner opens *Groups → group*. 2. Ticks or unticks *Create / Edit / Assign* for a member. 3. `PATCH /api/groups/{id}/members/{user_id}` stores the change. 4. `group_member_updated` is audited; the table shows the new values. |
| Alternative / error flows | 3a. Caller is a member but not owner → 403. 3b. Caller not in group → 404. 3c. User is not a member → 404 "Member not found". |
| Postconditions | The member's next request is checked against the new permissions (no re-login needed). |

| | UC-4 A denied action |
|---|---|
| Actor | Group member |
| Preconditions | Member of a group without *Edit* (or the permission was removed while the page was open). |
| Main flow | 1. Member submits an edit of a group book. 2. `PUT /api/books/{id}` loads the book and the member's flags. 3. Server answers 403 "You do not have permission to edit this book". 4. The form shows the message; nothing is changed. |
| Alternative / error flows | 2a. Book not visible to the user → 404. 2b. User without token → 401. |
| Postconditions | Book unchanged (S6). |

| | UC-5 Ban a user |
|---|---|
| Actor | Admin |
| Preconditions | Signed in as admin; target is a normal user and not banned. |
| Main flow | 1. Admin opens *Admin → Users*, searches, opens *Details*. 2. Types a reason and presses *Ban*. 3. `POST /api/admin/users/{id}/ban` sets `is_banned`, reason and time, revokes all the user's sessions and writes `user_banned` and `session_revoked` events. 4. The detail shows "Banned: reason". 5. The banned user's next request gets 403. |
| Alternative / error flows | 2a. Empty reason → the UI asks for one; the API answers 422. 3a. Target is self or an admin → 403. 3b. Already banned → 409. 3c. Caller not admin → 403. |
| Postconditions | User cannot log in (403 after correct password) or refresh; unban restores access (UC-5 reversed with *Unban*). |

| | UC-6 Read the audit log |
|---|---|
| Actor | Admin |
| Preconditions | Signed in as admin. |
| Main flow | 1. Admin opens *Admin → Activity log*. 2. `GET /api/admin/audit-logs` returns the newest 25 entries with actor email, IP, browser and details. 3. Admin filters by action, IP, text or dates, pages through results, and may press *Export CSV*. |
| Alternative / error flows | 2a. Not admin → 403. 2b. Invalid filter value (e.g. text > 100 chars) → 422. |
| Postconditions | Reading changes nothing; an export writes an `export` event. |

### B6. Acceptance Criteria

**Table 14: Acceptance criteria**

| ID | Requirement | Given | When | Then |
|---|---|---|---|---|
| AC-01 | FR-AUTH-05 | an access token whose `exp` is in the past | it is sent to `GET /api/users/me` | the answer is 401 "Invalid or expired token" |
| AC-02 | FR-AUTH-05 | a valid token whose payload or signature was changed | it is sent to any protected endpoint | the answer is 401 |
| AC-03 | FR-AUTH-05 | a token with `alg: none` or signed with another secret | it is sent | the answer is 401 |
| AC-04 | FR-AUTH-07 | a refresh cookie that was already rotated | it is sent to `/api/auth/refresh` | the answer is 401, the whole session is revoked and `refresh_token_reuse` is logged |
| AC-05 | FR-AUTH-12 | a signed-in user | they log out | the old access token gets 401 and the refresh cookie is cleared |
| AC-06 | FR-AUTH-13 | 5 failed logins for an email in 15 minutes | a 6th attempt is made (even with the right password) | the answer is 429 with `Retry-After` |
| AC-07 | FR-RBAC-03 | user B and user A's personal book | B requests `GET /api/books/{A's id}` | the answer is 404 and the book is not in B's list |
| AC-08 | FR-RBAC-06 | a member without *Edit* | they `PUT` a group book | the answer is 403 and the book is unchanged |
| AC-09 | FR-RBAC-07 | a member (not owner) | they add a member or rename the group | the answer is 403 |
| AC-10 | FR-RBAC-05 | a user who is not in a group | they open the group or its books | the answer is 404 |
| AC-11 | FR-RBAC-10 | a signed-in user with a valid token | an admin bans them | their next request is refused with 403 and refresh is refused |
| AC-12 | FR-RBAC-09 | admin A and admin B | A tries to ban B | the answer is 403 "Admins cannot be banned" |
| AC-13 | FR-RBAC-09 | an admin | they change their own role | the answer is 403 |
| AC-14 | FR-RBAC-02 | an admin demoted to user while holding a token with `role: admin` | they call an admin endpoint | the answer is 403 |
| AC-15 | FR-ADM-11 | users filtered by role = user | the admin exports CSV | the file contains only users with that role and an `export` event is logged |

### B7. Traceability Matrix

**Table 15: Requirement, endpoint or screen, test, screenshot**

| Requirement | Endpoint / screen | Automated test(s) | Screenshot |
|---|---|---|---|
| FR-AUTH-01 | `POST /api/auth/signup` · Log in panel → *Sign up* | `test_signup_creates_user_role`, `test_signup_rejects_role_fields` | S1 |
| FR-AUTH-02 | signup / password change | `test_signup_weak_password_422`, `test_password_stored_as_peppered_argon2id` | S1 |
| FR-AUTH-03 | `POST /api/auth/login` | `test_login_wrong_password_and_unknown_email_identical`, `test_login_banned_user_wrong_password_does_not_reveal_ban` | S1 |
| FR-AUTH-04 | `POST /api/auth/login` | `test_access_token_carries_sid_and_works`, `test_token_lifetime_at_most_15_minutes`, `test_token_role_claim_matches_db_role` | S7 |
| FR-AUTH-05 | every protected endpoint (`core/deps.py`) | `test_expired_token_401`, `test_tampered_signature_401`, `test_alg_none_token_401`, `test_access_token_for_revoked_session_401` | S7 |
| FR-AUTH-06 | `POST /api/auth/refresh` | `test_login_sets_secure_httponly_strict_cookie`, `test_refresh_rotates_cookie_and_issues_access_token` | S8 |
| FR-AUTH-07 | `POST /api/auth/refresh` | `test_reused_refresh_token_revokes_session` | S16 (reuse panel) |
| FR-AUTH-08 | `GET /api/sessions/me` · My Account | `test_list_own_sessions_marks_current_and_hides_hashes`, `test_list_excludes_other_users` | S4 |
| FR-AUTH-09 | `DELETE /api/sessions/{id}`, `/others` | `test_revoke_own_other_session`, `test_cannot_revoke_another_users_session`, `test_revoke_others_keeps_current` | S4 |
| FR-AUTH-10 | `PATCH /api/users/me` · My Account | `test_update_profile`, `test_profile_rejects_invalid_or_privileged_fields` | S3 |
| FR-AUTH-11 | `POST /api/users/me/password` | `test_change_password_wrong_current`, `test_change_password_revokes_other_sessions` | S3 |
| FR-AUTH-12 | `POST /api/auth/logout` · *Log out* | `test_logout_revokes_session_clears_cookie_and_kills_access_token` | — |
| FR-AUTH-13 | `POST /api/auth/login` | `test_login_locked_after_repeated_failures`, `test_unknown_email_is_limited_the_same_way` | S16 |
| FR-AUTH-14 | `POST /api/auth/login` | `test_login_session_limit` | — |
| FR-RBAC-01 | signup, `users.role` | `test_signup_creates_user_role`, `test_signup_never_overwrites_existing_admin` | S11 |
| FR-RBAC-02 | `core/deps.py`, `core/rbac.py` | `test_rbac_user_denied_admin_route`, `test_rbac_demoted_admin_denied_with_old_token` | S6 |
| FR-RBAC-03 | `/api/books` · Books | `test_personal_books_are_private` | S2 |
| FR-RBAC-04 | `/api/books` | `test_catalogue_books_read_only_for_users`, `test_admin_manages_any_book` | S2 |
| FR-RBAC-05 | `/api/groups/{id}` · Groups | `test_outsider_gets_404_on_group_routes`, `test_list_shows_only_my_groups` | S5 |
| FR-RBAC-06 | `POST/PUT /api/books` (group) | `test_member_permission_flags_enforced`, `test_member_edits_and_assigns_group_book` | S6 |
| FR-RBAC-07 | `/api/groups/{id}`, `/members/*` | `test_member_cannot_do_owner_actions`, `test_group_book_delete_owner_only` | S5 |
| FR-RBAC-08 | assignment, member removal | `test_assignee_must_be_group_member`, `test_removed_member_loses_access_and_assignments` | S5 |
| FR-RBAC-09 | `/api/admin/users/{id}/ban`, `/role` | `test_cannot_ban_self_or_other_admin`, `test_role_change_rules` | — |
| FR-RBAC-10 | `core/deps.py` | `test_rbac_banned_user_with_valid_token_403`, `test_banned_user_rejected_everywhere`, `test_banned_user_refresh_403_and_session_revoked` | S9 |
| FR-RBAC-11 | `visible_books_filter` | `test_hide_and_unhide_book` | S14 |
| FR-ADM-01 | `GET /api/admin/stats` · Overview | `test_stats` | S10 |
| FR-ADM-02 | `GET /api/admin/users` · Users | `test_user_list_search_filter_paginate` | S11 |
| FR-ADM-03 | `GET /api/admin/users/{id}` · Details | `test_user_detail` | S12 |
| FR-ADM-04 | `/ban`, `/unban` · Details | `test_ban_requires_reason_and_takes_effect_immediately`, `test_unban` | S13 |
| FR-ADM-05 | `PATCH /api/admin/users/{id}/role` | `test_role_change_rules` | S12 |
| FR-ADM-06 | `/sessions/revoke`, `DELETE /sessions/{id}` | `test_revoke_user_sessions` | S12 |
| FR-ADM-07 | `/api/admin/books`, `/groups`, hide/unhide · Moderation | `test_hide_and_unhide_book` | S14 |
| FR-ADM-08 | `/users/bulk`, `/books/bulk-delete`, `/groups/bulk-delete` | `test_bulk_ban_reports_each_user` | S14 |
| FR-ADM-09 | `GET /api/admin/audit-logs` · Activity log | `test_audit_log_filters` | S15 |
| FR-ADM-10 | `GET /api/admin/security` · Security | `test_security_overview` | S16 |
| FR-ADM-11 | `/api/admin/export/*.csv` · *Export CSV* | `test_csv_exports_are_audited_and_formula_safe`, `test_export_respects_filters` | S17 |
| FR-ADM-12 | `core/audit.py` | `test_signup_and_login_success_rows`, `test_csv_exports_are_audited_and_formula_safe` | S15 |
| FR-DOMAIN-01 | `/api/books` CRUD · Add/Edit Book | `test_create_book`, `test_update_book`, `test_delete_book` | S2, S6 |
| FR-DOMAIN-02 | `/api/books` | `test_create_book_duplicate_isbn_conflict`, `test_create_book_available_exceeds_total_422` | — |
| FR-DOMAIN-03 | `GET /api/books?search=&category=` | `test_search_by_title`, `test_filter_by_category` | S2 |
| FR-DOMAIN-04 | `GET /api/books/stats` · Dashboard | `test_stats_with_books` | — |
| FR-DOMAIN-05 | `POST /api/books` | `test_admin_created_book_goes_to_catalogue`, `test_member_creates_group_book_visible_to_members_only` | S2 |
| FR-DOMAIN-06 | `DELETE /api/groups/{id}` | `test_deleting_group_keeps_books_as_owners_personal_books` | — |
| FR-DOMAIN-07 | book responses | `test_permission_flags_returned_per_book` | S5, S6 |

---

## Part C. Technical Design (TDD)

### C1. Technology Stack

**Table 16: Technology stack**

| Component | Technology | Version | Reason |
|---|---|---|---|
| Frontend | React + TypeScript | React 19.3.0, TypeScript 7.0.2 | Component model, type safety for API data (`types.ts`) |
| Build tool / dev server | Vite (+ @vitejs/plugin-react) | 8.3.2 (plugin 6.1.1) | Fast dev server with an `/api` proxy, simple static build for Vercel |
| UI library | None: hand-written CSS (`index.css`) | — | Small app; no dependency to learn or update |
| Backend | FastAPI | 0.162.0 | Dependency injection fits per-route auth checks; automatic OpenAPI docs; Pydantic validation |
| Validation | Pydantic | 2.14.2 | `extra="forbid"` stops over-posting; field validators for passwords and emails |
| ASGI server | Uvicorn (via `fastapi dev`) | 0.54.0 | Local development server |
| Database | PostgreSQL (Supabase) | Supabase hosted | Managed Postgres with free tier, pooler for serverless |
| ORM / migrations | SQLAlchemy / Alembic | 2.1.8 / 1.20.1 | Parameterised queries, portable models (SQLite in tests), versioned schema changes |
| DB driver | psycopg (binary) | 3.3.8 | PostgreSQL driver compatible with Supabase's pooler (`prepare_threshold=None`) |
| Password hashing | pwdlib with Argon2 (argon2-cffi) | 0.4.2 (argon2-cffi 25.1.0) | Argon2id is the OWASP-recommended password hash |
| JWT library | PyJWT | 2.15.1 | Small, well-maintained; supports algorithm allow-lists and required claims |
| Testing | pytest + httpx (FastAPI TestClient) | 9.2.0 / 0.28.1 | Fast API tests against in-memory SQLite |
| Hosting | Vercel (services: FastAPI + Vite) | — | One project, one domain for frontend and API (no CORS needed) |
| Runtime | Python / Node.js | 3.13.1 / 22+ | — |

### C2. System Architecture

**Figure 2: System architecture**

```mermaid
flowchart LR
    B["Browser<br/>React SPA<br/>(access token in memory)"]
    subgraph Vercel["Vercel project — libtrack-n.vercel.app"]
      F["Frontend service<br/>static Vite build"]
      API["Backend service<br/>FastAPI main:app<br/>/api/*"]
    end
    subgraph Supabase
      DB[("PostgreSQL<br/>users · books · groups ·<br/>sessions · refresh_tokens")]
      AL[("audit_logs")]
    end
    B -- "1. GET / (HTML, JS, CSS)" --> F
    B -- "2. POST /api/auth/login (JSON)" --> API
    API -- "3. access token (JSON body) + Set-Cookie libtrack_refresh (HttpOnly)" --> B
    B -- "4. /api/* with Authorization: Bearer token" --> API
    B -- "5. POST /api/auth/refresh with refresh cookie" --> API
    API -- "6. SQL via SQLAlchemy (pooler, TLS)" --> DB
    API -- "7. audit events in the same transaction" --> AL
```

1. **Browser → Frontend.** The browser loads the React single-page app from the Vercel frontend service. Vercel's rewrite sends every path that does not start with `/api/` to this service.
2. **Browser → API (login).** The login form posts email and password as JSON to `/api/auth/login` on the same origin. Because the origin is the same, no CORS is needed and the cookie can be `SameSite=Strict`.
3. **API → Browser (tokens).** The API returns the short-lived access token in the JSON body, and the frontend keeps it in a JavaScript variable only. The refresh token is set as an `HttpOnly; Secure; SameSite=Strict; Path=/api/auth` cookie that scripts cannot read.
4. **Browser → API (requests).** Every protected call carries `Authorization: Bearer <access token>`. The API verifies the token and re-loads the user and session from the database before running the handler.
5. **Browser → API (refresh).** When a call returns 401, the frontend posts once to `/api/auth/refresh`, and the browser attaches the cookie automatically because of its path. The API checks the `Origin` header, rotates the cookie and returns a new access token.
6. **API → Database.** FastAPI talks to Supabase PostgreSQL through SQLAlchemy over TLS using the connection pooler. All queries are parameterised, and Supabase's public Data API is locked out by Row Level Security with no policies.
7. **API → Audit log.** Security events and admin actions are added to `audit_logs` in the same transaction as the change they describe. The event is therefore saved exactly when the change is saved, and the log never contains secrets.

### C3. Backend and Frontend Structure

**Backend folder tree**

```
backend/
├── main.py               FastAPI app: security headers, error handlers, router registration, docs at /api/docs
├── database.py           engine, SessionLocal, Base, get_db (refuses non-SQLite when TESTING=1)
├── core/
│   ├── config.py         settings from environment variables (validated at startup)
│   ├── security.py       Argon2id + pepper, JWT create/decode, redaction helpers
│   ├── deps.py           get_current_auth / get_current_user / require_admin (authentication)
│   ├── rbac.py           Role, Permission, GroupPermission, require_permission  ← the RBAC module
│   ├── group_access.py   ownership + group permission rules for groups and books
│   ├── sessions.py       sessions, refresh-token rotation, reuse detection, revocation
│   ├── auth_cookies.py   refresh cookie, no-store headers, Origin check
│   ├── rate_limit.py     login brute-force protection (per email / per IP)
│   ├── audit.py          log_event() with secret detection
│   ├── client_ip.py      client IP / user agent (PROXY_MODE)
│   ├── csv_export.py     formula-safe CSV responses
│   ├── email.py, db_guards.py
├── models/               SQLAlchemy models: user, book, group, session, audit_log
├── schemas/              Pydantic request/response models: auth, book, group, session, admin
├── routers/              auth, users, sessions, books, groups, admin  (routes = controllers)
├── alembic/versions/     0001 … 0006 migrations
├── scripts/              create_admin.py, seed_demo.py
└── test_*.py, conftest.py  pytest suite (SQLite only)
```

Where things live: **routes** are in `routers/`. **Services** (business rules) are in `core/` (`sessions.py`, `group_access.py`, `rate_limit.py`, `audit.py`). There is no separate repository layer: SQLAlchemy sessions are used directly in routers and services, and every visibility rule is a reusable SQL condition (`visible_books_filter`). **Models** are in `models/` and request/response **schemas** in `schemas/`. **Authentication** is split across `core/security.py`, `core/deps.py`, `core/sessions.py`, `core/auth_cookies.py` and `routers/auth.py`. The **RBAC module** is `core/rbac.py`, with group rules in `core/group_access.py`. The **admin code** is `routers/admin.py` with `schemas/admin.py`.

**Frontend folder tree**

```
frontend/
├── index.html, vite.config.ts   (/api proxy to :8000 in development)
└── src/
    ├── main.tsx                 React entry
    ├── App.tsx                  session restore, role-based menu, view switching and admin guard
    ├── api.ts                   API client: in-memory access token, refresh-once-on-401, all endpoints
    ├── types.ts                 TypeScript types for every API response
    ├── index.css
    └── components/
        ├── AuthPanel.tsx        log in / sign up
        ├── Dashboard.tsx        statistics
        ├── BookList.tsx, BookForm.tsx, BookDetails.tsx
        ├── GroupsPage.tsx, GroupDetail.tsx   groups, members, permissions, group books
        ├── AccountPage.tsx      profile, password, sessions
        └── admin/               AdminDashboard (tabs), AdminOverview, AdminUsers, AdminModeration,
                                 AdminAudit, AdminSecurity, Pager
```

Where things live: **pages** are the views switched in `App.tsx` (the app uses a `view` state rather than URL routes). **Components** are in `components/`. The **API client** is `api.ts`. The **authentication state** (current user, session restore on load, "session expired" handler) is held in `App.tsx` together with the token handling in `api.ts`. There is no separate React context. The **route guards** are in `App.tsx`: nothing except the login panel is rendered without a user, and the admin view is rendered only when `currentUser.role === "admin"` (otherwise "You are not authorized to view this page."). These guards are only for convenience. The server enforces every rule.

### C4. Data Model

**Figure 3: Entity-relationship diagram**

```mermaid
erDiagram
    users ||--o{ user_sessions : "has"
    user_sessions ||--o{ refresh_tokens : "issues"
    refresh_tokens |o--o| refresh_tokens : "replaced_by"
    users ||--o{ groups : "owns"
    groups ||--o{ group_members : "has"
    users ||--o{ group_members : "is member"
    users |o--o{ books : "owns (personal)"
    groups |o--o{ books : "contains (group)"
    users |o--o{ books : "assigned to"
    users |o--o{ audit_logs : "actor"

    users {
      int id PK
      varchar email UK
      varchar name
      varchar password_hash
      varchar role
      bool is_banned
      varchar ban_reason
      timestamptz banned_at
    }
    user_sessions {
      int id PK
      int user_id FK
      timestamptz expires_at
      timestamptz revoked_at
      varchar revoked_reason
    }
    refresh_tokens {
      int id PK
      int session_id FK
      char64 token_hash UK
      timestamptz expires_at
      timestamptz rotated_at
      int replaced_by_id FK
    }
    groups {
      int id PK
      varchar name
      int owner_id FK
    }
    group_members {
      int id PK
      int group_id FK
      int user_id FK
      bool can_create
      bool can_update
      bool can_assign
    }
    books {
      int id PK
      varchar isbn UK
      int owner_id FK
      int group_id FK
      int assigned_to_id FK
      bool is_hidden
    }
    audit_logs {
      int id PK
      timestamptz created_at
      int actor_id FK
      varchar action
      json details
    }
```

**Table 17: `users`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| email | varchar(254) | NOT NULL, UNIQUE `uq_users_email`; stored trimmed and lower-case |
| name | varchar(100) | NOT NULL |
| password_hash | varchar(255) | NOT NULL; Argon2id of HMAC(pepper, password); never returned by the API |
| role | varchar(10) | NOT NULL, default `user`, CHECK `role IN ('user','admin')` |
| is_banned | boolean | NOT NULL, default false |
| ban_reason | varchar(500) | NULL |
| banned_at | timestamptz | NULL |
| failed_login_count, locked_until | integer / timestamptz | reserved (not used: rate limiting is computed from `audit_logs`) |
| created_at, updated_at | timestamptz | NOT NULL, default now(); index `ix_users_created_at` |

**Table 18: `user_sessions`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK (the `sid` claim) |
| user_id | integer | FK → users.id ON DELETE CASCADE; index (user_id, revoked_at) |
| created_at, last_used_at | timestamptz | NOT NULL |
| expires_at | timestamptz | NOT NULL; login + 30 days, never extended; CHECK expires_at > created_at |
| revoked_at, revoked_reason | timestamptz / varchar(30) | both NULL or both set (CHECK); reason ∈ logout, user_revoked, reuse_detected, session_limit, banned, password_change, admin |
| created_ip, last_ip, user_agent | varchar(45/45/512) | for the session list and admin view |

**Table 19: `refresh_tokens`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| session_id | integer | FK → user_sessions.id ON DELETE CASCADE; indexed |
| token_hash | varchar(64) | NOT NULL, UNIQUE, CHECK length = 64 (SHA-256 hex; the raw token is never stored) |
| created_at, expires_at | timestamptz | expires = issue + 7 days, capped at the session's expiry |
| rotated_at | timestamptz | set once, by an atomic `UPDATE … WHERE rotated_at IS NULL` |
| replaced_by_id | integer | FK → refresh_tokens.id ON DELETE SET NULL; CHECK not self; CHECK only set when rotated |

**Table 20: `groups`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| name | varchar(100) | NOT NULL |
| owner_id | integer | FK → users.id ON DELETE CASCADE; index `ix_groups_owner_id` |
| created_at, updated_at | timestamptz | NOT NULL |

**Table 21: `group_members`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| group_id | integer | FK → groups.id ON DELETE CASCADE |
| user_id | integer | FK → users.id ON DELETE CASCADE; index |
| can_create, can_update, can_assign | boolean | NOT NULL, default true |
| added_at | timestamptz | NOT NULL |
| — | — | UNIQUE (group_id, user_id); the owner is **not** a row here, they are `groups.owner_id` |

**Table 22: `books`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| title, author, category | varchar(200/100/50) | NOT NULL |
| isbn | varchar(13) | NOT NULL, UNIQUE `uq_books_isbn` |
| publisher, published_year, description | varchar(100) / integer / text | NULL |
| total_copies, available_copies | integer | NOT NULL (available ≤ total checked in the API) |
| created_at | timestamp | NOT NULL |
| owner_id | integer | FK → users.id ON DELETE SET NULL; index — personal book |
| group_id | integer | FK → groups.id ON DELETE SET NULL; index — group book |
| assigned_to_id | integer | FK → users.id ON DELETE SET NULL; index |
| is_hidden, hidden_reason | boolean / varchar(500) | moderation |
| — | — | CHECK `owner_id IS NULL OR group_id IS NULL` (never both) |

**Table 23: `audit_logs`**

| Column | Type | Constraints / notes |
|---|---|---|
| id | integer | PK |
| created_at | timestamptz | NOT NULL, indexed |
| actor_id | integer | FK → users.id ON DELETE SET NULL, NULL for anonymous (e.g. failed login), indexed |
| action | varchar(50) | NOT NULL, indexed (e.g. `login_failure`, `user_banned`) |
| target_type, target_id | varchar(50) / varchar(64) | what the action was about |
| ip, user_agent | varchar(45) / varchar(512) | client IP (see `PROXY_MODE`) and browser |
| details | JSON | extra data; `log_event` refuses any key containing password/hash/token/secret/pepper |

**How the security data is stored.**
- **Roles:** `users.role` with a CHECK constraint. It is read from the database on every request.
- **Bans:** `users.is_banned`, `ban_reason` and `banned_at`. A ban also revokes all sessions with reason `banned`.
- **Sessions and refresh tokens:** one `user_sessions` row per login and one `refresh_tokens` row per token ever issued. Rotated tokens are kept (with `rotated_at` set), so a replayed old token is recognised as reuse.
- **Group membership with permissions:** `group_members` rows with three boolean flags. The owner is `groups.owner_id` and implicitly has every permission.
- **Activity log:** `audit_logs`, written in the same transaction as the action. The login rate limiter counts `login_failure` rows from this table.
- **Supabase lockdown:** all tables have Row Level Security enabled with no policies, and privileges are revoked from the `anon` and `authenticated` roles (migrations 0002–0004 and 0006). They are therefore reachable only through FastAPI.

### C5. API Design

All endpoints are under the prefix **`/api`**. There is no version segment (such as `/v1`): the API and the frontend are deployed together, so they always change together. **Error format:** `{"detail": "<message>"}`. Validation errors (422) are `{"detail": "Validation error", "errors": [...]}`, and the submitted input is removed on credential routes. 500 errors are always `{"detail": "Internal server error"}`. 401 responses carry `WWW-Authenticate: Bearer`. "Auth" means a valid access token unless stated otherwise.

**Table 24: Endpoint list**

| Method and path | Auth | Role / permission | Request body | Success | Errors |
|---|---|---|---|---|---|
| POST /api/auth/signup | none | — | email, name, password | 201 user | 409 email exists, 422 |
| POST /api/auth/login | none | — | email, password | 200 {access_token, token_type, expires_in} + cookie | 401, 403 banned, 422, 429 |
| POST /api/auth/refresh | refresh cookie + same Origin | — | — | 200 new token + rotated cookie | 401, 403 banned / cross-origin |
| POST /api/auth/logout | refresh cookie + same Origin | — | — | 204 | 403 cross-origin |
| GET /api/users/me | yes | any | — | 200 user | 401, 403 banned |
| PATCH /api/users/me | yes | any | name?, email? | 200 user | 409, 422 |
| POST /api/users/me/password | yes | any | current_password, new_password | 204 | 400 wrong current, 422 |
| GET /api/sessions/me | yes | any | — | 200 [session] | 401 |
| DELETE /api/sessions/others | yes | any | — | 200 {revoked} | 401 |
| DELETE /api/sessions/{id} | yes | own session | — | 204 | 404 |
| GET /api/books?search=&category= | yes | visibility filter | — | 200 [book] | 401 |
| GET /api/books/stats | yes | visibility filter | — | 200 stats | 401 |
| GET /api/books/{id} | yes | can view | — | 200 book | 404 |
| POST /api/books | yes | personal: any; group: `can_create` (+`can_assign` if assigning) | book fields, group_id?, assigned_to_id? | 201 book | 403, 404 group, 409 ISBN, 422 |
| PUT /api/books/{id} | yes | `can_edit` (`can_assign` for assigned_to_id) | any book fields | 200 book | 403, 404, 409, 422 |
| DELETE /api/books/{id} | yes | owner / group owner / admin | — | 204 | 403, 404 |
| GET /api/groups | yes | any | — | 200 [group summary] | 401 |
| POST /api/groups | yes | any (becomes owner) | name | 201 group detail | 422 |
| GET /api/groups/{id} | yes | owner or member | — | 200 detail + my_permissions | 404 |
| PATCH /api/groups/{id} | yes | owner | name | 200 | 403, 404 |
| DELETE /api/groups/{id} | yes | owner | — | 204 | 403, 404 |
| GET /api/groups/{id}/books | yes | owner or member | — | 200 [book] | 404 |
| POST /api/groups/{id}/members | yes | owner | email, can_create, can_update, can_assign | 201 detail | 400 owner, 403, 404 no user, 409 already member |
| PATCH /api/groups/{id}/members/{user_id} | yes | owner | can_create?, can_update?, can_assign? | 200 detail | 403, 404 |
| DELETE /api/groups/{id}/members/{user_id} | yes | owner | — | 204 | 403, 404 |
| GET /api/admin/stats | yes | admin (`view_audit`) | — | 200 stats | 401, 403 |
| GET /api/admin/users?q=&role=&status=&limit=&offset= | yes | admin (`manage_users`) | — | 200 page | 403, 422 |
| GET /api/admin/users/{id} | yes | admin | — | 200 detail | 404 |
| POST /api/admin/users/{id}/ban | yes | admin | reason | 200 user | 403 self/admin, 404, 409 already |
| POST /api/admin/users/{id}/unban | yes | admin | reason | 200 user | 404, 409 not banned |
| POST /api/admin/users/bulk | yes | admin | action (ban/unban), user_ids (1–100), reason | 200 {succeeded, failed, results} | 422 |
| PATCH /api/admin/users/{id}/role | yes | admin | role | 200 user | 403 self, 404, 409 banned |
| POST /api/admin/users/{id}/sessions/revoke | yes | admin | — | 200 {revoked} | 404 |
| DELETE /api/admin/sessions/{id} | yes | admin | — | 204 | 404 |
| GET /api/admin/books?q=&scope=&hidden=&limit=&offset= | yes | admin (`moderate_content`) | — | 200 page | 422 |
| POST /api/admin/books/{id}/hide · /unhide | yes | admin | reason | 200 book | 404, 422 |
| POST /api/admin/books/bulk-delete | yes | admin | ids (1–100) | 200 {deleted, not_found} | 422 |
| GET /api/admin/groups?q=&owner_id=&limit=&offset= | yes | admin | — | 200 page | 422 |
| DELETE /api/admin/groups/{id} | yes | admin | — | 204 | 404 |
| POST /api/admin/groups/bulk-delete | yes | admin | ids (1–100) | 200 {deleted, not_found} | 422 |
| GET /api/admin/audit-logs?action=&actor_id=&target_type=&target_id=&ip=&q=&date_from=&date_to=&limit=&offset= | yes | admin (`view_audit`) | — | 200 page | 422 |
| GET /api/admin/security?hours=1..720 | yes | admin | — | 200 overview | 422 |
| GET /api/admin/export/users.csv · books.csv · audit-logs.csv | yes | admin (`export_data`) | same filters as the lists | 200 text/csv | 403, 422 |
| GET /api/health · /api/hello | none | — | — | 200 | — |
| GET /api/docs · /api/redoc · /api/openapi.json | none | — | — | 200 | — |

### C6. JWT Authentication Design

**Figure 4: JWT sequence diagram**

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser (React)
    participant A as FastAPI /api
    participant D as PostgreSQL
    B->>A: POST /auth/login {email, password}
    A->>D: rate-limit check (audit_logs), load user, verify Argon2id(pepper)
    A->>D: INSERT user_sessions, refresh_tokens(hash), audit login_success
    A-->>B: 200 {access_token (15 min)} + Set-Cookie libtrack_refresh (HttpOnly, Strict, /api/auth)
    B->>A: GET /books  Authorization: Bearer access_token
    A->>A: verify HS256 signature, iss, type, exp, required claims
    A->>D: load user (not banned) and session (active, same user)
    A-->>B: 200 data
    Note over B,A: 15 minutes later
    B->>A: GET /books  Bearer (expired)
    A-->>B: 401 Invalid or expired token
    B->>A: POST /auth/refresh (cookie sent automatically, Origin checked)
    A->>D: find token by SHA-256, UPDATE rotated_at WHERE rotated_at IS NULL, INSERT new token
    A-->>B: 200 {new access_token} + Set-Cookie (new refresh token)
    B->>A: GET /books  Bearer (new) — retried once
    A-->>B: 200 data
    Note over B,A: attacker replays the OLD refresh cookie
    B->>A: POST /auth/refresh (old, already rotated)
    A->>D: revoke whole session (reuse_detected), audit refresh_token_reuse
    A-->>B: 401 + cookie cleared
    B->>A: POST /auth/logout (cookie)
    A->>D: revoke session (logout), audit
    A-->>B: 204 + cookie cleared — old access token now fails (session ended)
```

**Table 25: Token claims**

| Claim | Example | Meaning |
|---|---|---|
| `sub` | `"3"` | user id |
| `sid` | `"41"` | login session id; the session must be active on every request |
| `role` | `"user"` | informational only; authorisation uses the role in the database |
| `type` | `"access"` | refuses other token types |
| `iss` | `"libtrack"` | issuer, verified |
| `iat` | `1764334000` | issued at (Unix seconds) |
| `exp` | `iat + 900` | expiry; verified with zero leeway |
| `jti` | random hex | unique token id |

- **Algorithm and secret:** HS256 with `JWT_SECRET` from the environment (≥ 32 characters, startup fails otherwise). `jwt.decode` is called with `algorithms=["HS256"]`, which rejects `alg: none` and algorithm switching. All of `exp, iat, sub, iss, type, jti, sid` are required.
- **Lifetimes:** access token **15 minutes** (`ACCESS_TOKEN_MINUTES`, 1–15) limits the damage if a token is stolen. Refresh token **7 days idle** (`REFRESH_TOKEN_DAYS`), and each session ends after at most **30 days** (`SESSION_MAX_DAYS`) even with constant use. Users stay logged in for normal use but cannot stay logged in forever.
- **Storage in the browser and risks:**
  - The *access token* is kept only in a JavaScript variable in memory, never in localStorage. It disappears on page reload, and an XSS script cannot find it in storage. The remaining risk is that an XSS script could call the API while the page is open. This is reduced by React's escaping (no `dangerouslySetInnerHTML`), a strict CSP on API responses and the short lifetime.
  - The *refresh token* is in an **HttpOnly** cookie, so scripts cannot read it (S8 shows `document.cookie` is empty). Because a cookie is sent automatically, CSRF is the risk. Defences: `SameSite=Strict` (never sent cross-site), `Path=/api/auth` (sent only to refresh/logout), and a server-side **Origin check** that refuses cross-origin requests to refresh and logout. Refresh only returns a token in the response body, which an attacker's page cannot read.
- **Server checks on every request** (`core/deps.py`): signature, algorithm, issuer, type, expiry and required claims; the user exists; the user is **not banned** (else 403); and the session (`sid`) exists, belongs to the user, is not revoked and not expired (else 401). Logout, revoke, ban and password change therefore take effect at once, not when the token expires.
- **Frontend on 401** (`api.ts → authFetch`): it calls `/api/auth/refresh` **once**. Parallel callers share one refresh promise, because two refreshes in parallel would look like token reuse. It then retries the request once. If the retry is still 401, the "session expired" handler shows the login panel. On page load `restoreSession()` uses the cookie to sign the user back in.

### C7. RBAC Design

**Figure 5: Authorisation flow for one request**

```mermaid
flowchart TD
    R[Request] --> T{Bearer token valid?<br/>signature, exp, iss, type}
    T -- no --> E401[401]
    T -- yes --> U{User exists?}
    U -- no --> E401
    U -- yes --> BAN{User banned?}
    BAN -- yes --> E403b[403 Account is banned]
    BAN -- no --> S{Session sid active<br/>and owned by user?}
    S -- no --> E401
    S -- yes --> ROLE{Route needs a role permission?<br/>e.g. /api/admin → ACCESS_ADMIN}
    ROLE -- missing --> E403[403 Admin privileges required]
    ROLE -- ok / not needed --> OWN{Resource visible?<br/>owner / group member / catalogue / admin}
    OWN -- no --> E404[404 Not found]
    OWN -- yes --> GP{Group permission needed?<br/>can_create / can_update / can_assign / owner}
    GP -- missing --> E403g[403 You do not have permission to …]
    GP -- ok --> H[Handler runs, change + audit event committed together]
```

**Roles and permission constants** (`core/rbac.py`):
- `Role`: `USER = "user"`, `ADMIN = "admin"`.
- `Permission` (granted by role): `ACCESS_ADMIN`, `MANAGE_USERS`, `MODERATE_CONTENT`, `VIEW_AUDIT`, `EXPORT_DATA`, `MANAGE_ALL_BOOKS`. `ROLE_PERMISSIONS = {"user": ∅, "admin": all}`.
- `GroupPermission` (per member): `CREATE = "can_create"`, `UPDATE = "can_update"`, `ASSIGN = "can_assign"`.

**The reusable check** (`core/rbac.py` and `core/deps.py`). Each admin route declares the permission it needs, and the dependency runs before the handler:

```python
def require_permission(permission: Permission):
    """FastAPI dependency: 401 without a valid session, 403 without the permission."""
    from core.deps import get_current_user      # late import: core.deps imports this module

    def _check(user=Depends(get_current_user)):
        if not has_permission(user, permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin privileges required")
        return user
    return _check

# routers/admin.py
router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])
USERS = [Depends(require_permission(Permission.MANAGE_USERS))]

@router.post("/users/{user_id}/ban", dependencies=USERS)
def ban_user(...): ...
```

Group permissions use the same idea in `core/group_access.py`: `get_group_access(db, group_id, user)` returns 404 unless the caller is the owner or a member, and then `require_permission(access, GroupPermission.UPDATE, "edit …")` or `require_owner(access)` raises 403.

**Ownership enforced in queries, not afterwards.** `visible_books_filter(user)` builds one SQL condition: the user's own books, plus non-hidden catalogue books, plus non-hidden books of groups they own or belong to (sub-selects on `group_members` and `groups`). `GET /api/books`, `/stats` and search all apply it in the `WHERE` clause, so other users' rows are never loaded. Single-book access computes `book_permissions()` and answers 404 when `can_view` is false, so a forbidden book looks exactly like a missing one. Group lists filter with `owner_id = me OR id IN (my memberships)`.

**Adding a new role or permission.**
1. Add the value to `Role` (and to the `ck_users_role` CHECK constraint with an Alembic migration).
2. Add any new `Permission` constant and list it in `ROLE_PERMISSIONS` for the roles that get it.
3. Protect routes with `dependencies=[Depends(require_permission(Permission.NEW))]`.
4. For a new group permission: add a boolean column to `group_members` (migration), a `GroupPermission` member and the field in `schemas/group.py`. The UI picks it up from the `PERMISSIONS` list in `GroupDetail.tsx`.
5. Add tests for allowed and denied cases.

**Special rules.**
- **Admins:** `book_permissions` gives admins full rights on every book, and `visible_books_filter` returns no filter for them. An admin cannot change their own role or ban themselves or another admin. They cannot promote a banned user. Group pages still require membership.
- **Banned users:** refused in `get_current_auth` with 403 on every request. Their refresh is refused and the session revoked (`SessionUserBanned`). Login reports the ban only after a correct password. Banning revokes all sessions.

### C8. Admin Dashboard Design

**Figure 6: Admin pages and the endpoints they call**

```mermaid
flowchart LR
    AD[Admin tab<br/>App.tsx guard: role = admin] --> OV[Overview]
    AD --> US[Users]
    AD --> MO[Moderation]
    AD --> AU[Activity log]
    AD --> SE[Security]
    OV --> s1[GET /admin/stats]
    US --> u1[GET /admin/users]
    US --> u2[GET /admin/users/:id]
    US --> u3[POST ban · unban · users/bulk]
    US --> u4[PATCH users/:id/role]
    US --> u5[POST users/:id/sessions/revoke]
    US --> u6[GET export/users.csv]
    MO --> m1[GET /admin/books · /admin/groups]
    MO --> m2[POST books/:id/hide · unhide]
    MO --> m3[POST books/bulk-delete · groups/bulk-delete]
    MO --> m4[GET export/books.csv]
    AU --> a1[GET /admin/audit-logs]
    AU --> a2[GET export/audit-logs.csv]
    SE --> x1[GET /admin/security?hours=]
```

**Table 26: Admin pages**

| Page | Endpoints | Filters / pagination | Actions | Audit events written |
|---|---|---|---|---|
| Overview | `GET /api/admin/stats` | — | — | — |
| Users | `GET /admin/users`, `GET /admin/users/{id}`, `POST …/ban`, `…/unban`, `POST /admin/users/bulk`, `PATCH …/role`, `POST …/sessions/revoke`, `GET /admin/export/users.csv` | search name/email, role, status; 20 per page with Previous/Next | ban/unban with reason (single and bulk with checkboxes), make admin/user, revoke all sessions, export CSV | `user_banned`, `session_revoked` (reason banned/admin), `user_unbanned`, `role_changed`, `export` |
| User detail (in Users) | `GET /admin/users/{id}` | last 50 activity rows | same as above | — |
| Moderation | `GET /admin/books`, `GET /admin/groups`, `POST /admin/books/{id}/hide`, `…/unhide`, `POST /admin/books/bulk-delete`, `POST /admin/groups/bulk-delete`, `GET /admin/export/books.csv` | books: search, scope (catalogue/personal/group), visible/hidden; groups: search name/owner; 20 per page | hide/unhide with reason, select many → delete (with confirmation), export CSV | `book_hidden`, `book_unhidden`, `book_deleted` (one per book), `group_deleted` (one per group, with `books_kept`), `export` |
| Activity log | `GET /admin/audit-logs`, `GET /admin/export/audit-logs.csv` | action (23 types), free text (email, IP, browser), IP, from/to date; 25 per page | export CSV | `export` |
| Security | `GET /admin/security?hours=` | window 24 h / 7 days / 30 days | — (read only) | — |

**Bulk actions report affected and skipped items.** `POST /admin/users/bulk` checks each user with the same rules as a single ban. It returns `{succeeded, failed, results: [{user_id, ok, detail}]}`, where `detail` is for example "Admins cannot be banned" or "User not found". The UI shows "Banned 2, skipped 1." The bulk deletes return `{deleted: [ids], not_found: [ids]}`, and every deleted item gets its own audit event.

**CSV export respects the filters.** The list endpoints and the export endpoints share the same query builders (`_users_query`, `_books_query`, `_audit_query`). The frontend sends the current filter values to the export. Exports are capped at 10 000 rows and every cell starting with `= + - @`, tab or CR is prefixed with `'`, which protects against CSV injection. Each export writes an `export` audit event with the filters used and the row count (S17 shows a `role=user` export with no admins in it).

### C9. Security Design and Threats

**Table 27: Threats, defences and where they are in the code**

| Threat | Defence | File / module |
|---|---|---|
| Password database leak | Argon2id (t=3, m=64 MiB, p=4) of HMAC-SHA256(pepper, password); the pepper lives only in the environment, so the database alone is not enough to crack hashes; refresh tokens stored only as SHA-256 | `core/security.py`, `core/sessions.py` |
| Stolen access token | 15-minute lifetime; kept in memory only; tied to a session (`sid`) that logout, revoke, ban or password change ends at once | `core/security.py`, `core/deps.py`, `api.ts` |
| Stolen refresh token | HttpOnly + Secure + SameSite=Strict + Path=/api/auth cookie; rotation on every use; reuse of a rotated token revokes the session and is audited and shown in the Security view; 7-day idle / 30-day absolute limits | `core/auth_cookies.py`, `core/sessions.py` |
| Brute-force login | 5 failures per email (since last success) and 20 per IP in 15 min → 429 with `Retry-After`; counts stored in the database (works on serverless); same limit for unknown emails; dummy hash check equalises timing | `core/rate_limit.py`, `routers/auth.py` |
| Privilege escalation | Signup and profile schemas use `extra="forbid"` and set `role="user"` on the server; role read from the database, not the token; admins cannot change their own role; only admins reach `/api/admin` | `schemas/auth.py`, `core/deps.py`, `core/rbac.py`, `routers/admin.py` |
| Access to another user's record (IDOR) | Visibility filter in SQL; 404 for books, groups and sessions that are not the caller's | `core/group_access.py`, `routers/sessions.py` |
| Cross-site scripting (XSS) | React escapes all output (no raw HTML); API responses send `Content-Security-Policy: default-src 'none'` and `X-Content-Type-Options: nosniff`; token not in localStorage; refresh token unreadable | frontend components, `main.py` |
| Cross-site request forgery (CSRF) | API calls need the `Authorization` header (not sent automatically); cookie endpoints: SameSite=Strict + Origin check | `core/auth_cookies.py` |
| CORS misuse | No CORS middleware by default (same origin); only exact origins from `CORS_ORIGINS` allowed, `*` refused at startup | `core/config.py`, `main.py` |
| Clickjacking | `X-Frame-Options: DENY`, `frame-ancestors 'none'` | `main.py` |
| Secrets in the repository | `.env` git-ignored, only `.env.example` committed; settings refuse missing/short secrets; `Settings.__repr__` hides them; audit log refuses secret keys | `core/config.py`, `core/audit.py` |
| SQL injection | SQLAlchemy ORM with bound parameters everywhere; no string-built SQL from user input | `routers/*`, `core/*` |
| Over-posting of fields | Pydantic `extra="forbid"` on signup, login, profile, password, book create, admin bodies; book update ignores unknown fields; ownership fields set by the server | `schemas/*` |
| Information leakage in errors | Generic login error; validation errors on credential routes drop the input; 500 handler returns a fixed message | `main.py`, `routers/auth.py` |
| IP spoofing in logs / rate limit | `X-Forwarded-For` ignored unless `PROXY_MODE` is `vercel` or the request comes from `TRUSTED_PROXIES` | `core/client_ip.py` |
| CSV / formula injection | Cells starting with `= + - @` are prefixed with `'` | `core/csv_export.py` |
| Supabase Data API bypass | RLS enabled with no policies and privileges revoked from `anon`/`authenticated` on all tables | migrations 0002–0004, 0006 |

### C10. Deployment on Vercel

**Figure 7: Deployment layout**

```mermaid
flowchart TB
    GH[GitHub repo<br/>2311493-imtia/LibTrack] -- push → build --> V
    subgraph V[Vercel project · libtrack-n.vercel.app]
      RW{vercel.json rewrites}
      FE[service frontend<br/>root: frontend · framework: vite<br/>npm run build → dist]
      BE[service backend<br/>root: backend · framework: fastapi<br/>entrypoint main:app]
      RW -- "/api/(.*)" --> BE
      RW -- "/(.*)" --> FE
    end
    BE -- "DATABASE_URL (pooler, TLS)" --> SB[(Supabase PostgreSQL)]
```

- **Vercel project:** a single Vercel project with two *services* declared in `vercel.json`: `frontend` (root `frontend/`, framework Vite, build `npm run build` = `tsc && vite build`) and `backend` (root `backend/`, framework FastAPI, entrypoint `main:app`, dependencies from `requirements.txt`). There are no separate frontend and API projects. Both are built from the same commit and served on one domain.
- **Rewrites:** `/api/(.*)` → backend service and everything else → frontend service.
- **How the frontend finds the API:** it calls relative URLs (`/api/...`). On Vercel the rewrite sends these to the backend on the same origin. In development, Vite proxies `/api` to `http://localhost:8000`. The proxy keeps the browser's `Host` header (`changeOrigin: false`) so the Origin check on refresh/logout sees a same-origin request.
- **Hosted database:** Supabase PostgreSQL, accessed through the Supabase pooler. The schema is managed with `python -m alembic upgrade head` from `backend/`, run against Supabase before deploying.
- **Redeploying:** push to the production branch (or merge the pull request) and Vercel builds and deploys automatically. A manual redeploy is available in *Vercel → Deployments → Redeploy*. After changing environment variables a redeploy is required.

**Table 28: Environment variables** (names only, never values)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Supabase PostgreSQL connection string (`postgresql+psycopg://…`) |
| `JWT_SECRET` | Signs access tokens (≥ 32 random characters) |
| `PASSWORD_PEPPER` | Mixed into every password hash (≥ 32 characters, identical everywhere) |
| `ACCESS_TOKEN_MINUTES` | Access token lifetime, 1–15 (default 15) |
| `REFRESH_TOKEN_DAYS` | Refresh token idle lifetime, 1–30 (default 7) |
| `SESSION_MAX_DAYS` | Absolute session lifetime, 1–90 (default 30) |
| `COOKIE_SECURE` | Secure flag on the refresh cookie (`true`) |
| `PROXY_MODE` | How the client IP is read: `vercel` on Vercel, `none` locally, or `trusted_proxies` |
| `TRUSTED_PROXIES` | Proxy IPs/CIDRs when `PROXY_MODE=trusted_proxies` |
| `CORS_ORIGINS` | Extra exact origins allowed cross-site (empty = same origin only) |
| `ADMIN_PASSWORD`, `DEMO_PASSWORD` | Only for the CLI scripts `create_admin` / `seed_demo`; not needed by the running app |

### C11. Testing

**Strategy.**
1. **Automated API tests** (pytest + FastAPI TestClient). 533 tests in 15 files run the real app against an **in-memory SQLite** database. `conftest.py` forces `TESTING=1`, refuses any non-SQLite engine and blocks `psycopg.connect`, so the suite can never touch Supabase.
2. **Opt-in live smoke tests** (`live_tests/`) against Supabase, inside a transaction that is always rolled back. They run only with `LIBTRACK_LIVE_TESTS=1` and `--live`.
3. **Manual end-to-end tests** in the browser for every screenshot in Part D, driven with a scripted Chrome session against the locally running final build.

**How to run.**

```bash
cd backend
python -m pytest -q                                   # automated suite (SQLite)
LIBTRACK_LIVE_TESTS=1 python -m pytest live_tests --live   # optional live smoke tests
```

**Results (28 Nov 2026):** **all 533 tests passed** (S21).

**Table 29: Tests and results** (selection; the full list is printed by `pytest -v`)

| Test (file::name) | Requirement | Result |
|---|---|---|
| test_tokens::test_expired_token_401 | FR-AUTH-05 | Pass |
| test_tokens::test_tampered_payload_401 / test_tampered_signature_401 / test_tampered_sub_401 | FR-AUTH-05 | Pass |
| test_tokens::test_alg_none_token_401 / test_token_signed_with_other_secret_401 | FR-AUTH-05 | Pass |
| test_tokens::test_token_lifetime_at_most_15_minutes | FR-AUTH-04 | Pass |
| test_tokens::test_rbac_banned_user_with_valid_token_403 | FR-RBAC-10 | Pass |
| test_tokens::test_rbac_demoted_admin_denied_with_old_token | FR-RBAC-02 | Pass |
| test_auth::test_signup_weak_password_422 / test_password_stored_as_peppered_argon2id | FR-AUTH-01, FR-AUTH-02 | Pass |
| test_auth::test_login_wrong_password_and_unknown_email_identical | FR-AUTH-03 | Pass |
| test_auth::test_signup_rejects_role_fields | FR-RBAC-01 | Pass |
| test_auth_endpoints::test_refresh_rotates_cookie_and_issues_access_token | FR-AUTH-06 | Pass |
| test_auth_endpoints::test_reused_refresh_token_revokes_session | FR-AUTH-07 | Pass |
| test_auth_endpoints::test_cross_origin_refresh_and_logout_refused | FR-AUTH-06 (CSRF) | Pass |
| test_auth_endpoints::test_logout_revokes_session_clears_cookie_and_kills_access_token | FR-AUTH-12 | Pass |
| test_auth_endpoints::test_cannot_revoke_another_users_session | FR-AUTH-09 | Pass |
| test_auth_endpoints::test_login_session_limit | FR-AUTH-14 | Pass |
| test_auth_endpoints::test_expired_refresh_token_401 | FR-AUTH-06 | Pass |
| test_auth_endpoints::test_access_token_for_expired_session_401 | FR-AUTH-05 | Pass |
| test_account::test_change_password_wrong_current / test_change_password_revokes_other_sessions | FR-AUTH-11 | Pass |
| test_account::test_login_locked_after_repeated_failures / test_unknown_email_is_limited_the_same_way | FR-AUTH-13 | Pass |
| test_account::test_banned_user_rejected_everywhere | FR-RBAC-10 | Pass |
| test_groups::test_personal_books_are_private | FR-RBAC-03 | Pass |
| test_groups::test_outsider_gets_404_on_group_routes | FR-RBAC-05 | Pass |
| test_groups::test_member_permission_flags_enforced | FR-RBAC-06 | Pass |
| test_groups::test_member_cannot_do_owner_actions / test_group_book_delete_owner_only | FR-RBAC-07 | Pass |
| test_groups::test_assignee_must_be_group_member / test_removed_member_loses_access_and_assignments | FR-RBAC-08 | Pass |
| test_groups::test_catalogue_books_read_only_for_users / test_admin_manages_any_book | FR-RBAC-04 | Pass |
| test_admin::test_admin_routes_refuse_normal_users | FR-RBAC-02 | Pass |
| test_admin::test_cannot_ban_self_or_other_admin / test_role_change_rules | FR-RBAC-09, FR-ADM-05 | Pass |
| test_admin::test_ban_requires_reason_and_takes_effect_immediately | FR-ADM-04, FR-RBAC-10 | Pass |
| test_admin::test_bulk_ban_reports_each_user | FR-ADM-08 | Pass |
| test_admin::test_audit_log_filters / test_security_overview | FR-ADM-09, FR-ADM-10 | Pass |
| test_admin::test_csv_exports_are_audited_and_formula_safe / test_export_respects_filters | FR-ADM-11, FR-ADM-12 | Pass |
| test_audit::test_no_password_or_hash_in_any_audit_row | NFR-SEC-03 | Pass |
| test_main::* (25 book CRUD, search, stats tests) | FR-DOMAIN-01 – 04 | Pass |
| test_session_schema::test_existing_tables_unchanged | NFR-REL-01 | Pass |

**Test fixes made during the final check.** Three tests had failed because of their own set-up, not because of application bugs. They were corrected:
- `test_expired_refresh_token_401` and `test_access_token_for_expired_session_401` moved `expires_at` into the past, which the database CHECK constraints `expires_at > created_at` correctly refused. The tests now move `created_at` back as well, so the row stays valid but is expired.
- `test_existing_tables_unchanged` expected 14 columns on `books`. Migration 0005 added `is_hidden` and `hidden_reason`, so the expected number is now 16.

---

## Part D. Evidence: Screenshots of the Running Application

**How the screenshots were taken.** S18 and S19 were taken from the Vercel dashboard. All other screenshots were taken on **28 November 2026** from the final build running locally (`http://localhost:5173`, backend on `:8000`) and connected to the project's Supabase database. At that time the Vercel URL still served the midterm build (see 1.3). A headless Chrome session was driven by a script. It cannot show the browser's own address bar, so each screenshot has a dark label bar at the top giving the page URL, the signed-in user, the screenshot number and the time. The browser developer tools also cannot be captured that way. The network evidence (S1, S2, S6, S7, S8, S9) was therefore recorded from the browser's real requests and responses and is shown as panels, with tokens, cookies and passwords masked. The demo data was put back to its original state afterwards (user3 unbanned, permissions restored, test book deleted).

### D1. User Side

**S1 — Signup and login page with validation errors (FR-AUTH-01, FR-AUTH-02, FR-AUTH-03).** (a) The password `abcdefgh` has no digit, so the server refuses the account. (b) A wrong password shows "Invalid email or password", which does not say whether the email exists. (c) Network evidence: signup answers 422 with "Password must contain at least one digit."; a wrong password and an unknown email both answer the same 401.
![S1](screenshots/S01-signup-login-validation.png)

**S2 — Main feature page showing only the user's own records (FR-RBAC-03, FR-DOMAIN-03).** (a) user1 sees the library catalogue, their own personal book *Atomic Habits* (Access: Personal) and the group book *Neuroman* (Access: Group). (b) user2 does not see user1's personal book. (c) `GET /api/books/12` by user2 answers 404, the same as for a book that does not exist.
![S2](screenshots/S02-user-sees-only-own-records.png)

**S3 — Profile and change password (FR-AUTH-10, FR-AUTH-11).** A wrong current password is rejected with "Current password is incorrect" and the attempt is audited (`password_change_failed`).
![S3](screenshots/S03-profile-change-password.png)

**S4 — Sessions list with revoke (FR-AUTH-08, FR-AUTH-09).** (a) user1 is signed in on two browsers; the current one is marked "This device". (b) The other session was signed out with *Sign out*.
![S4](screenshots/S04-sessions-list-revoke.png)

**S5 — Group page with members and permissions (FR-RBAC-05 – FR-RBAC-08).** The owner's view of *Demo Book Club*: user2 has Create/Edit/Assign, user3 is view-only. The owner can tick or untick permissions, remove and add members, rename or delete the group.
![S5](screenshots/S05-group-members-permissions.png)

**S6 — Action denied by RBAC (FR-RBAC-06).** (a) user2 opened the edit form while they had *Edit*; the owner then removed it, and when user2 saved, the app showed "You do not have permission to edit this book". (b) Network evidence: the owner's `PATCH …/members/4 {can_update:false}` (200), then user2's `PUT /api/books/14` → **403**.
![S6](screenshots/S06-rbac-denied-403.png)

### D2. Security Behaviour

**S7 — Authorization header and expired token (FR-AUTH-04, FR-AUTH-05).** For this capture only, the local backend ran with `ACCESS_TOKEN_MINUTES=1`, so expiry could be shown without waiting 15 minutes. The expired token gets 401 "Invalid or expired token" and the retried request with the refreshed token gets 200. A valid token gets 200, the same token with a changed signature gets 401, and no token gets 401 "Not authenticated".
![S7](screenshots/S07-auth-header-expired-token-401.png)

**S8 — Refresh request and HttpOnly cookie (FR-AUTH-06).** `POST /api/auth/refresh` (cookie sent automatically, same Origin) returns a new access token and sets a new `libtrack_refresh` cookie: HttpOnly, Secure, SameSite=Strict, Path=/api/auth, expiring in 7 days. `document.cookie` is empty, so page scripts cannot read it.
![S8](screenshots/S08-refresh-httponly-cookie.png)

**S9 — Banned user rejected on the next request (FR-RBAC-10).** (a) user3 was signed in; after the admin banned the account (S13), user3's next click shows "Account is banned". (b) Network evidence: the API calls answer 403 "Account is banned".
![S9](screenshots/S09-banned-user-rejected.png)

### D3. Admin Dashboard

**S10 — Overview statistics (FR-ADM-01).**
![S10](screenshots/S10-admin-overview.png)

**S11 — Users list with search, filters and pagination (FR-ADM-02).** Search "user" with role filter *Users*; the pager shows the range and total.
![S11](screenshots/S11-admin-users-list.png)

**S12 — User detail with sessions and recent activity (FR-ADM-03, FR-ADM-05, FR-ADM-06).** user1's books, groups, active sessions and recent activity, with the ban, role and session actions.
![S12](screenshots/S12-admin-user-detail.png)

**S13 — Ban with a reason and the banned state (FR-ADM-04).** (a) Reason entered before banning. (b) Afterwards: "Banned: Posting spam listings (report demo)" and the button changes to *Unban*. (c) The account unbanned again after the demo.
![S13](screenshots/S13-ban-dialog-and-banned-state.png)

**S14 — Records and groups moderation with filters and a bulk action (FR-ADM-07, FR-ADM-08).** (a) Search "Spam", scope *Personal*, one book selected. (b) After *Delete selected* and confirming, "Books deleted." and the filtered list is empty; the groups moderation list is below.
![S14](screenshots/S14-moderation-bulk-action.png)

**S15 — Activity log with filters (FR-ADM-09, FR-ADM-12).** (a) The events caused by the steps above: login failures, logins, `password_change_failed`, session revocations, `group_member_updated`, `user_banned`, `book_deleted`, with actor, IP and browser. (b) Filtered by action `login_failure`.
![S15](screenshots/S15-activity-log.png)

**S16 — Security view (FR-ADM-10, FR-AUTH-13).** Failed logins in the last 24 hours grouped by IP and by account, "Blocked now" status, rate-limited attempts, banned users and refresh-token reuse alerts.
![S16](screenshots/S16-security-view.png)

**S17 — CSV export downloaded and opened (FR-ADM-11).** `users.csv` exported with the role filter *Users*: only the three normal users are included.
![S17](screenshots/S17-csv-export.png)

### D4. Deployment

**S18 — Vercel project with the production deployment and domain (NFR-REL-02).** The Vercel project overview: production deployment with status *Ready*, built from the `main` branch, and the domains `libtrack-n.vercel.app` and `2311493.vercel.app`. The deployment shown was created on 6 Nov from the midterm merge (PR #3); the final build is deployed by merging the final branch into `main`.
![S18](screenshots/S18-vercel-frontend-project.png)

**S19 — Vercel environment variable names, values hidden (NFR-SEC-01).** Project → Settings → Environment Variables: `JWT_SECRET` and `PASSWORD_PEPPER` (Production) and `DATABASE_URL` (Production, Preview, Development). All values are encrypted and not shown.
![S19](screenshots/S19-vercel-environment-variables.png)

**S20 — API documentation page.** Swagger UI served by the final build at `/api/docs` (local run). On Vercel it will be at https://libtrack-n.vercel.app/api/docs after redeploying.
![S20](screenshots/S20-api-docs.png)

### D5. Tests

**S21 — Automated test run.** `python -m pytest -q` in `backend/`: all 533 tests passed.
![S21](screenshots/S21-test-run.png)

---

## Part E. Project Management and Conclusion

### E1. How to Run and Test

**Prerequisites:** Git, Python 3.10+ (developed with 3.13), Node.js 22+, a Supabase project (or any PostgreSQL database).

**1. Get the code**

```bash
git clone https://github.com/2311493-imtia/LibTrack.git
cd LibTrack
```

**2. Backend environment file:** copy `backend/.env.example` to `backend/.env` and fill in real values:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres.YOUR_REF:YOUR_DB_PASSWORD@aws-0-REGION.pooler.supabase.com:6543/postgres
JWT_SECRET=<48+ random characters>          # python -c "import secrets; print(secrets.token_urlsafe(48))"
PASSWORD_PEPPER=<a different 48+ random characters>
ACCESS_TOKEN_MINUTES=15
REFRESH_TOKEN_DAYS=7
SESSION_MAX_DAYS=30
COOKIE_SECURE=true
PROXY_MODE=none
TRUSTED_PROXIES=
CORS_ORIGINS=
# DEMO_PASSWORD=<only for scripts/seed_demo.py>
```

**3. Backend** (terminal 1)

```bash
cd backend
python -m venv venv
venv\Scripts\Activate.ps1            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m alembic upgrade head       # new database; for the old midterm database run "python -m alembic stamp 0001" first
python -m scripts.seed_demo          # optional: demo accounts and sample data
fastapi dev main.py                  # http://localhost:8000, docs at /api/docs
```

**4. Frontend** (terminal 2)

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173 (proxies /api to :8000)
```

**5. Tests**

```bash
cd backend
python -m pytest -q
```

**6. Log in with the test accounts.** The seed script creates two **admin** accounts and three **user** accounts. One user owns the group *Demo Book Club*, one member has Create/Edit/Assign and one member is view-only. Open http://localhost:5173 (or the Vercel URL) and log in. **The user IDs, emails and passwords of the test accounts are provided to the instructor separately, never in this file.**

### E2. GitHub Work

**Table 30: Issues, pull requests and what they delivered**

| Issue / PR | Title | What it delivered |
|---|---|---|
| PR #2 | docs/1-mvp-for-libtrack-app-docs | PRD, SRS and TDD for the MVP (`docs/01-prd.md`, `02-srs.md`, `03-tdd.md`) |
| PR #3 | feature/midterm-mvp-book-management | Book CRUD API with SQLAlchemy and Supabase, automated tests, React dashboard (midterm) |
| *PR (to open)* | feature/final-assessment-auth-rbac | Module split and Alembic baseline; user accounts, JWT and audit log; SQLite-only test guards and live smoke tests; sessions and refresh rotation (0003); groups (0004); book sharing and moderation (0005); Supabase Data API lockdown (0006); RBAC module; admin dashboard; account page; rate limiting; security headers; demo seed script |

*Add the links of the final pull request (and any issues created for JWT, RBAC and the admin dashboard) here after opening them on GitHub.*

**Who did the work and when.** The repository is owned by GitHub account `2311493-imtia`, and the commits were made by `231149-imtia` (same student, two Git identities). Timeline from the commit history:
- **3–13 Oct 2026:** repository set-up and the PRD/SRS/TDD documents (PR #2).
- **3–4 Nov 2026:** midterm MVP: book CRUD API, tests, dashboard frontend, null-field fix (PR #3).
- **25 Nov 2026:** backend split into modules, Alembic baseline, docs at `/api/docs`; user accounts with signup/login/JWT and audit log; SQLite-only test guards and live smoke tests.
- **25–28 Nov 2026 (branch `feature/final-assessment-auth-rbac`, not yet committed at the time of writing):** sessions and refresh tokens, groups, sharing and moderation, admin dashboard, account page, rate limiting and the frontend for all of them.

### E3. Limitations

- **Live deployment is out of date.** At the time of writing, https://libtrack-n.vercel.app serves the midterm build, which has no login: its `/api/books` endpoint is public and shares the Supabase database. The final build must be merged and redeployed. Until then the live site is a security risk to the shared data.
- **Borrowing, return and overdue tracking** from the midterm plan were not built. Assignment of group books is the only "who has it" feature.
- **Book create and update are not audited**, only delete, hide and unhide are. Changes to book contents cannot be traced in the activity log.
- **An admin can demote another admin.** Only changing one's *own* role is blocked, so one admin could remove all other admins.
- **Admin lists can briefly show stale results** when filters change quickly: requests are not cancelled, so a slower earlier response can overwrite a newer one (seen while typing in the Moderation search).
- **No URL routing in the frontend:** pages cannot be bookmarked and the browser back button leaves the app.
- **No email verification or password reset by email.** A user who forgets their password needs an admin.
- **Rate limiting counts audit rows,** so a very large number of failed logins also grows the audit table. There is no CAPTCHA, and the per-IP limit can be avoided with many IPs.
- **The access token is readable by JavaScript while the page is open** (in memory). An XSS bug in the frontend would let an attacker act as the user for up to 15 minutes.
- **The `users.failed_login_count` and `locked_until` columns are unused** (left from an earlier design).
- **Local development shares the production database** (one Supabase project), so local testing creates real audit and session rows.
- **Local-dev refresh bug (fixed during this report):** Vite's shorthand proxy rewrote the `Host` header, so the backend's Origin check refused every `/api/auth/refresh` locally (403), and users were logged out on reload. Fixed in `frontend/vite.config.ts` with `changeOrigin: false`. Production was not affected (same origin).

### E4. Future Work

1. **Redeploy the final build and retire the public midterm API.** Removes the current data exposure on the live site.
2. **Run the test suite in CI (GitHub Actions)** on every pull request so a failing test blocks the merge.
3. **Protect against admin lock-out:** forbid demoting the last admin, or require a second admin to approve it. Prevents losing administrative control.
4. **Audit book create/update** with before/after values for full traceability of content changes.
5. **Cancel stale list requests** (AbortController) in the admin pages so filters always show the right results.
6. **Borrowing and returns with due dates and overdue alerts:** the original library use case.
7. **Password reset and email verification** so users can recover accounts without an admin.
8. **URL routing (React Router)** for bookmarkable pages and working back/forward buttons.
9. **A separate Supabase project for development** so local testing never touches production data.

### E5. Sources, Libraries and Tools

**Table 31: Sources, libraries and tools**

| Name | Version / link | Used for |
|---|---|---|
| FastAPI | 0.162.0 — https://fastapi.tiangolo.com | Backend framework, dependencies, OpenAPI docs |
| Pydantic | 2.14.2 | Request/response validation |
| SQLAlchemy | 2.1.8 — https://docs.sqlalchemy.org | ORM and queries |
| Alembic | 1.20.1 | Database migrations |
| psycopg | 3.3.8 | PostgreSQL driver |
| PyJWT | 2.15.1 — https://pyjwt.readthedocs.io | Creating and verifying JWTs |
| pwdlib + argon2-cffi | 0.4.2 / 25.1.0 | Argon2id password hashing |
| python-dotenv | 1.2.4 | Loading `backend/.env` locally |
| Uvicorn | 0.54.0 | Local ASGI server |
| pytest, httpx | 9.2.0 / 0.28.1 | Automated tests |
| React, React DOM | 19.3.0 — https://react.dev | Frontend UI |
| TypeScript | 7.0.2 | Typed frontend code |
| Vite, @vitejs/plugin-react | 8.3.2 / 6.1.1 | Dev server, proxy and build |
| Supabase | https://supabase.com/docs | Hosted PostgreSQL, pooler, Row Level Security |
| Vercel | https://vercel.com/docs | Hosting (services and rewrites) |
| RFC 7519 (JWT), RFC 6265 (cookies), RFC 9106 (Argon2) | https://www.rfc-editor.org | Token, cookie and hashing design |
| OWASP ASVS 4.0 and Cheat Sheets (Password Storage, Session Management, CSRF, CSV Injection) | https://owasp.org | Security requirements and defences |
| Mermaid | https://mermaid.js.org | Diagrams in this report |
| playwright-core with Google Chrome | 1.49.1 | Scripted browser session used to take the Part D screenshots |
| Git and GitHub | https://github.com/2311493-imtia/LibTrack | Version control, pull requests |
| Claude Code (Anthropic, model Claude Opus 5.5) | AI assistant | Drafted this report from the source code and test output; wrote the script that captured the screenshots; found and fixed the local Vite proxy refresh bug. All statements were checked against the running application and the code. |

*Add any other AI tools or tutorials you used while building the application, what you used them for, and what you checked or changed yourself.*
