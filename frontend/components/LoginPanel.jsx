"use client";

import { LogIn, LogOut, Shield, UserPlus } from "lucide-react";
import { useState } from "react";
import { login, logout, signup } from "../lib/api";

export default function LoginPanel({ user, onUser }) {
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data =
        mode === "signup"
          ? await signup(username, password, inviteCode.trim())
          : await login(username, password);
      onUser(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      await logout();
    } catch {
      window.alert("Signed out locally. Server logout failed. Close this browser session.");
    } finally {
      onUser(null);
    }
  }

  if (user) {
    return (
      <div className="login-panel liquid-glass compact">
        <div className="user-chip">
          <Shield size={18} />
          <span>
            <strong>{user.username}</strong>
            <small>
              {user.role} / {user.firm_id || "public"}
            </small>
          </span>
        </div>
        <button
          className="icon-button"
          type="button"
          onClick={signOut}
          aria-label="Sign out"
        >
          <LogOut size={18} />
        </button>
      </div>
    );
  }

  return (
    <form className="login-panel liquid-glass" onSubmit={submit}>
      <div className="auth-switch" role="tablist" aria-label="Firm access mode">
        <button
          className={mode === "login" ? "active" : ""}
          type="button"
          onClick={() => setMode("login")}
        >
          Login
        </button>
        <button
          className={mode === "signup" ? "active" : ""}
          type="button"
          onClick={() => setMode("signup")}
        >
          Sign up
        </button>
      </div>

      <label>
        <span>Username</span>
        <input
          required autoComplete="username" value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
      </label>
      <label>
        <span>{mode === "signup" ? "Password (12+ characters)" : "Password"}</span>
        <input
          type="password"
          required
          minLength={mode === "signup" ? 12 : 1}
          autoComplete={mode === "signup" ? "new-password" : "current-password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
      </label>
      {mode === "signup" && (
        <label>
          <span>Invitation code from your firm admin</span>
          <input
            required type="password" autoComplete="one-time-code" value={inviteCode}
            onChange={(event) => setInviteCode(event.target.value)}
          />
        </label>
      )}

      {error && <p className="form-error">{error}</p>}
      <button className="primary-button" disabled={busy} type="submit">
        {mode === "signup" ? <UserPlus size={18} /> : <LogIn size={18} />}
        {busy
          ? "Working..."
          : mode === "signup"
            ? "Accept invitation"
            : "Enter firm vault"}
      </button>
    </form>
  );
}
