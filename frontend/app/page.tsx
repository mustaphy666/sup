"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

type Message = {
  role: "user" | "assistant";
  content: string;
};

type Customer = {
  customerId: string;
  name: string;
  email: string;
  plan: string;
  status: string;
};

type Transaction = {
  transaction_id: string;
  amount: number;
  currency: string;
  description: string;
  date: string;
  reversed?: boolean;
  status: string;
};

type Refund = {
  refund_id: string;
  transaction_id: string;
  amount: number;
  currency: string;
  reason: string;
  status: string;
  created_at: string;
  staff_note?: string | null;
};

type Ticket = {
  ticket_id: string;
  issue: string;
  status: string;
  created_at: string;
  staff_note?: string | null;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ||"http://127.0.0.1:8000";

function nameSources(text: string) {
  // Staff and tests use the passage IDs. Customers only need the policy's name.
  return text.replace(/ ?\[([a-z]+)_policy:\d+\]/g, (_, name: string) =>
    ` (${name.charAt(0).toUpperCase()}${name.slice(1)} policy)`
  );
}

function RefreshOnReturn({ onReturn }: { onReturn: () => void }) {
  // Pick up staff decisions when the customer comes back to this tab.
  useEffect(() => {
    window.addEventListener("focus", onReturn);
    return () => window.removeEventListener("focus", onReturn);
  }, [onReturn]);

  return null;
}

export default function Home() {
  const router = useRouter();
  const [customerId, setCustomerId] = useState("");
  const [token, setToken] = useState("");

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");

  const [loading, setLoading] = useState(false);
  const [showAccount, setShowAccount] = useState(false);
  const [demo, setDemo] = useState(false);
  const lastQuestion = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Keep the latest question at the top, so its answer reads from the start.
    lastQuestion.current?.scrollIntoView({ block: "start" });
  }, [messages, loading]);

  const [conversationId, setConversationId] = useState("");

  const [customer, setCustomer] =
    useState<Customer | null>(null);

  const [transactions, setTransactions] =
    useState<Transaction[]>([]);

  const [refunds, setRefunds] =
    useState<Refund[]>([]);

  const [tickets, setTickets] =
    useState<Ticket[]>([]);

  const [quickReplies, setQuickReplies] =
    useState<string[]>([]);

  const [lastActions, setLastActions] =
    useState<string[]>([]);

  async function initialize() {
  try {
    const savedToken = localStorage.getItem("supportflow_token");

    if (!savedToken) {
      router.push("/login");
      return;
    }
    setToken(savedToken);
    const userResponse = await fetch(`${API_URL}/auth/me`, {
      headers: {
        Authorization: `Bearer ${savedToken}`,
      },
    });

    if (!userResponse.ok) {
      localStorage.removeItem("supportflow_token");
      router.push("/login");
      return;
    }

    const user = await userResponse.json();
    const id = user.customer_id;

    if (!id) {
      throw new Error("Customer ID was not returned by /auth/me");
    }

    setToken(savedToken);
    setCustomerId(id);
    setDemo(Boolean(user.demo));

    let conversation = localStorage.getItem(
      "supportflow_conversation_id"
    );

    if (!conversation) {
      conversation = crypto.randomUUID();
      localStorage.setItem(
        "supportflow_conversation_id",
        conversation
      );
    }

    setConversationId(conversation);

    await Promise.all([
      loadConversation(conversation, id, savedToken),
      loadCustomer(id, savedToken),
      loadRefunds(id, savedToken),
      loadTickets(id, savedToken),
    ]);
  } catch (error) {
    console.error("Initialization failed:", error);
  }
}

  useEffect(() => {
    const timer = setTimeout(initialize, 0);
    return () => clearTimeout(timer);
    // Runs once: it loads the signed-in customer when the page opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function loadConversation(id: string,
    customer: string,
  authToken: string
  ) {
    try {
      const response = await fetch(
        `${API_URL}/conversations/${id}?customerId=${customer}`,
        {headers: {
           Authorization: `Bearer ${authToken}`,
    },}
      );

      if (!response.ok){
      console.error("Customer request failed:", response.status);
      return;
    }

      const data = await response.json();

      setMessages(data.messages || []);
    } catch (error) {
      console.error(error);
    }
  }

  async function loadCustomer(
    customer: string,
  authToken: string
  ) {
    try {
      const response = await fetch(
        `${API_URL}/customers/${customer}`,
        {headers: {
           Authorization: `Bearer ${authToken}`,
    },}
      );

      if (!response.ok) return;

      const data = await response.json();

      setCustomer(data.customer?.customer ?? null);

      setTransactions(
        data.transactions?.transactions || []
      );
    } catch (error) {
      console.error(error);
    }
  }

  async function loadRefunds(
    customer: string,
  authToken: string
  ) {
    try {
      const response = await fetch(
        `${API_URL}/customers/${customer}/refunds`,
          {headers: {
           Authorization: `Bearer ${authToken}`,
    },}
  
      );

      if (!response.ok) {
      console.error("Customer request failed:", response.status);
      return;
    }
      const data = await response.json();

      setRefunds(data.refunds || []);
    } catch (error) {
      console.error(error);
    }
  }

  async function loadTickets(customer: string,
    authToken: string) {
    try {
      const response = await fetch(
        `${API_URL}/customers/${customer}/tickets`,
        {
    headers: {
      Authorization: `Bearer ${authToken}`,
    },
  }
      );

      if (!response.ok) {
      console.error("Customer request failed:", response.status);
      return;
    }
      const data = await response.json();

      setTickets(data.tickets || []);
    } catch (error) {
      console.error(error);
    }
  }

  async function refreshCustomerData() {
    if (!customerId || !token) return;
    await Promise.all([
      loadCustomer(customerId, token),
      loadRefunds(customerId, token),
      loadTickets(customerId, token),
    ]);
  }

  function logout() {
    localStorage.removeItem("supportflow_token");
    localStorage.removeItem("supportflow_conversation_id");
    sessionStorage.removeItem("supportflow_staff_token");
    router.push("/login");
  }

  async function openStaffView() {
    const response = await fetch(`${API_URL}/auth/demo/staff`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    }).catch(() => null);
    if (!response?.ok) {
      logout();
      return;
    }
    const data = await response.json();
    sessionStorage.setItem("supportflow_staff_token", data.access_token);
    router.push("/staff");
  }

  async function sendMessage(preset?: string) {
    const message = (preset ?? input).trim();

    if (!message || loading) return;

    setMessages((previous) => [
      ...previous,
      {
        role: "user",
        content: message,
      },
    ]);

    setInput("");
    setLoading(true);
    setLastActions([]);
    setQuickReplies([]);

    try {
      const response = await fetch(
        `${API_URL}/chat`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
        
            conversation_id: conversationId,
            message,
          }),
        }
      );

      if (response.status === 401) {
        logout();
        return;
      }

      if (response.status === 429) {
        setMessages((previous) => [
          ...previous,
          {
            role: "assistant",
            content: "You're sending messages quickly. Please wait a minute and try again.",
          },
        ]);
        return;
      }

      if (!response.ok) {
        throw new Error("Chat request failed");
      }

      const data = await response.json();

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content:
            data.response ||
            "I couldn't generate a response.",
        },
      ]);

      setLastActions(data.actions || []);
      setQuickReplies([
        ...(data.confirm ? [data.confirm] : []),
        ...(data.review_offered ? ["Request human review"] : []),
      ]);

      await refreshCustomerData();
    } catch (error) {
      console.error(error);

      setMessages((previous) => [
        ...previous,
        {
          role: "assistant",
          content:
            "Sorry, I couldn't connect to the SupportFlow backend.",
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  async function clearChat() {
    try {
      await fetch(
        `${API_URL}/conversations/${conversationId}?customerId=${customerId}`,
        {
          method: "DELETE",
          headers: {
  Authorization: `Bearer ${token}`,
},
        }
      );

      setMessages([]);
      setLastActions([]);
      setQuickReplies([]);
    } catch (error) {
      console.error(error);
    }
  }

  function formatAction(action: string) {
    return action
      .replace("Used tool: ", "")
      .replaceAll("_", " ")
      .replace(/\b\w/g, (letter) =>
        letter.toUpperCase()
      );
  }

  function formatDate(date: string) {
    return new Date(date).toLocaleDateString(
      "en-US",
      {
        month: "short",
        day: "numeric",
        year: "numeric",
      }
    );
  }
  return (
    <main className="h-dvh overflow-hidden bg-[#09090b] text-white flex">
      <RefreshOnReturn onReturn={refreshCustomerData} />

      {/* =====================================================
          LEFT SIDEBAR
      ====================================================== */}

      <aside className="hidden w-60 shrink-0 flex-col overflow-y-auto border-r border-zinc-800 bg-[#0d0d0f] p-5 lg:flex">

        <div>

          {/* Logo */}

          <div className="flex items-center gap-3 mb-10">

            <div className="w-10 h-10 rounded-xl bg-white text-black flex items-center justify-center font-bold">
              S
            </div>

            <div>
              <h1 className="font-semibold">
                SupportFlow
              </h1>

              <p className="text-sm text-zinc-400">
                AI Support Agent
              </p>
            </div>

          </div>

          {/* Navigation */}

          <p className="text-xs text-zinc-400 uppercase tracking-widest mb-3">
            Workspace
          </p>

          <div className="bg-zinc-800/60 border border-zinc-700/50 rounded-xl px-3 py-3 text-sm">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-green-500" />
              Live Conversation
            </div>
          </div>

        </div>
        

        {/* Agent capabilities */}

        <div className="mt-8">

          <p className="text-xs text-zinc-400 uppercase tracking-widest mb-3">
            Agent capabilities
          </p>

          <div className="space-y-2 text-sm text-zinc-400">

            <div className="flex gap-2">
              <span>✦</span>
              Tool Calling
            </div>

            <div className="flex gap-2">
              <span>✦</span>
              Knowledge Retrieval
            </div>

            <div className="flex gap-2">
              <span>✦</span>
              Customer Memory
            </div>

            <div className="flex gap-2">
              <span>✦</span>
              Support Actions
            </div>

          </div>

        </div>


        <div className="mt-auto border-t border-zinc-800 pt-4">

          <p className="text-sm text-zinc-400">
            Customer
          </p>

          <p className="text-sm mt-1">
            {customer?.name || "Loading..."}
          </p>

          <p className="text-sm text-zinc-400">
            {customerId}
          </p>

        </div>
        <button
        onClick={logout}
        className="mt-4 w-full bg-red-600 text-white rounded-lg p-2 text-sm font-semibold hover:bg-red-700 transition"
      >
        Logout
      </button>

      </aside>


      {/* =====================================================
          CENTER CHAT
      ====================================================== */}

      <section className="flex-1 min-w-0 min-h-0 flex flex-col">

        {/* Header */}

        <header className="h-16 shrink-0 border-b border-zinc-800 px-4 sm:px-7 flex items-center justify-between gap-3">

          <div>

            <h2 className="font-semibold">
              <span className="sm:hidden">Support</span>
              <span className="hidden sm:inline">Customer Support</span>
            </h2>

            <p className="hidden text-sm text-zinc-400 sm:block">
              Payments, refunds and transfers
            </p>

          </div>

          <div className="flex gap-2">
            {demo && (
              <button
                onClick={openStaffView}
                className="whitespace-nowrap rounded-lg bg-white px-3 py-2 text-sm font-medium text-black hover:bg-zinc-200"
              >
                Staff view
              </button>
            )}
            <button
              onClick={() => setShowAccount(true)}
              className="whitespace-nowrap text-sm text-zinc-300 hover:text-white border border-zinc-700 rounded-lg px-3 py-2 lg:hidden"
            >
              Account
            </button>
            <button
              onClick={clearChat}
              className="whitespace-nowrap text-sm text-zinc-300 hover:text-white border border-zinc-700 rounded-lg px-3 py-2"
            >
              Clear<span className="hidden sm:inline"> conversation</span>
            </button>
          </div>

        </header>


        {/* Chat */}

        <div className="flex-1 min-h-0 overflow-y-auto px-4 py-6 sm:px-8">

          {messages.length === 0 ? (

            <div className="max-w-2xl mx-auto mt-4">

              <div className="text-center">

                <div className="mx-auto w-14 h-14 rounded-2xl bg-zinc-900 border border-zinc-800 flex items-center justify-center text-2xl mb-5">
                  ✦
                </div>

                <h2 className="text-2xl font-semibold mb-3">
                  SupportFlow
                </h2>

                <p className="text-sm text-zinc-400 leading-6">
                  Ask about a failed transfer, a double charge or a refund. You can write in English or Pidgin.
                </p>

              </div>


              {/* Suggested prompts */}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-8">

                {[
                  "Why was I charged twice?",
                  "My transfer failed but I was debited",
                  "What is my current plan?",
                  "How long does a reversal take?",
                ].map((question) => (

                  <button
                    key={question}
                    onClick={() =>
                      setInput(question)
                    }
                    className="text-left border border-zinc-800 bg-zinc-900/40 hover:bg-zinc-800 rounded-xl p-4 text-sm text-zinc-300 transition"
                  >
                    {question}
                  </button>

                ))}

              </div>

            </div>

          ) : (

            <div className="max-w-3xl mx-auto space-y-6">

              {messages.map(
                (message, index) => (

                  <div
                    key={index}
                    ref={
                      index === messages.findLastIndex((m) => m.role === "user")
                        ? lastQuestion
                        : null
                    }
                    className={`scroll-mt-4 flex ${
                      message.role === "user"
                        ? "justify-end"
                        : "justify-start"
                    }`}
                  >

                    <div
                      className={`max-w-[88%] sm:max-w-[78%] whitespace-pre-wrap break-words rounded-2xl px-5 py-3 text-[15px] leading-6 ${
                        message.role === "user"
                          ? "bg-white text-black"
                          : "bg-zinc-900 border border-zinc-800 text-zinc-200"
                      }`}
                    >
                      {message.role === "assistant"
                        ? nameSources(message.content)
                        : message.content}
                    </div>

                  </div>

                )
              )}


              {/* Loading */}

              {loading && (

                <div className="max-w-[78%] border border-zinc-800 bg-zinc-900 rounded-2xl p-5">

                  <div className="flex items-center gap-3 mb-4">

                    <div className="w-2 h-2 bg-blue-400 rounded-full animate-pulse" />

                    <span className="text-sm text-zinc-400">
                      SupportFlow is working...
                    </span>

                  </div>

                  <div className="space-y-3">

                    <div className="text-sm text-zinc-400">
                      Understanding request
                    </div>

                    <div className="text-sm text-zinc-400">
                      Selecting appropriate tools
                    </div>

                    <div className="text-sm text-zinc-400">
                      Executing support workflow
                    </div>

                  </div>

                </div>

              )}


              {/* Agent Activity */}

              {lastActions.length > 0 && !loading && (
                <p className="text-sm text-zinc-400">
                  <span className="text-green-400">✓</span>{" "}
                  {lastActions.map(formatAction).join(", ")}
                </p>
              )}

            </div>

          )}

        </div>


        {/* Input */}

        <div className="shrink-0 border-t border-zinc-800 p-3 sm:p-5">

          <div className="max-w-3xl mx-auto">

            {quickReplies.length > 0 && !loading && (
              <div className="flex flex-wrap gap-2 mb-3">
                {quickReplies.map((reply) => (
                  <button
                    key={reply}
                    onClick={() => sendMessage(reply)}
                    className="border border-zinc-600 rounded-xl px-4 py-2 text-sm hover:bg-zinc-800 transition"
                  >
                    {reply}
                  </button>
                ))}
              </div>
            )}

            <div className="flex items-end gap-3 bg-zinc-900 border border-zinc-700 rounded-2xl p-2 focus-within:border-zinc-500">

              <textarea
                value={input}
                onChange={(event) =>
                  setInput(event.target.value)
                }
                onKeyDown={(event) => {

                  if (
                    event.key === "Enter" &&
                    !event.shiftKey
                  ) {
                    event.preventDefault();
                    sendMessage();
                  }

                }}
                placeholder="Ask SupportFlow..."
                rows={1}
                className="flex-1 bg-transparent outline-none resize-none px-3 py-3 text-sm placeholder:text-zinc-500"
              />

              <button
                onClick={() => sendMessage()}
                disabled={
                  loading || !input.trim()
                }
                className="bg-white text-black rounded-xl px-5 py-3 text-sm font-medium hover:bg-zinc-200 disabled:opacity-30 transition"
              >
                Send
              </button>

            </div>

            <p className="text-center text-xs text-zinc-400 mt-2">
              AI-generated responses may require verification.
            </p>

          </div>

        </div>

      </section>


      {/* =====================================================
          RIGHT CUSTOMER PANEL
      ====================================================== */}

      <aside
        className={`${
          showAccount ? "fixed inset-0 z-10 w-full" : "hidden"
        } shrink-0 overflow-y-auto border-l border-zinc-800 bg-[#0d0d0f] p-5 lg:static lg:block lg:w-80`}
      >

        <div className="mb-5 flex justify-between lg:hidden">
          <button
            onClick={() => setShowAccount(false)}
            className="rounded-lg border border-zinc-700 px-3 py-2 text-sm"
          >
            Back to chat
          </button>
          <button
            onClick={logout}
            className="rounded-lg border border-zinc-700 px-3 py-2 text-sm"
          >
            Logout
          </button>
        </div>


        {/* Customer header */}

        <div className="flex items-center justify-between mb-6">

          <div>

            <p className="text-xs text-zinc-400 uppercase tracking-widest">
              Customer
            </p>

            <h3 className="font-semibold mt-1">
              Account overview
            </h3>

          </div>

          <span className="text-xs text-green-400 bg-green-400/10 border border-green-500/20 px-2 py-1 rounded-full">
            {customer?.status || "Loading"}
          </span>

        </div>


        {/* Customer card */}

        <div className="border border-zinc-800 rounded-2xl p-4 mb-5">

          <div className="flex items-center gap-3">

            <div className="w-11 h-11 rounded-full bg-zinc-800 flex items-center justify-center font-medium">
              {customer?.name?.charAt(0) || "?"}
            </div>

            <div>

              <p className="text-sm font-medium">
                {customer?.name || "Loading..."}
              </p>

              <p className="text-sm text-zinc-400">
                {customer?.email || "..."}
              </p>

            </div>

          </div>


          <div className="border-t border-zinc-800 mt-4 pt-4 flex justify-between">

            <span className="text-sm text-zinc-400">
              Subscription
            </span>

            <span className="text-sm font-medium">
              {customer?.plan || "..."}
            </span>

          </div>

        </div>


        {/* Transactions */}

        <div className="mb-6">

          <div className="flex justify-between items-center mb-3">

            <h3 className="text-sm font-medium">
              Payments on record
            </h3>

            <span className="text-xs text-zinc-400">
              {transactions.length}
            </span>

          </div>


          <p className="mb-3 text-sm leading-5 text-zinc-400">
            Demo account with sample payments, as if copied from the
            company&apos;s own records.
          </p>

          <div className="space-y-2">

            {transactions.map(
              (transaction) => (

                <div
                  key={transaction.transaction_id}
                  className="border border-zinc-800 rounded-xl p-3"
                >

                  <div className="flex justify-between mb-1">

                    <span className="text-xs text-zinc-400">
                      {transaction.transaction_id}
                    </span>

                    <span className="text-sm font-medium">
                      {transaction.currency}
                      {transaction.amount.toLocaleString("en-NG", { minimumFractionDigits: 2 })}
                    </span>

                  </div>

                  <p className="text-sm text-zinc-400">
                    {transaction.description}
                  </p>

                  <div className="flex justify-between mt-2">

                    <span className="text-xs text-zinc-400">
                      {transaction.date}
                    </span>

                    <span className={`text-xs ${
                      transaction.reversed || transaction.status === "completed"
                        ? "text-green-500"
                        : transaction.status === "failed"
                          ? "text-red-400"
                          : "text-amber-400"
                    }`}>
                      {transaction.reversed ? "reversed" : transaction.status}
                    </span>

                  </div>

                </div>

              )
            )}

          </div>

        </div>


        {/* Refunds */}

        <div className="mb-6">

          <div className="flex items-center justify-between mb-3">

            <h3 className="text-sm font-medium">
              Refund Requests
            </h3>

            <span className="text-xs text-zinc-400">
              {refunds.length}
            </span>

          </div>


          {refunds.length === 0 ? (

            <div className="border border-dashed border-zinc-800 rounded-xl p-4 text-center">

              <p className="text-xs text-zinc-400">
                No refund requests
              </p>

            </div>

          ) : (

            <div className="space-y-2">

              {refunds.map((refund) => (

                <div
                  key={refund.refund_id}
                  className="border border-zinc-800 rounded-xl p-3"
                >

                  <div className="flex justify-between">

                    <span className="text-xs text-zinc-400">
                      {refund.refund_id}
                    </span>

                    <span className={`text-xs ${
                      refund.status === "approved"
                        ? "text-green-400"
                        : refund.status === "rejected"
                          ? "text-red-400"
                          : "text-yellow-400"
                    }`}>
                      {refund.status}
                    </span>

                  </div>

                  <p className="text-sm mt-2">
                    {refund.currency}
                    {refund.amount.toLocaleString("en-NG", { minimumFractionDigits: 2 })}
                  </p>

                  <p className="text-xs text-zinc-400 mt-1">
                    {refund.transaction_id}
                  </p>

                  {refund.staff_note && (
                    <p className="text-sm text-zinc-300 mt-2">
                      Our team: {refund.staff_note}
                    </p>
                  )}

                </div>

              ))}

            </div>

          )}

        </div>


        {/* Tickets */}

        <div>

          <div className="flex items-center justify-between mb-3">

            <h3 className="text-sm font-medium">
              Support Tickets
            </h3>

            <span className="text-xs text-zinc-400">
              {tickets.length}
            </span>

          </div>


          {tickets.length === 0 ? (

            <div className="border border-dashed border-zinc-800 rounded-xl p-4 text-center">

              <p className="text-xs text-zinc-400">
                No support tickets
              </p>

            </div>

          ) : (

            <div className="space-y-2">

              {tickets.map((ticket) => (

                <div
                  key={ticket.ticket_id}
                  className="border border-zinc-800 rounded-xl p-3"
                >

                  <div className="flex justify-between">

                    <span className="text-xs text-zinc-400">
                      {ticket.ticket_id}
                    </span>

                    <span className="text-xs text-blue-400">
                      {ticket.status}
                    </span>

                  </div>

                  <p className="text-sm text-zinc-400 mt-2">
                    {ticket.issue}
                  </p>

                  {ticket.staff_note && (
                    <p className="text-sm text-zinc-300 mt-2">
                      Our team: {ticket.staff_note}
                    </p>
                  )}

                  <p className="text-xs text-zinc-400 mt-2">
                    {formatDate(ticket.created_at)}
                  </p>

                </div>

              ))}

            </div>

          )}

        </div>

      </aside>

    </main>
  );
}