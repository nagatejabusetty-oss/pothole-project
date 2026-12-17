import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth";
import { Button, ErrorBox, Field } from "../components/ui";
import { AuthFrame } from "./Login";

export default function Register() {
  const { register } = useAuth();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form.name.trim(), form.email.trim(), form.password);
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  }

  return (
    <AuthFrame>
      <h2 className="mb-4 text-lg font-semibold">Driver sign up</h2>
      <form onSubmit={submit} className="space-y-4">
        <Field id="name" label="Name" autoComplete="name" required value={form.name} onChange={set("name")} />
        <Field id="email" label="Email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} />
        <Field id="password" label="Password (8+ characters)" type="password" autoComplete="new-password" minLength={8} required value={form.password} onChange={set("password")} />
        <ErrorBox error={error} />
        <Button type="submit" className="w-full" disabled={busy}>{busy ? "Creating..." : "Create account"}</Button>
      </form>
      <p className="mt-4 text-sm text-slate-400">
        Have an account? <Link className="text-amber-400 underline" to="/login">Log in</Link>
      </p>
    </AuthFrame>
  );
}
