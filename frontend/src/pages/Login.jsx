import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { Button, ErrorBox, Field } from "../components/ui";

export function AuthFrame({ children }) {
  return (
    <main className="safe-top flex min-h-full items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-lg">
        <h1 className="text-2xl font-bold text-amber-400">Pothole Early Warning</h1>
        <p className="mb-6 mt-1 text-sm text-slate-400">Small potholes found early, from phone sensors.</p>
        {children}
      </div>
    </main>
  );
}

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password); // the router then sends the user to their page
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <AuthFrame>
      <form onSubmit={submit} className="space-y-4">
        <Field id="email" label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <ErrorBox error={error} />
        <Button type="submit" className="w-full" disabled={busy}>{busy ? "Logging in..." : "Log in"}</Button>
      </form>
      <p className="mt-4 text-sm text-slate-400">
        Driver without an account? <Link className="text-amber-400 underline" to="/register">Sign up</Link>
      </p>
    </AuthFrame>
  );
}
