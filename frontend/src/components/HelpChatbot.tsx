"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowRight, Compass, MessageSquare, RotateCcw, Send, X } from "lucide-react";
import { useAuth } from "@/components/AuthContext";
import { answerSiteQuery, QUICK_PROMPTS, type GuideLink, type GuideRole } from "@/lib/siteGuide";

interface ChatMessage {
  id: string;
  sender: "bot" | "user";
  text: string;
  links?: GuideLink[];
  roleNote?: string;
}

const WELCOME_MESSAGE: ChatMessage = {
  id: "welcome",
  sender: "bot",
  text: "Hi! Ask me where to find anything in CrisisGrid — e.g. reporting an emergency, tracking a code, satellite map, rescue teams, shelters, analytics, or audit logs.",
  links: [
    { label: "Report (/report)", href: "/report" },
    { label: "Track (/track)", href: "/track" },
  ],
};

export function HelpChatbot() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME_MESSAGE]);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  const sendQuery = (raw: string) => {
    const clean = raw.trim();
    if (!clean) return;
    const role = (user?.role ?? null) as GuideRole | null;
    const reply = answerSiteQuery(clean, role);
    const stamp = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setMessages((prev) => [
      ...prev,
      { id: `u-${stamp}`, sender: "user", text: clean },
      { id: `b-${stamp}`, sender: "bot", text: reply.text, links: reply.links, roleNote: reply.roleNote },
    ]);
    setInput("");
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendQuery(input);
  };

  const handleReset = () => {
    setMessages([WELCOME_MESSAGE]);
    setInput("");
  };

  return (
    <div className="fixed bottom-4 right-4 z-[60] flex flex-col items-end gap-2.5">
      {open && (
        <section
          aria-label="CrisisGrid Help Assistant"
          className="flex h-[min(520px,78vh)] w-[calc(100vw-2rem)] max-w-[360px] flex-col overflow-hidden rounded-lg border border-ops-borderStrong bg-ops-panel shadow-2xl"
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b border-ops-border bg-ops-surface px-3.5 py-2.5">
            <div className="flex items-center gap-2 min-w-0">
              <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-blue-500/15 text-blue-400 border border-blue-500/30">
                <Compass className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <h2 className="truncate text-xs font-semibold text-white">CrisisGrid Guide</h2>
                <p className="truncate text-[10px] text-ops-dim">Site navigation &amp; help</p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleReset}
                title="Reset conversation"
                aria-label="Reset conversation"
                className="rounded-md p-1.5 text-ops-muted hover:bg-ops-card hover:text-white transition-colors"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                title="Close assistant"
                aria-label="Close assistant"
                className="rounded-md p-1.5 text-ops-muted hover:bg-ops-card hover:text-white transition-colors"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto px-3 py-3 space-y-2.5">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.sender === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[88%] rounded-lg px-3 py-2 text-xs leading-relaxed ${
                    m.sender === "user"
                      ? "bg-blue-600 text-white"
                      : "border border-ops-border bg-ops-surface text-ops-text"
                  }`}
                >
                  <p className="whitespace-pre-line">{m.text}</p>
                  {m.roleNote && (
                    <p className="mt-1.5 rounded border border-amber-500/30 bg-amber-500/10 px-2 py-1 text-[10.5px] text-amber-200">
                      {m.roleNote}
                    </p>
                  )}
                  {m.links && m.links.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.links.map((link) => (
                        <Link
                          key={link.href + link.label}
                          href={link.href}
                          onClick={() => setOpen(false)}
                          className="inline-flex items-center gap-1 rounded border border-blue-500/35 bg-blue-500/10 px-2 py-1 text-[11px] font-medium text-blue-300 hover:bg-blue-500/20 hover:text-white transition-colors"
                        >
                          <span>{link.label}</span>
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Quick suggestion chips on initial view */}
            {messages.length === 1 && (
              <div className="pt-1">
                <div className="mb-1.5 text-[10px] font-medium uppercase tracking-wider text-ops-dim">
                  Quick questions
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => sendQuery(q)}
                      className="rounded-md border border-ops-border bg-ops-card px-2 py-1 text-left text-[11px] text-ops-muted hover:border-blue-500/40 hover:text-white transition-colors"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          {/* Disclaimer + Input */}
          <div className="border-t border-ops-border bg-ops-surface px-3 py-2">
            <form onSubmit={handleSubmit} className="flex items-center gap-1.5">
              <input
                ref={inputRef}
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask where to find something..."
                aria-label="Ask where to find something in CrisisGrid"
                className="ops-input min-h-[36px] text-xs"
              />
              <button
                type="submit"
                disabled={!input.trim()}
                aria-label="Send message"
                className="ops-btn-primary h-9 w-9 shrink-0 p-0 disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" />
              </button>
            </form>
            <p className="mt-1.5 text-center text-[9.5px] text-ops-dim">
              Navigation guide only — does not modify records or dispatch teams.
            </p>
          </div>
        </section>
      )}

      {/* Floating Toggle Button */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-label={open ? "Close CrisisGrid Guide" : "Open CrisisGrid Guide"}
        className="flex h-11 items-center gap-2 rounded-full border border-blue-500/45 bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-lg hover:bg-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-400/60 transition-colors"
      >
        {open ? <X className="h-4 w-4" /> : <MessageSquare className="h-4 w-4" />}
        <span className="hidden sm:inline">{open ? "Close Guide" : "Need Help?"}</span>
      </button>
    </div>
  );
}
