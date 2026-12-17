import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Button, Card, Empty, ErrorBox, Field, Loading } from "../components/ui";
import { useApi } from "../hooks/useApi";

const ROLE_STYLE = { admin: "text-amber-400", inspector: "text-sky-400", driver: "text-slate-300" };

function NewUser({ onDone }) {
  const empty = { name: "", email: "", password: "", role: "inspector" };
  const [f, setF] = useState(empty);
  const [error, setError] = useState(null);
  const [ok, setOk] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setOk(null);
    try {
      const u = await api("/admin/users", { method: "POST", body: { ...f, name: f.name.trim(), email: f.email.trim() } });
      setOk(`Created ${u.name} (${u.role}).`);
      setF(empty);
      onDone();
    } catch (err) {
      setError(err);
    }
  }

  return (
    <Card title="Add inspector / admin">
      <form onSubmit={submit} className="space-y-3">
        <Field id="nu-name" label="Name" required value={f.name} onChange={set("name")} />
        <Field id="nu-email" label="Email" type="email" required value={f.email} onChange={set("email")} />
        <Field id="nu-password" label="Password (8+ characters)" type="password" minLength={8} required value={f.password} onChange={set("password")} />
        <label className="block text-sm text-slate-300">
          Role
          <select value={f.role} onChange={set("role")} className="mt-1 min-h-11 w-full rounded-xl border border-slate-700 bg-slate-950 px-3">
            <option value="inspector">Inspector</option>
            <option value="admin">Admin</option>
          </select>
        </label>
        <ErrorBox error={error} />
        {ok && <p className="text-sm text-emerald-400">{ok}</p>}
        <Button type="submit" className="w-full">Create user</Button>
      </form>
      <p className="mt-3 text-xs text-slate-500">Drivers sign up themselves on the sign-up page.</p>
    </Card>
  );
}

export default function AdminUsers() {
  const { user: me } = useAuth();
  const { data, error, loading, reload } = useApi("/admin/users");
  const [actError, setActError] = useState(null);

  async function toggle(u) {
    const verb = u.is_active ? "Deactivate" : "Activate";
    if (!window.confirm(`${verb} ${u.name}?`)) return;
    setActError(null);
    try {
      await api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } });
      reload();
    } catch (e) {
      setActError(e);
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Users</h1>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card title="All users">
            <ErrorBox error={actError} />
            {loading && !data ? <Loading /> : error && !data ? <ErrorBox error={error} /> : !data?.length ? <Empty text="No users." /> : (
              <ul className="divide-y divide-slate-800">
                {data.map((u) => (
                  <li key={u.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div className="min-w-0">
                      <p className={`font-medium ${u.is_active ? "" : "text-slate-500 line-through"}`}>{u.name}</p>
                      <p className="truncate text-sm text-slate-400">{u.email} · <span className={ROLE_STYLE[u.role]}>{u.role}</span>{!u.is_active && " · inactive"}</p>
                    </div>
                    {u.id !== me.id && (
                      <Button variant={u.is_active ? "secondary" : "primary"} aria-label={`${u.is_active ? "Deactivate" : "Activate"} ${u.name}`} onClick={() => toggle(u)}>
                        {u.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
        <NewUser onDone={reload} />
      </div>
    </div>
  );
}
