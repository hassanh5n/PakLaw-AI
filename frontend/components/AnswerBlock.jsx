import { Sparkles } from "lucide-react";
import ConfidenceBadge from "./ConfidenceBadge";
import SourceCard from "./SourceCard";

function formatAnswer(text) {
  if (!text) return null;

  const lines = text.split("\n");
  const elements = [];
  let listBuffer = [];
  let listType = null;

  function flushList() {
    if (listBuffer.length === 0) return;
    const tag = listType === "ol" ? "ol" : "ul";
    elements.push(
      tag === "ol" ? (
        <ol key={`list-${elements.length}`}>
          {listBuffer.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ol>
      ) : (
        <ul key={`list-${elements.length}`}>
          {listBuffer.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )
    );
    listBuffer = [];
    listType = null;
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line) {
      flushList();
      continue;
    }

    // Numbered list: "1." "2." etc
    const olMatch = line.match(/^\d+[.)]\s+(.+)/);
    if (olMatch) {
      if (listType && listType !== "ol") flushList();
      listType = "ol";
      listBuffer.push(formatInline(olMatch[1]));
      continue;
    }

    // Bullet list: "- " or "• "
    const ulMatch = line.match(/^[-•*]\s+(.+)/);
    if (ulMatch) {
      if (listType && listType !== "ul") flushList();
      listType = "ul";
      listBuffer.push(formatInline(ulMatch[1]));
      continue;
    }

    // Not a list item — flush any pending list
    flushList();

    // Section header-like lines (ALL CAPS or ending with ":")
    if (
      line.length < 80 &&
      (line === line.toUpperCase() || /^[A-Z][^.]*:$/.test(line))
    ) {
      elements.push(
        <h4 key={`h-${i}`}>{line.replace(/:$/, "")}</h4>
      );
      continue;
    }

    // Regular paragraph
    elements.push(<p key={`p-${i}`}>{formatInline(line)}</p>);
  }

  flushList();
  return elements;
}

function formatInline(text) {
  // Bold: **text** or __text__
  const parts = text.split(/(\*\*[^*]+\*\*|__[^_]+__)/g);
  if (parts.length <= 1) return text;

  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("__") && part.endsWith("__")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    return part;
  });
}

const labels = {
  en: ["Partial answer.", "Check who qualifies and which conditions apply in the source.",
    "Based on the indexed texts. Check the full provision and any later amendments.", "Retrieved sources"],
  ur: ["جزوی جواب۔", "اصل متن میں اہلیت اور شرائط دیکھیں۔",
    "یہ جواب دستیاب متن پر مبنی ہے۔ پوری دفعہ اور بعد کی ترامیم دیکھیں۔", "متعلقہ ماخذ"],
  "ur-Latn": ["Juzvi jawab.", "Asal matn mein ahliyat aur sharaait dekhein.",
    "Jawab dastiyab matn par mabni hai. Poori dafa aur baad ki tarameem dekhein.", "Mutaliqa hawalay"],
};

function CitedAnswer({ result, lang }) {
  const [partial, conditions, reminder] = labels[lang];
  const direction = lang === "ur" ? "rtl" : "ltr";
  return (
    <>
      {result.answer_status === "partial" && (
        <p lang={lang} dir={direction}>
          <strong>{partial}</strong> {result.scope_note || "Other conditions may apply."}
          {!result.scope_note && !!result.qualification_sources?.length && (
            <> Check retrieved {result.qualification_sources.length === 1 ? "passage" : "passages"} {result.qualification_sources.join(", ")} for details.</>
          )}
        </p>
      )}
      {result.citations.map(({ source, text, quote, english_text }, i) => {
        const row = result.sources[source - 1];
        const showConditions = result.answer_status === "partial" &&
          /\b(exempt\w*|except\w*|unless|provided that|does not apply|shall not apply|istisna|siwaye|bashart|ilawa)\b|استثنا|سوا|علاوہ|بشرط/i.test(text);
        const pages = row.page_start && (
          row.page_end && row.page_end !== row.page_start
            ? `PDF pp. ${row.page_start}–${row.page_end}`
            : `PDF p. ${row.page_start}`
        );
        return (
          <div className="answer-claim" key={`${row.chunk_id}-${i}`}>
            <p lang={lang} dir={direction}>{text}</p>
            <details open={showConditions}>
              <summary dir="ltr">
                [{source}] {[row.law_title || row.source_doc, row.section_hint, pages].filter(Boolean).join(" · ")}
              </summary>
              {showConditions && <small lang={lang} dir={direction}>{conditions}</small>}
              {english_text && <p lang="en" dir="ltr"><strong>English summary</strong> · {english_text}</p>}
              <blockquote dir="auto">{quote}</blockquote>
            </details>
          </div>
        );
      })}
      <small lang={lang} dir={direction}>{reminder}</small>
    </>
  );
}

export default function AnswerBlock({ result }) {
  if (!result) {
    return (
      <section className="answer-empty">
        <Sparkles size={22} />
        <p>Ask a Pakistani law question to start a grounded search.</p>
      </section>
    );
  }

  const lang = result.answer_language || "en";
  const answerContent =
    result.answer ||
    (result.sources.length
      ? "Sources retrieved. Answer generation was disabled."
      : "No relevant evidence found in the selected documents.");

  return (
    <section className="answer-block">
      <div className="answer-topline">
        <span>{result.mode}</span>
        <ConfidenceBadge value={result.confidence} />
      </div>
      <div className="answer-text">
        {result.citations?.length ? <CitedAnswer result={result} lang={lang} /> : (
          <div lang={lang} dir="auto">{formatAnswer(answerContent)}</div>
        )}
      </div>

      <div className="sources-list">
        {result.sources.length > 0 && <div className="section-label" lang={lang} dir="auto">{labels[lang][3]}</div>}
        {result.sources.map((source, index) => (
          <SourceCard
            key={source.chunk_id || `${source.source_doc}-${index}`}
            source={source}
            index={index}
          />
        ))}
      </div>
    </section>
  );
}
