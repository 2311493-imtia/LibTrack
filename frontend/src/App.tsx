// LibTrack — Library Management System.
// Single-page dashboard app: sign-in, dashboard stats, book CRUD, shared groups.
// Every page needs a signed-in user (the book API requires login).

import { useEffect, useState } from "react"
import { logout, restoreSession, setSessionExpiredHandler } from "./api"
import AccountPage from "./components/AccountPage"
import AdminDashboard from "./components/admin/AdminDashboard"
import AuthPanel from "./components/AuthPanel"
import Dashboard from "./components/Dashboard"
import GroupsPage from "./components/GroupsPage"
import BookList from "./components/BookList"
import BookForm from "./components/BookForm"
import BookDetails from "./components/BookDetails"
import type { Book, CurrentUser } from "./types"

type View = "dashboard" | "list" | "add" | "edit" | "details" | "groups" | "account" | "admin"

interface Toast {
  message: string
  type: "success" | "error"
}

export default function App() {
  const [view, setView] = useState<View>("dashboard")
  const [selectedBook, setSelectedBook] = useState<Book | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [toast, setToast] = useState<Toast | null>(null)
  const [currentUser, setCurrentUser] = useState<CurrentUser | null>(null)
  const [authChecked, setAuthChecked] = useState(false)

  // Restore a signed-in session from the refresh cookie on page load.
  useEffect(() => {
    restoreSession().then((user) => {
      setCurrentUser(user)
      setAuthChecked(true)
    })
  }, [])

  // B2: when the session can no longer be refreshed, show the login panel again.
  useEffect(() => {
    setSessionExpiredHandler(() => setCurrentUser(null))
    return () => setSessionExpiredHandler(null)
  }, [])

  async function handleLogout() {
    await logout()
    setCurrentUser(null)
    setView("dashboard")
    notify("Logged out.")
  }

  // Show a toast notification that auto-hides after 3 seconds.
  function notify(message: string, type: "success" | "error" = "success") {
    setToast({ message, type })
    window.setTimeout(() => setToast(null), 3000)
  }

  // Reload dashboard stats + book list after any CRUD operation.
  function refresh() {
    setRefreshKey((k) => k + 1)
  }

  function goToList(message?: string) {
    refresh()
    setView("list")
    if (message) notify(message)
  }

  function openAdd() {
    setSelectedBook(null)
    setView("add")
  }

  function openEdit(book: Book) {
    setSelectedBook(book)
    setView("edit")
  }

  function openDetails(book: Book) {
    setSelectedBook(book)
    setView("details")
  }

  const isAdmin = currentUser?.role === "admin"

  // Role-based menu: matches the server rules (admin pages are admin-only).
  const navItems: { key: View; label: string; icon: string }[] = currentUser
    ? [
        { key: "dashboard", label: "Dashboard", icon: "🏠" },
        { key: "list", label: "Books", icon: "📚" },
        { key: "add", label: "Add Book", icon: "➕" },
        { key: "groups", label: "Groups", icon: "👥" },
        { key: "account", label: "My Account", icon: "⚙️" },
        ...(isAdmin ? [{ key: "admin" as View, label: "Admin", icon: "🛡️" }] : []),
      ]
    : []

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">📖</span>
          <div>
            <h1>LibTrack</h1>
            <p>Library Management</p>
          </div>
        </div>
        <nav>
          {navItems.map((item) => (
            <button
              key={item.key}
              className={`nav-item ${view === item.key ? "active" : ""}`}
              onClick={() => {
                if (item.key === "add") openAdd()
                else setView(item.key)
              }}
            >
              <span>{item.icon}</span> {item.label}
            </button>
          ))}
        </nav>
        <footer className="sidebar-footer">
          {currentUser ? (
            <>
              <p>Signed in as {currentUser.name}</p>
              <button className="btn btn-sm btn-secondary" onClick={handleLogout}>
                Log out
              </button>
            </>
          ) : (
            <p>Not signed in</p>
          )}
        </footer>
      </aside>

      <main className="content">
        <header className="content-header">
          <h2>
            {view === "dashboard" && "Dashboard"}
            {view === "list" && "Book List"}
            {view === "add" && "Add Book"}
            {view === "edit" && "Edit Book"}
            {view === "details" && "Book Details"}
            {view === "groups" && "Groups"}
            {view === "account" && "My Account"}
            {view === "admin" && "Admin Dashboard"}
          </h2>
        </header>

        {!authChecked && <div className="loading-block">Checking your session…</div>}

        {authChecked && !currentUser && (
          <AuthPanel
            onSignedIn={(user) => {
              setCurrentUser(user)
              refresh()
              notify(`Welcome, ${user.name}!`)
            }}
          />
        )}

        {currentUser && view === "dashboard" && <Dashboard refreshKey={refreshKey} />}

        {currentUser && view === "list" && (
          <BookList
            refreshKey={refreshKey}
            onView={openDetails}
            onEdit={openEdit}
            notify={notify}
          />
        )}

        {currentUser && view === "add" && (
          <div className="panel">
            <h3>Add a New Book</h3>
            <BookForm
              book={null}
              onDone={(message) => {
                notify(message)
                goToList()
              }}
            />
          </div>
        )}

        {currentUser && view === "edit" && selectedBook && (
          <div className="panel">
            <h3>Edit Book #{selectedBook.id}</h3>
            <BookForm
              book={selectedBook}
              onDone={(message) => {
                notify(message)
                goToList()
              }}
            />
          </div>
        )}

        {currentUser && view === "groups" && <GroupsPage notify={notify} />}

        {currentUser && view === "account" && (
          <AccountPage currentUser={currentUser} onUserChange={setCurrentUser} notify={notify} />
        )}

        {/* Route guard: the admin dashboard is only rendered for admins. */}
        {currentUser && view === "admin" &&
          (isAdmin ? (
            <AdminDashboard currentUser={currentUser} notify={notify} />
          ) : (
            <div className="error-box">You are not authorized to view this page.</div>
          ))}

        {currentUser && view === "details" && selectedBook && (
          <BookDetails
            bookId={selectedBook.id}
            onBack={() => setView("list")}
            onEdit={openEdit}
          />
        )}
      </main>

      {toast && <div className={`toast ${toast.type}`}>{toast.message}</div>}
    </div>
  )
}
