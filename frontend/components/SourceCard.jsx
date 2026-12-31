"use client";

import { ChevronDown, ChevronUp, FileText } from "lucide-react";
import { useState } from "react";

function getMatchStrength(source) {
  if (source.note && source.relevance_score == null) return null;
  if (source.low_confidence) return "weak";
  const score =
    source.relevance_score ?? source.rerank_score ?? source.combined_score ?? source.faiss_score;
  if (typeof score !== "number") return "weak";
  if (score >= 0.7) return "strong";
  if (score >= 0.4) return "moderate";
  return "weak";
}

const matchLabels = {
  strong: "Strong Match",
  moderate: "Moderate Match",
  weak: "Weak Match",
};

export default function SourceCard({ source, index }) {
  const [open, setOpen] = useState(index === 0);
  const score =
    source.relevance_score ?? source.rerank_score ?? source.combined_score ?? source.faiss_score;
  const strength = getMatchStrength(source);
  const { page_start: start, page_end: end } = source;
  const pages = start && (end && end !== start ? `PDF pp. ${start}–${end}` : `PDF p. ${start}`);

  return (
    <article
      className={`source-card${strength ? ` match-${strength}` : ""}`}
    >
      <button
        className="source-head"
        type="button"
        onClick={() => setOpen((value) => !value)}
      >
        <span className="source-icon">
          <FileText size={18} />
        </span>
        <span className="source-title-group">
          <span className="source-title">
            [{index + 1}] {source.law_title || source.source_doc || "Unknown source"}
          </span>
          <span className="source-meta">
            {[source.section_hint, pages, source.ocr_pages?.length ? "OCR" : null, source.corpus || "public"].filter(Boolean).join(" · ")}
          </span>
        </span>
        <span style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          {strength && (
            <span className={`match-label ${strength}`}>
              {matchLabels[strength]}
            </span>
          )}
          {typeof score === "number" && (
            <span className="score">{score.toFixed(2)}</span>
          )}
        </span>
        {open ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
      </button>

      {open && (
        <div className="source-body">
          {source.law_title && <small>{source.source_doc}</small>}
          <div className="source-badges">
            <span>{source.law_domain || "general"}</span>
            <span>{source.access_level || "public"}</span>
            {source.low_confidence && (
              <span className="muted-badge">low match</span>
            )}
          </div>
          {source.note && <small>{source.note}</small>}
          {source.ocr_pages?.length > 0 && (
            <small>OCR on PDF page(s) {source.ocr_pages.join(", ")}. Verify wording and numbers against the scan.</small>
          )}
          <p dir="auto">{source.text}</p>
        </div>
      )}
    </article>
  );
}
