"use client";

import * as React from "react";
import { RagSourceChunk } from "@/lib/types";

const FORM_CITATION_RE =
  /\[\s*Form\b(?:\s+No\.?)?\s*:?\s*([^,;\]]+?)(?:\s*[,;]\s*([^\]]*))?\s*\]/gi;
const PAGE_NUM_RE = /\b(?:Hal\.?|Halaman|Page|pp?\.?)\s*(\d+)\b/i;

/**
 * Format a RagSourceChunk into an IEEE-style bibliography entry.
 */
export function formatIeeeReference(src: RagSourceChunk, index: number): string {
  const rawTitle = (src.doc_title || src.form_no || "Dokumen Teknis").trim();
  const cleanTitle = rawTitle
    .replace(/\s*\(Form\s+No\.?[^)]+\)\s*$/i, "")
    .trim();
  const formNo = (src.form_no || src.doc_id || "").trim();
  const rev = (src.revision || "").trim();
  const section = (src.section || "").trim();
  const isDupont =
    /filmtec|dupont/i.test(rawTitle) || /^45-d/i.test(formNo);

  const parts: string[] = [];
  if (isDupont) {
    parts.push(`DuPont Water Solutions, "${cleanTitle},"`);
  } else {
    parts.push(`"${cleanTitle},"`);
  }

  if (formNo) {
    parts.push(isDupont ? `Form No. ${formNo}` : `Doc. ${formNo}`);
  }
  if (rev && rev.toLowerCase() !== "pds") {
    parts.push(rev);
  }
  if (section) {
    parts.push(`Sec. ${section}`);
  }
  if (Number.isFinite(src.page_num) && src.page_num > 0) {
    parts.push(`p. ${src.page_num}`);
  }

  const head = parts[0];
  const tail = parts.slice(1).join(", ");
  return tail ? `[${index}] ${head} ${tail}.` : `[${index}] ${head}.`;
}

/**
 * Normalize legacy `[Form ..., Hal. ...]` citations in cached/fallback text into IEEE `[n]` references.
 */
export function normalizeLegacyCitationsToIeee(
  text: string,
  sources: RagSourceChunk[]
): string {
  if (!text || !sources.length) return text;
  return text.replace(FORM_CITATION_RE, (full, formRaw, restRaw) => {
    const formKey = String(formRaw || "").trim().toLowerCase();
    const rest = String(restRaw || "");
    const pageMatch = PAGE_NUM_RE.exec(rest) || PAGE_NUM_RE.exec(formKey);
    const pageNum = pageMatch ? Number(pageMatch[1]) : null;
    const cleanForm = pageMatch
      ? formKey.replace(PAGE_NUM_RE, "").trim()
      : formKey;

    const idx = sources.findIndex((s) => {
      const sf = String(s.form_no || s.doc_id || "").trim().toLowerCase();
      if (sf !== cleanForm) return false;
      return pageNum === null || Number(s.page_num) === pageNum;
    });
    return idx >= 0 ? `[${idx + 1}]` : full;
  });
}

