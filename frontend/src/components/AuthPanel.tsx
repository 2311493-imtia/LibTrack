// AuthPanel: minimal sign-in / sign-up form shown whenever nobody is signed in.
// Talks to the existing /api/auth endpoints.

import { useState, type FormEvent } from "react"
import { login, signup } from "../api"
import type { CurrentUser } from "../types"

interface Props {
  onSignedIn: (user: CurrentUser) => void
}

export default function AuthPanel({ onSignedIn }: Props) {
  const [mode, setMode] = useState<"login" | "signup">("login")
  const [email, setEmail] = useState("")
  const [name, setName] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError("")
    if (!email.trim() || !password) {
      setError("Email and password are required.")
      return
    }
    if (mode === "signup" && !name.trim()) {
      setError("Name is required.")
      return
    }
    setBusy(true)
    try {
      if (mode === "signup") await signup(email.trim(), name.trim(), password)
      onSignedIn(await login(email.trim(), password))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.")
    } finally {
      setBusy(false)
      setPassword("")
    }
  }

  return (
    <div className="panel">
      <h3>{mode === "login" ? "Log in" : "Create an account"}</h3>
      <p className="muted">Please sign in to use LibTrack.</p>
      <form className="book-form" onSubmit={handleSubmit}>
        <label>
          Email <span className="req">*</span>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
        </label>
        {mode === "signup" && (
          <label>
            Name <span className="req">*</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
          </label>
        )}
        <label>
          Password <span className="req">*</span>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            required
          />
        </label>
        {mode === "signup" && (
          <p className="muted">At least 8 characters, with a letter and a digit.</p>
        )}

        {error && <p className="error">{error}</p>}

        <div className="form-actions">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => {
              setMode(mode === "login" ? "signup" : "login")
              setError("")
            }}
          >
            {mode === "login" ? "Need an account? Sign up" : "Have an account? Log in"}
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? "Please wait…" : mode === "login" ? "Log in" : "Sign up"}
          </button>
        </div>
      </form>
    </div>
  )
}
