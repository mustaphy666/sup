"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export default function LoginPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [register, setRegister] = useState(false);
  const [showSignIn, setShowSignIn] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    // Free hosting sleeps when idle, so start waking it as soon as the page opens.
    fetch(`${API_URL}/health`).catch(() => {});
  }, []);

  async function enter(path: string, body?: object) {
    setLoading(true);
    setError("");
    const timer = setTimeout(() => setSlow(true), 3000);

    try {
      const response = await fetch(`${API_URL}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await response.json();

      if (!response.ok) {
        setError(data.detail || data.error || "Couldn't sign in.");
        return;
      }

      // A conversation belongs to one customer, so never carry it to another.
      localStorage.removeItem("supportflow_conversation_id");
      sessionStorage.removeItem("supportflow_staff_token");
      localStorage.setItem("supportflow_token", data.access_token);
      router.push("/");
    } catch {
      setError("Couldn't reach the server. Please try again in a minute.");
    } finally {
      clearTimeout(timer);
      setSlow(false);
      setLoading(false);
    }
  }

  return (
    <main className="min-h-dvh bg-[#09090b] text-white flex items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-md bg-zinc-900 border border-zinc-800 rounded-2xl p-6 sm:p-8">
        <h1 className="text-2xl font-bold mb-3">SupportFlow AI</h1>

        <p className="mb-6 leading-7 text-zinc-300">
          An AI support agent for failed transfers, double charges and refunds.
          It understands English and Pidgin, and a person makes the final decision.
        </p>

        <button
          type="button"
          disabled={loading}
          onClick={() => enter("/auth/demo")}
          className="w-full rounded-lg bg-white p-3 font-semibold text-black hover:bg-zinc-200 disabled:opacity-60"
        >
          {loading ? "Please wait..." : "Try the demo"}
        </button>

        <p className="mt-3 text-sm leading-6 text-zinc-400">
          No sign-up. You get your own sample customer, deleted after a day.
          Please don&apos;t type real account details.
        </p>

        {slow && (
          <p role="status" className="mt-4 text-sm leading-6 text-amber-300">
            The server is waking up. This can take about a minute the first time.
          </p>
        )}

        {error && (
          <p role="alert" className="mt-4 text-sm text-red-400">{error}</p>
        )}

        {!showSignIn ? (
          <button
            type="button"
            onClick={() => setShowSignIn(true)}
            className="mt-6 w-full text-sm text-zinc-400 hover:text-white"
          >
            Sign in with an account
          </button>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              enter(register ? "/auth/register" : "/auth/login", { email, password });
            }}
            className="mt-6 border-t border-zinc-800 pt-6"
          >
            {register && (
              <p className="mb-5 text-sm leading-6 text-zinc-300">
                Only customers already in the company&apos;s records can register.
                For testing, use tunde@example.com or amaka@example.com.
              </p>
            )}

            <label className="text-sm" htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="w-full mt-2 mb-5 p-3 rounded-lg bg-black border border-zinc-700"
            />

            <label className="text-sm" htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              required
              autoComplete={register ? "new-password" : "current-password"}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="w-full mt-2 mb-5 p-3 rounded-lg bg-black border border-zinc-700"
            />

            <button
              disabled={loading}
              className="w-full rounded-lg border border-zinc-600 p-3 font-semibold hover:bg-zinc-800 disabled:opacity-60"
            >
              {register ? "Create account" : "Sign in"}
            </button>

            <button
              type="button"
              onClick={() => setRegister(!register)}
              className="w-full mt-5 text-sm text-zinc-400 hover:text-white"
            >
              {register
                ? "Already have an account? Sign in"
                : "New customer? Create an account"}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