function renderInlineSegments(
  text: string,
  sources: RagSourceChunk[],
  onCitationClick?: (sourceIndex: number) => void,
  keyPrefix = "seg"
): React.ReactNode[] {
  // Tokenize inline **bold**, *italic*, `code`, and IEEE citations [1] or [1, 2]
  const tokenRe =
    /(\*\*[^*\n]+\*\*|`[^`\n]+`|\*[^*\n]+\*|(?<!\])\[(\d+(?:\s*,\s*\d+)*)\](?!\())/g;
  const out: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let seq = 0;

  while ((match = tokenRe.exec(text)) !== null) {
    if (match.index > lastIndex) {
      out.push(text.slice(lastIndex, match.index));
    }

    const token = match[0];
    const citeNumsRaw = match[2];
    seq += 1;
    const key = `${keyPrefix}-${seq}`;

    if (citeNumsRaw) {
      const nums = citeNumsRaw
        .split(",")
        .map((s) => Number(s.trim()))
        .filter((n) => Number.isInteger(n) && n >= 1 && n <= sources.length);
      if (nums.length > 0) {
        out.push(
          <span key={key} className="inline-flex items-baseline gap-0.5 ml-0.5">
            {nums.map((n, i) => {
              const src = sources[n - 1];
              const tip = src
                ? `Referensi [${n}]: ${src.section} (Form ${src.form_no}, p. ${src.page_num})`
                : `Referensi [${n}]`;
              return (
                <button
                  key={`${key}-${n}-${i}`}
                  type="button"
                  title={tip}
                  aria-label={tip}
                  onClick={() => onCitationClick?.(n)}
                  className="inline-flex items-center justify-center rounded px-1.5 py-0.5 text-[12px] font-semibold leading-none tabular-nums bg-[#EEF2FF] text-[#3B3E95] hover:bg-[#3B3E95] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED] transition-colors duration-150 align-baseline"
                >
                  [{n}]
                </button>
              );
            })}
          </span>
        );
      } else {
        out.push(token);
      }
    } else if (token.startsWith("**") && token.endsWith("**")) {
      out.push(
        <strong key={key} className="font-semibold text-[#0F172A]">
          {renderInlineSegments(
            token.slice(2, -2),
            sources,
            onCitationClick,
            `${key}-b`
          )}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      out.push(
        <code
          key={key}
          className="rounded bg-[#F1F5F9] px-1.5 py-0.5 text-[13px] font-mono text-[#0F172A]"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("*") && token.endsWith("*")) {
      out.push(
        <em key={key} className="italic">
          {renderInlineSegments(
            token.slice(1, -1),
            sources,
            onCitationClick,
            `${key}-i`
          )}
        </em>
      );
    } else {
      out.push(token);
    }

    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    out.push(text.slice(lastIndex));
  }
  return out;
}

function isTableSeparatorLine(line: string): boolean {
  const trimmed = line.trim();
  return (
    trimmed.startsWith("|") &&
    /^[\|\s:-]+$/.test(trimmed) &&
    trimmed.includes("-")
  );
}

function splitTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, "").replace(/\|$/, "");
  return trimmed.split("|").map((cell) => cell.trim());
}

/**
 * Lightweight, XSS-safe Markdown renderer for structured engineering answers
 * with interactive IEEE inline citations (`[1]`, `[2]`).
 */
export function RagMarkdownContent({
  content,
  sources,
  onCitationClick,
}: {
  content: string;
  sources: RagSourceChunk[];
  onCitationClick?: (sourceIndex: number) => void;
}) {
  const normalized = normalizeLegacyCitationsToIeee(content || "", sources);
  const lines = normalized.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith("```")) {
      const codeLines: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i += 1;
      }
      i += 1;
      blockKey += 1;
      blocks.push(
        <pre
          key={`code-${blockKey}`}
          className="overflow-x-auto rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-[13px] font-mono leading-relaxed text-[#0F172A]"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Markdown table
    if (
      trimmed.startsWith("|") &&
      i + 1 < lines.length &&
      isTableSeparatorLine(lines[i + 1])
    ) {
      const headers = splitTableRow(lines[i]);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blockKey += 1;
      blocks.push(
        <div
          key={`tbl-${blockKey}`}
          className="overflow-x-auto rounded-xl border border-[#E2E8F0] my-3"
        >
          <table className="w-full border-collapse text-left text-[13.5px] tabular-nums">
            <thead className="bg-[#F8FAFC] border-b border-[#E2E8F0]">
              <tr>
                {headers.map((h, idx) => (
                  <th
                    key={idx}
                    className="px-3.5 py-2.5 font-semibold text-[#0F172A]"
                  >
                    {renderInlineSegments(
                      h,
                      sources,
                      onCitationClick,
                      `th-${blockKey}-${idx}`
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0] bg-white">
              {rows.map((row, rIdx) => (
                <tr key={rIdx} className="hover:bg-[#F8FAFC]/70">
                  {headers.map((_, cIdx) => (
                    <td
                      key={cIdx}
                      className="px-3.5 py-2.5 text-[#334155] align-top"
                    >
                      {renderInlineSegments(
                        row[cIdx] || "",
                        sources,
                        onCitationClick,
                        `td-${blockKey}-${rIdx}-${cIdx}`
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Headings (#, ##, ###, ####)
    const headingMatch = /^(#{1,4})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const headingText = headingMatch[2].trim();
      blockKey += 1;
      const cls =
        level <= 2
          ? "text-[16px] font-semibold text-[#0F172A] pt-2 tracking-[-0.01em]"
          : "text-[15px] font-semibold text-[#0F172A] pt-1.5";
      blocks.push(
        <h3 key={`h-${blockKey}`} className={cls}>
          {renderInlineSegments(
            headingText,
            sources,
            onCitationClick,
            `h-${blockKey}`
          )}
        </h3>
      );
      i += 1;
      continue;
    }

    // Blockquote
    if (trimmed.startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i += 1;
      }
      blockKey += 1;
      blocks.push(
        <blockquote
          key={`q-${blockKey}`}
          className="border-l-2 border-[#CBD5E1] pl-3.5 text-[14px] leading-[1.65] text-[#475569] max-w-[65ch]"
        >
          {renderInlineSegments(
            quoteLines.join(" "),
            sources,
            onCitationClick,
            `q-${blockKey}`
          )}
        </blockquote>
      );
      continue;
    }

    // Unordered list
    if (/^[-*•]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, "").trim());
        i += 1;
        while (
          i < lines.length &&
          lines[i].trim() &&
          !/^\s*([-*•]|\d+\.)\s+/.test(lines[i]) &&
          !lines[i].trim().startsWith("#") &&
          !lines[i].trim().startsWith("|")
        ) {
          items[items.length - 1] += " " + lines[i].trim();
          i += 1;
        }
      }
      blockKey += 1;
      blocks.push(
        <ul
          key={`ul-${blockKey}`}
          className="list-disc pl-5 space-y-1.5 text-[14px] leading-[1.65] text-[#1E293B] max-w-[65ch]"
        >
          {items.map((item, idx) => (
            <li key={idx}>
              {renderInlineSegments(
                item,
                sources,
                onCitationClick,
                `ul-${blockKey}-${idx}`
              )}
            </li>
          ))}
        </ul>
      );
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, "").trim());
        i += 1;
        while (
          i < lines.length &&
          lines[i].trim() &&
          !/^\s*([-*•]|\d+\.)\s+/.test(lines[i]) &&
          !lines[i].trim().startsWith("#") &&
          !lines[i].trim().startsWith("|")
        ) {
          items[items.length - 1] += " " + lines[i].trim();
          i += 1;
        }
      }
      blockKey += 1;
      blocks.push(
        <ol
          key={`ol-${blockKey}`}
          className="list-decimal pl-5 space-y-1.5 text-[14px] leading-[1.65] text-[#1E293B] max-w-[65ch]"
        >
          {items.map((item, idx) => (
            <li key={idx}>
              {renderInlineSegments(
                item,
                sources,
                onCitationClick,
                `ol-${blockKey}-${idx}`
              )}
            </li>
          ))}
        </ol>
      );
      continue;
    }

    // Standard paragraph
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith("#") &&
      !lines[i].trim().startsWith(">") &&
      !lines[i].trim().startsWith("```") &&
      !lines[i].trim().startsWith("|") &&
      !/^\s*([-*•]|\d+\.)\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blockKey += 1;
    blocks.push(
      <p
        key={`p-${blockKey}`}
        className="text-[14px] leading-[1.7] text-[#1E293B] max-w-[65ch]"
      >
        {renderInlineSegments(
          paraLines.join(" "),
          sources,
          onCitationClick,
          `p-${blockKey}`
        )}
      </p>
    );
  }

  return <div className="space-y-3">{blocks}</div>;
}
