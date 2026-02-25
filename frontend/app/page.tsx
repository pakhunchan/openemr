"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import { sendMessage } from "@/lib/api";

interface Message {
  role: "user" | "assistant";
  content: string;
}

function generateSessionId(): string {
  return crypto.randomUUID();
}

const PROD_PATIENTS = [
  { name: "Al123 Konopelski743", uuid: "a128eae4-487b-4c62-ac11-d2ecafe1aeae" },
  { name: "Eli762 Nicolas769", uuid: "a128eb8e-e3aa-4f1d-b89a-b30c001015fb" },
  { name: "Danielle72 Witting912", uuid: "a128eb53-10d9-4b00-acb9-f8c3d6105adc" },
];

const EXAMPLE_PATIENTS: { name: string; uuid: string }[] = (() => {
  try {
    const raw = process.env.NEXT_PUBLIC_EXAMPLE_PATIENTS;
    if (raw) return JSON.parse(raw);
  } catch {}
  return PROD_PATIENTS;
})();

export default function Home() {
  const [patientId, setPatientId] = useState("");
  const [activePatientId, setActivePatientId] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const handleSend = useCallback(
    async (messageText: string, currentSessionId: string) => {
      if (!messageText.trim() || !activePatientId) return;

      const userMessage: Message = { role: "user", content: messageText };
      setMessages((prev) => [...prev, userMessage]);
      setInput("");
      setLoading(true);
      setError(null);

      try {
        const res = await sendMessage(
          activePatientId,
          messageText,
          currentSessionId || undefined
        );
        setSessionId(res.session_id);
        const assistantMessage: Message = {
          role: "assistant",
          content: res.response,
        };
        setMessages((prev) => [...prev, assistantMessage]);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to send message");
      } finally {
        setLoading(false);
      }
    },
    [activePatientId]
  );

  const handleStartChat = (overrideId?: string) => {
    const id = overrideId || patientId.trim();
    if (!id) return;
    const newSessionId = generateSessionId();
    setPatientId(id);
    setActivePatientId(id);
    setSessionId(newSessionId);
    setMessages([]);
    setError(null);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;
    handleSend(input, sessionId);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <div className="flex h-screen flex-col bg-gray-50">
      {/* Header */}
      <header className="border-b bg-white px-4 py-3 shadow-sm">
        <div className="mx-auto flex max-w-3xl items-center gap-3">
          <h1 className="text-lg font-semibold text-gray-900">
            OpenEMR Agent
          </h1>
          <div className="flex flex-1 items-center gap-2">
            <input
              type="text"
              placeholder="Patient UUID"
              value={patientId}
              onChange={(e) => setPatientId(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleStartChat();
              }}
              className="flex-1 rounded-lg border border-gray-300 px-3 py-1.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
              disabled={loading}
            />
            <button
              onClick={() => handleStartChat()}
              disabled={!patientId.trim() || loading}
              className="rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Start
            </button>
          </div>
        </div>
      </header>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="mx-auto max-w-3xl space-y-4">
          {!activePatientId && (
            <div className="flex flex-col items-center pt-24 text-center">
              <p className="text-gray-400 mb-6">
                Enter a patient UUID above, or try an example:
              </p>
              <div className="flex flex-col gap-2 w-full max-w-sm">
                {EXAMPLE_PATIENTS.map((p) => (
                  <button
                    key={p.uuid}
                    onClick={() => handleStartChat(p.uuid)}
                    className="flex items-center justify-between rounded-lg border border-gray-200 bg-white px-4 py-3 text-left shadow-sm hover:border-blue-300 hover:bg-blue-50 transition-colors"
                  >
                    <span className="text-sm font-medium text-gray-900">
                      {p.name}
                    </span>
                    <span className="text-xs text-gray-400 font-mono">
                      {p.uuid.slice(0, 8)}...
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => (
            <div
              key={i}
              className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-3 ${
                  msg.role === "user"
                    ? "bg-blue-600 text-white"
                    : "bg-white text-gray-900 shadow-sm border border-gray-200"
                }`}
              >
                {msg.role === "assistant" ? (
                  <div className="prose prose-sm max-w-none prose-headings:mt-3 prose-headings:mb-1 prose-p:my-1 prose-ul:my-1 prose-li:my-0">
                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                  </div>
                ) : (
                  <p className="text-sm whitespace-pre-wrap">{msg.content}</p>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div className="flex justify-start">
              <div className="rounded-2xl bg-white px-4 py-3 shadow-sm border border-gray-200">
                <div className="flex items-center gap-1.5">
                  <div className="h-2 w-2 animate-bounce rounded-full bg-gray-400 [animation-delay:-0.3s]" />
                  <div className="h-2 w-2 animate-bounce rounded-full bg-gray-400 [animation-delay:-0.15s]" />
                  <div className="h-2 w-2 animate-bounce rounded-full bg-gray-400" />
                </div>
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input bar */}
      {activePatientId && (
        <div className="border-t bg-white px-4 py-3">
          <form
            onSubmit={handleSubmit}
            className="mx-auto flex max-w-3xl items-center gap-2"
          >
            <input
              ref={inputRef}
              type="text"
              placeholder="Ask about this patient..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              disabled={loading}
              className="flex-1 rounded-xl border border-gray-300 px-4 py-2.5 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:bg-gray-50"
            />
            <button
              type="submit"
              disabled={!input.trim() || loading}
              className="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Send
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
