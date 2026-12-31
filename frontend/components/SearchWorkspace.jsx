"use client";

import { Building2, Globe2, Layers3, SendHorizontal } from "lucide-react";
import { motion } from "framer-motion";
import { useMemo, useState } from "react";
import { runSearch } from "../lib/api";
import AnswerBlock from "./AnswerBlock";

const tabs = [
  { id: "public", label: "Public Law", icon: Globe2 },
  { id: "firm", label: "Firm Vault", icon: Building2 },
  { id: "combined", label: "Combined", icon: Layers3 },
];

export default function SearchWorkspace({ user, intent = "public" }) {
  const [mode, setMode] = useState(intent === "firm" ? "combined" : "public");
  const [query, setQuery] = useState(
    "What does Pakistani law say about a family settlement dispute?"
  );
  const [result, setResult] = useState(null);
  const [answerLanguage, setAnswerLanguage] = useState("auto");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const availableTabs = useMemo(() => {
    if (intent === "public" || !user || user.role === "public") {
      return tabs.filter((tab) => tab.id === "public");
    }
    return tabs;
  }, [intent, user]);
  const activeMode = availableTabs.some((tab) => tab.id === mode) ? mode : availableTabs[0].id;

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const data = await runSearch(activeMode, {
        query,
        top_k: 8,
        expand: activeMode === "public",
        include_answer: true,
        answer_language: activeMode === "public" ? answerLanguage : "auto",
      });
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <motion.main
      className="workspace liquid-glass-strong"
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.1, ease: "easeOut" }}
    >
      <div className="workspace-heading">
        <span>
          {intent === "firm" ? "Firm intelligence" : "Public legal oracle"}
        </span>
        <h2>
          {intent === "firm"
            ? "Search your vault or blend it with public law."
            : "Ask the law. Get cited answers."}
        </h2>
      </div>

      <div className="tab-bar">
        {availableTabs.map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              className={activeMode === tab.id ? "tab active" : "tab"}
              key={tab.id}
              disabled={busy}
              onClick={() => { if (mode !== tab.id) { setMode(tab.id); setQuery(""); setResult(null); } }}
              type="button"
            >
              <Icon size={17} />
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="search-options">
        <small>{activeMode === "public"
          ? "Public search can send your question to Groq. Keep confidential details out."
          : "Private mode searches locally and shows source passages only."}</small>
        {activeMode === "public" && (
          <label>
            Answer language
            <select value={answerLanguage} disabled={busy}
              onChange={(event) => { setAnswerLanguage(event.target.value); setResult(null); }}>
              <option value="auto">Match question</option>
              <option value="en">English</option>
              <option value="ur" lang="ur">اردو</option>
              <option value="ur-Latn">Roman Urdu</option>
            </select>
          </label>
        )}
      </div>
      <form className="composer" onSubmit={submit}>
        <textarea
          aria-label="Legal question"
          dir="auto"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Ask in English, Urdu or Roman Urdu…"
        />
        <button
          className="send-button"
          disabled={busy || query.trim().length < 2}
          type="submit"
          aria-label="Search"
        >
          <SendHorizontal size={20} />
        </button>
      </form>

      {error && <p className="form-error">{error}</p>}
      {busy ? <SkeletonResults /> : (
        <AnswerBlock result={result?.query === query && result.mode === activeMode ? result : null} />
      )}
    </motion.main>
  );
}

function SkeletonResults() {
  return (
    <section className="skeleton-wrap">
      <div className="dot-loader" aria-label="Loading">
        <span />
        <span />
        <span />
        <span />
        <span />
        <span />
      </div>
      <div className="skeleton line wide" />
      <div className="skeleton line" />
      <div className="skeleton line short" />
      <div className="skeleton card" />
      <div className="skeleton card" />
    </section>
  );
}
