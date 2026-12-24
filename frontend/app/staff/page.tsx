"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TOKEN_KEY = "supportflow_staff_token";

type Shared = {
  customer_id: string;
  customer_name: string;
  customer_email: string;
  status: string;
  created_at: string;
  staff_note: string | null;
  decided_by: string | null;
  decided_at: string | null;
};

type Refund = Shared & {
  refund_id: string;
  transaction_id: string;
  amount: number;
  currency: string;
  description: string;
  payment_date: string | null;
  possible_duplicates: string[];
};

type Ticket = Shared & { ticket_id: string; issue: string };

type Queue = { refunds: Refund[]; tickets: Ticket[]; demo: boolean };

function when(value: string | null) {
  return value
    ? new Date(value).toLocaleString("en-NG", { dateStyle: "medium", timeStyle: "short" })
    : "";
}

const STATUS_STYLE: Record<string, string> = {
  pending: "text-amber-400",
  open: "text-amber-400",
  approved: "text-green-400",
  resolved: "text-green-400",
  rejected: "text-red-400",
};

export default function StaffPage() {
  const [token, setToken] = useState("");
  const [ready, setReady] = useState(false);
  const [queue, setQueue] = useState<Queue | null>(null);
  const [showClosed, setShowClosed] = useState(false);
  const [error, setError] = useState("");

  const signOut = useCallback((message = "") => {
    sessionStorage.removeItem(TOKEN_KEY);
    setToken("");
    setQueue(null);
    setError(message);
  }, []);

  const load = useCallback(
    async (authToken: string) => {
      try {
        const response = await fetch(`${API_URL}/staff/queue`, {
          headers: { Authorization: `Bearer ${authToken}` },
        });
        if (response.status === 401) {
          signOut("Your session has ended. Please sign in again.");
          return;
        }
        if (!response.ok) throw new Error();
        setQueue(await response.json());
        setError("");
      } catch {
        setError("Couldn't load the queue. Check that the backend is running, then refresh.");
      }
    },
    [signOut]
  );

  useEffect(() => {
    // Storage is only readable in the browser, so this runs after the first render.
    const timer = setTimeout(() => {
      const saved = sessionStorage.getItem(TOKEN_KEY) || "";
      setToken(saved);
      setReady(true);
      if (saved) load(saved);
    }, 0);
    return () => clearTimeout(timer);
  }, [load]);

  async function decide(kind: "refunds" | "tickets", id: string, decision: string, note: string) {
    try {
      const response = await fetch(`${API_URL}/staff/${kind}/${encodeURIComponent(id)}/decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ decision, note }),
      });
      if (response.status === 401) {
        signOut("Your session has ended. Please sign in again.");
        return "";
      }
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        if (response.status === 409) await load(token);
        return data.detail || "That decision wasn't saved. Please try again.";
      }
      await load(token);
      return "";
    } catch {
      return "Couldn't reach the backend, so nothing was saved.";
    }
  }

  if (!ready) return <main className="min-h-screen bg-[#09090b]" />;

  if (!token) {
    return (
      <SignIn
        notice={error}
        onSignIn={(value) => {
          sessionStorage.setItem(TOKEN_KEY, value);
          setToken(value);
          setError("");
          load(value);
        }}
      />
    );
  }

  const waitingRefunds = queue?.refunds.filter((r) => r.status === "pending") ?? [];
  const waitingTickets = queue?.tickets.filter((t) => t.status === "open") ?? [];
  const refunds = showClosed ? queue?.refunds.filter((r) => r.status !== "pending") ?? [] : waitingRefunds;
  const tickets = showClosed ? queue?.tickets.filter((t) => t.status !== "open") ?? [] : waitingTickets;
  const waiting = waitingRefunds.length + waitingTickets.length;

  return (
    <main className="min-h-screen bg-[#09090b] text-white">
      <div className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
        <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">Support queue</h1>
            <p className="text-sm text-zinc-400">
              {queue ? `${waiting} waiting for a decision` : "Loading..."}
            </p>
          </div>
          <div className="flex gap-2 text-sm">
            <button onClick={() => load(token)} className="rounded-lg border border-zinc-700 px-3 py-2 hover:bg-zinc-800">
              Refresh
            </button>
            {queue?.demo ? (
              <Link href="/" className="rounded-lg bg-white px-3 py-2 font-medium text-black hover:bg-zinc-200">
                Back to customer
              </Link>
            ) : (
              <button onClick={() => signOut()} className="rounded-lg border border-zinc-700 px-3 py-2 hover:bg-zinc-800">
                Sign out
              </button>
            )}
          </div>
        </header>

        {queue?.demo && (
          <p className="mb-6 text-sm leading-6 text-zinc-300">
            This is what a support agent sees. Decide on your own request, then go back
            to the customer to see the reply.
          </p>
        )}

        <div className="mb-6 flex gap-2 text-sm">
          {[false, true].map((closed) => (
            <button
              key={String(closed)}
              onClick={() => setShowClosed(closed)}
              aria-pressed={showClosed === closed}
              className={`rounded-lg px-4 py-2 ${
                showClosed === closed ? "bg-white text-black" : "text-zinc-400 hover:bg-zinc-800"
              }`}
            >
              {closed ? "Decided" : "Waiting"}
            </button>
          ))}
        </div>

        {error && <p role="alert" className="mb-4 text-sm text-red-400">{error}</p>}

        {queue && (
          <div className="grid items-start gap-6 md:grid-cols-2">
            <Section title="Refund requests" count={refunds.length}>
              {refunds.map((refund) => (
                <Card key={refund.refund_id} id={refund.refund_id} record={refund}
                  actions={[["approved", "Approve"], ["rejected", "Reject"]]} waitingStatus="pending"
                  onDecide={(decision, note) => decide("refunds", refund.refund_id, decision, note)}>
                  <p className="text-lg font-semibold">
                    {refund.currency}
                    {refund.amount.toLocaleString("en-NG", { minimumFractionDigits: 2 })}
                  </p>
                  <p className="text-sm text-zinc-300">
                    {refund.description}, {refund.transaction_id}
                    {refund.payment_date && `, paid ${refund.payment_date}`}
                  </p>
                  {refund.possible_duplicates.length > 0 && (
                    <p className="mt-2 text-sm text-amber-300">
                      Possible duplicate of {refund.possible_duplicates.join(", ")}
                    </p>
                  )}
                </Card>
              ))}
            </Section>

            <Section title="Disputes and tickets" count={tickets.length}>
              {tickets.map((ticket) => (
                <Card key={ticket.ticket_id} id={ticket.ticket_id} record={ticket}
                  actions={[["resolved", "Mark resolved"]]} waitingStatus="open"
                  onDecide={(decision, note) => decide("tickets", ticket.ticket_id, decision, note)}>
                  <p className="text-sm text-zinc-200">{ticket.issue}</p>
                </Card>
              ))}
            </Section>
          </div>
        )}
      </div>
    </main>
  );
}

function Section({ title, count, children }: { title: string; count: number; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-sm font-medium text-zinc-300">
        {title} ({count})
      </h2>
      {count ? (
        <div className="space-y-3">{children}</div>
      ) : (
        <p className="rounded-xl border border-dashed border-zinc-800 p-6 text-center text-sm text-zinc-500">
          Nothing here
        </p>
      )}
    </section>
  );
}

function Card({
  id, record, actions, waitingStatus, onDecide, children,
}: {
  id: string;
  record: Shared;
  actions: [string, string][];
  waitingStatus: string;
  onDecide: (decision: string, note: string) => Promise<string>;
  children: React.ReactNode;
}) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState("");

  async function submit(decision: string) {
    if (note.trim().length < 3) {
      setProblem("Add a short note first. The customer will read it.");
      return;
    }
    setSaving(true);
    setProblem(await onDecide(decision, note.trim()));
    setSaving(false);
  }

  return (
    <article className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <p className="font-medium">{record.customer_name}</p>
          <p className="text-xs text-zinc-400">{record.customer_email}</p>
        </div>
        <span className={`text-sm ${STATUS_STYLE[record.status] ?? "text-zinc-400"}`}>{record.status}</span>
      </div>

      {children}

      <p className="mt-3 break-all text-xs text-zinc-500">
        {id}, sent {when(record.created_at)}
      </p>

      {record.status === waitingStatus ? (
        <div className="mt-4">
          <label className="text-xs text-zinc-400" htmlFor={`note-${id}`}>
            Note to customer
          </label>
          <textarea
            id={`note-${id}`}
            value={note}
            maxLength={500}
            rows={2}
            onChange={(event) => setNote(event.target.value)}
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-black p-2 text-sm"
          />
          {problem && <p role="alert" className="mt-1 text-sm text-red-400">{problem}</p>}
          <div className="mt-2 flex gap-2">
            {actions.map(([decision, label], index) => (
              <button
                key={decision}
                disabled={saving}
                onClick={() => submit(decision)}
                className={`rounded-lg px-4 py-2 text-sm font-medium disabled:opacity-40 ${
                  index === 0 ? "bg-white text-black hover:bg-zinc-200" : "border border-zinc-600 hover:bg-zinc-800"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="mt-3 border-t border-zinc-800 pt-3 text-sm">
          <p className="text-zinc-300">{record.staff_note}</p>
          <p className="mt-1 text-xs text-zinc-500">
            {record.decided_by}, {when(record.decided_at)}
          </p>
        </div>
      )}
    </article>
  );
}

function SignIn({ notice, onSignIn }: { notice: string; onSignIn: (token: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setLoading(true);
    setProblem("");
    try {
      const response = await fetch(`${API_URL}/auth/staff/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await response.json();
      if (!response.ok) {
        setProblem(data.detail || data.error || "Couldn't sign in.");
      } else {
        onSignIn(data.access_token);
        return;
      }
    } catch {
      setProblem("Couldn't reach the backend. Check that it is running.");
    }
    setLoading(false);
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#09090b] p-6 text-white">
      <form onSubmit={submit} className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-900 p-8">
        <h1 className="mb-6 text-2xl font-bold">Staff sign-in</h1>
        <label className="text-sm" htmlFor="email">Email</label>
        <input id="email" type="email" required autoComplete="username" value={email}
          onChange={(event) => setEmail(event.target.value)}
          className="mb-5 mt-2 w-full rounded-lg border border-zinc-700 bg-black p-3" />
        <label className="text-sm" htmlFor="password">Password</label>
        <input id="password" type="password" required autoComplete="current-password" value={password}
          onChange={(event) => setPassword(event.target.value)}
          className="mb-5 mt-2 w-full rounded-lg border border-zinc-700 bg-black p-3" />
        {(problem || notice) && <p role="alert" className="mb-4 text-sm text-red-400">{problem || notice}</p>}
        <button disabled={loading} className="w-full rounded-lg bg-white p-3 font-semibold text-black disabled:opacity-50">
          {loading ? "Signing in..." : "Sign in"}
        </button>
      </form>
    </main>
  );
}
