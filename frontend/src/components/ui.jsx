// Small shared pieces: loading / empty / error messages, cards, buttons, badges.
import { AlertTriangle, ChevronDown, Inbox, Loader2 } from "lucide-react";

export function Loading({ text = "Loading..." }) {
  return (
    <p className="flex items-center gap-2 p-4 text-slate-400" role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {text}
    </p>
  );
}

export function Empty({ text }) {
  return (
    <p className="flex items-center gap-2 p-4 text-slate-400">
      <Inbox className="size-4" aria-hidden /> {text}
    </p>
  );
}

export function ErrorBox({ error }) {
  if (!error) return null;
  const text = typeof error === "string" ? error : error.message;
  return (
    <p role="alert" className="flex items-start gap-2 rounded-lg border border-red-900 bg-red-950/60 p-3 text-red-200">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {text}
    </p>
  );
}

export function Card({ title, children, className = "" }) {
  return (
    <section className={`rounded-xl border border-slate-800 bg-slate-900 p-4 shadow-lg ${className}`}>
      {title && <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">{title}</h2>}
      {children}
    </section>
  );
}

export function Button({ variant = "primary", className = "", ...props }) {
  const styles = {
    primary: "bg-amber-500 text-slate-950 hover:bg-amber-400",
    secondary: "border border-slate-700 bg-slate-800 text-slate-100 hover:bg-slate-700",
    danger: "bg-red-600 text-white hover:bg-red-500",
    ghost: "text-slate-300 hover:bg-slate-800",
  }[variant];
  return (
    <button
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${className}`}
      {...props}
    />
  );
}

// Dropdown with our own arrow: same place on every browser, never covers the text.
// text-base = 16 px, so iPhone Safari does not zoom in. tall = 48 px (driver page), else 44 px.
export function Select({ tall = false, wrapClassName = "", children, ...props }) {
  return (
    <div className={`relative ${wrapClassName}`}>
      <select
        className={`${tall ? "min-h-12" : "min-h-11"} w-full appearance-none truncate rounded-xl border border-slate-700 bg-slate-950 py-2 pl-3 pr-10 text-base text-slate-100 disabled:opacity-60`}
        {...props}
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-5 -translate-y-1/2 text-slate-400" aria-hidden />
    </div>
  );
}

export function Field({ label, id, ...props }) {
  return (
    <label htmlFor={id} className="block">
      <span className="mb-1 block text-sm text-slate-300">{label}</span>
      <input
        id={id}
        className="min-h-11 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 text-slate-100 placeholder:text-slate-500"
        {...props}
      />
    </label>
  );
}
