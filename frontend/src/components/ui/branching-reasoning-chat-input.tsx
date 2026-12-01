"use client";

import * as React from "react";
import { ArrowUp, Check, ChevronDown, GitFork, Square } from "lucide-react";

export type BranchingReasoningStatus =
  | "idle"
  | "branching"
  | "choosing"
  | "answering"
  | "done";

export type ReasoningBranch = {
  id: string;
  title: string;
  note: string;
  meta?: string;
  score?: number;
  chosen?: boolean;
};

export type BranchingReasoningChatInputProps = {
  ref?: React.ComponentProps<"div">["ref"];
  status?: BranchingReasoningStatus;
  branches?: ReasoningBranch[];
  prompt?: string;
  answer?: string;
  value?: string;
  defaultValue?: string;
  onValueChange?: (value: string) => void;
  onSubmit?: (value: string) => void;
  onStop?: () => void;
  expanded?: boolean;
  defaultExpanded?: boolean;
  onExpandedChange?: (expanded: boolean) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  composerHint?: string;
  branchPrefix?: string;
  selectedLabel?: string;
};

type CardPosition = {
  left: number;
  top: number;
  width: number;
  height: number;
  angle: number;
  opacity: number;
};

const EMPTY_BRANCHES: ReasoningBranch[] = [];
const MOVE_MS = 520;
const EASING = "cubic-bezier(0.22, 1, 0.36, 1)";

function boundedScore(score?: number) {
  return typeof score === "number" && Number.isFinite(score)
    ? Math.min(100, Math.max(0, score))
    : undefined;
}

/**
 * Present host-provided RAG retrieval branches, relevance scores, and grounded response
 * styled with TiWA BIOWATER™ design tokens.
 */
export function BranchingReasoningChatInput({
  ref,
  status = "idle",
  branches = EMPTY_BRANCHES,
  prompt = "",
  answer = "",
  value,
  defaultValue = "",
  onValueChange,
  onSubmit,
  onStop,
  expanded,
  defaultExpanded = false,
  onExpandedChange,
  placeholder = "Contoh: batas klorin bebas, dosis SMBS, prosedur CIP",
  disabled = false,
  className = "",
  emptyTitle = "Cari batas desain dan spesifikasi FilmTec™",
  emptyDescription = "",
  composerHint = "",
  branchPrefix = "Rujukan",
  selectedLabel = "Rujukan utama",
}: BranchingReasoningChatInputProps) {
  const [draft, setDraft] = React.useState(defaultValue);
  const [localExpanded, setLocalExpanded] = React.useState(defaultExpanded);
  const [reduced, setReduced] = React.useState(true);
  const deck = React.useRef<HTMLDivElement | null>(null);
  const shimmer = React.useRef<HTMLSpanElement | null>(null);
  const positions = React.useRef<Record<string, CardPosition>>({});
  const animations = React.useRef<Animation[]>([]);
  const deckId = React.useId();
  const inputId = React.useId();

  const inputValue = value ?? draft;
  const busy =
    status === "branching" || status === "choosing" || status === "answering";
  const isExpanded = expanded ?? localExpanded;
  const chosen = branches.find((branch) => branch.chosen);
  const open = status === "branching" || !chosen || isExpanded;
  const otherCount = Math.max(0, branches.length - 1);
  const showBranches = status !== "idle" && branches.length > 0;

  const heading =
    chosen && status !== "branching"
      ? `Terpilih: ${chosen.title}`
      : status === "done"
        ? "Kutipan manual yang ditinjau"
        : branches.length > 0
          ? `Membandingkan ${branches.length} kutipan manual`
          : "Mencari di manual FilmTec™...";

  const layoutKey = `${showBranches}:${open}:${chosen?.id ?? ""}:${branches
    .map((branch) => branch.id)
    .join("|")}`;

  const announcement =
    status === "idle"
      ? "Siap menerima pertanyaan teknis."
      : status === "done"
        ? `Jawaban selesai. ${answer}`
        : status === "answering"
          ? `${chosen ? `Terpilih: ${chosen.title}. ` : ""}Menyusun jawaban terverifikasi.`
          : heading;

  React.useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  React.useEffect(() => {
    if (status === "idle" || status === "branching") setLocalExpanded(false);
  }, [status, prompt]);

  // FLIP: measure final card geometry, invert to previous geometry, then animate on compositor.
  React.useLayoutEffect(() => {
    animations.current.forEach((animation) => animation.cancel());
    animations.current = [];
    const next: Record<string, CardPosition> = {};
    deck.current?.querySelectorAll("[data-branch]").forEach((element, index) => {
      const node = element as HTMLElement;
      const id = node.dataset.branch!;
      const to: CardPosition = {
        left: node.offsetLeft,
        top: node.offsetTop,
        width: node.offsetWidth,
        height: node.offsetHeight,
        angle: Number(node.dataset.angle),
        opacity: Number(node.style.opacity),
      };
      next[id] = to;
      const from = positions.current[id];
      if (
        reduced ||
        typeof node.animate !== "function" ||
        !to.width ||
        !to.height
      ) {
        return;
      }
      const start = from
        ? {
            transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) rotate(${from.angle}deg) scale(${from.width / to.width}, ${from.height / to.height})`,
            opacity: from.opacity,
          }
        : {
            transform: `translate(${(deck.current!.clientWidth - to.width) / 2 - to.left}px, 22px) rotate(0deg) scale(0.86)`,
            opacity: 0,
          };
      animations.current.push(
        node.animate(
          [
            start,
            {
              transform: `translate(0px, 0px) rotate(${to.angle}deg) scale(1)`,
              opacity: to.opacity,
            },
          ],
          {
            duration: MOVE_MS,
            delay: from ? 0 : index * 35,
            easing: EASING,
            fill: "backwards",
          }
        )
      );
    });
    positions.current = next;
    return () => animations.current.forEach((animation) => animation.cancel());
  }, [layoutKey, reduced]);

  React.useEffect(() => {
    if (status !== "branching" || reduced || !shimmer.current) return;
    const animation = shimmer.current.animate(
      [{ backgroundPosition: "100% 0" }, { backgroundPosition: "0% 0" }],
      { duration: 1600, iterations: Infinity, easing: "linear" }
    );
    return () => animation.cancel();
  }, [status, reduced]);

  function changeValue(next: string) {
    if (value === undefined) setDraft(next);
    onValueChange?.(next);
  }

  function submit() {
    const message = inputValue.trim();
    if (!message || busy || disabled || !onSubmit) return;
    changeValue("");
    onSubmit(message);
  }

  return (
    <div
      ref={ref}
      data-slot="branching-reasoning-chat-input"
      data-state={status}
      data-reduced={reduced}
      className={`flex h-full min-h-0 w-full flex-col rounded-[22px] border border-[#E2E8F0] bg-[#FFFFFF] p-4 text-[#0F172A] shadow-xl shadow-[#3B3E95]/5 ${className}`}
    >
      <div
        data-transcript
        role="region"
        aria-label="Percakapan Asisten Teknis RAG"
        tabIndex={0}
        className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden rounded-xl px-1 outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED]"
      >
        {status === "idle" ? (
          <div
            data-empty
            className="flex h-full min-h-40 flex-col items-center justify-center pb-6 text-center"
          >
            <svg
              viewBox="0 0 176 70"
              className="mb-5 h-[70px] w-44 text-[#94A3B8]"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M88 6V22M28 57V42Q28 32 38 32H138Q148 32 148 42V57M88 32V57"
                stroke="currentColor"
                strokeWidth="1.5"
              />
              {[28, 88, 148].map((x) => (
                <circle
                  key={x}
                  cx={x}
                  cy="60"
                  r="5"
                  className="fill-[#FFFFFF] stroke-[#CBD5E1]"
                  strokeWidth="2"
                />
              ))}
              <circle cx="88" cy="7" r="6" className="fill-[#3B3E95]" />
            </svg>
            <p className="text-lg font-semibold tracking-tight text-[#0F172A]">
              {emptyTitle}
            </p>
            {emptyDescription && (
              <p className="mt-2 max-w-80 text-xs leading-5 text-[#64748B]">
                {emptyDescription}
              </p>
            )}
          </div>
        ) : (
          <>
            {prompt && (
              <p
                data-question
                className="mb-3 ml-auto w-fit max-w-[95%] rounded-2xl rounded-br-md border border-[#C7D2FE]/60 bg-[#EEF2FF] px-3.5 py-2 text-xs font-medium leading-5 text-[#1E293B] [overflow-wrap:anywhere]"
              >
                {prompt}
              </p>
            )}
            <div data-assistant>
              <div className="flex min-h-5 items-center gap-2 text-xs">
                {chosen && status !== "branching" ? (
                  <Check
                    className="size-3.5 shrink-0 text-[#3B3E95]"
                    aria-hidden="true"
                  />
                ) : (
                  <GitFork
                    className="size-3.5 shrink-0 text-[#64748B]"
                    aria-hidden="true"
                  />
                )}
                <span
                  ref={shimmer}
                  data-branch-heading
                  className={`font-medium [overflow-wrap:anywhere] ${
                    status === "branching" && !reduced
                      ? "bg-[linear-gradient(100deg,#64748B_25%,#0F172A_50%,#64748B_75%)] bg-[length:240%_100%] bg-clip-text text-transparent"
                      : "text-[#475569]"
                  }`}
                >
                  {heading}
                </span>
              </div>

              <div
                ref={deck}
                id={deckId}
                data-branch-deck
                data-open={open}
                role="group"
                aria-label="Jalur rujukan manual"
                className="relative mx-1"
                style={{
                  height: showBranches
                    ? open
                      ? 180 + Math.floor((branches.length - 1) / 3) * 158
                      : 104
                    : 24,
                }}
              >
                {showBranches &&
                  branches.map((branch, index) => {
                    const selected = branch.id === chosen?.id;
                    const folded = !open && !selected;
                    const count = branches.length;
                    const column = index % 3;
                    const row = Math.floor(index / 3);
                    const visibleColumns = Math.min(count, 3);
                    const angle = open
                      ? (column - (visibleColumns - 1) / 2) * 4
                      : 0;
                    const score = boundedScore(branch.score);
                    const highlighted = selected && status !== "branching";

                    return (
                      <div
                        key={branch.id}
                        data-branch={branch.id}
                        data-selected={selected}
                        data-angle={angle}
                        aria-hidden={folded || undefined}
                        inert={folded || undefined}
                        className={`absolute flex flex-col overflow-hidden rounded-xl border p-2.5 shadow-md shadow-[#3B3E95]/5 ${
                          highlighted
                            ? "border-[#3B3E95] bg-[#3B3E95] text-white shadow-[#3B3E95]/15"
                            : "border-[#E2E8F0] bg-[#FFFFFF] text-[#0F172A]"
                        }`}
                        style={{
                          left: open
                            ? `${2 + column * (96 / visibleColumns)}%`
                            : "8%",
                          top: open
                            ? 20 + Math.abs(angle) * 1.2 + row * 158
                            : 8,
                          width: open ? `${96 / visibleColumns - 2}%` : "84%",
                          height: open ? 144 : 88,
                          transform: `rotate(${angle}deg)`,
                          transformOrigin: "top left",
                          opacity: folded ? 0 : 1,
                          zIndex: selected ? 4 : index + 1,
                          pointerEvents: folded ? "none" : "auto",
                        }}
                      >
                        <div
                          className={`mb-1.5 flex items-center justify-between text-[9px] font-medium uppercase tracking-[0.12em] ${
                            highlighted ? "text-[#EEF2FF]/80" : "text-[#64748B]"
                          }`}
                        >
                          <span className="truncate">
                            {highlighted
                              ? branch.meta || selectedLabel
                              : branch.meta || `${branchPrefix} ${index + 1}`}
                          </span>
                          {highlighted && (
                            <Check className="size-3 shrink-0" aria-hidden="true" />
                          )}
                        </div>
                        <p
                          className={`font-medium leading-[1.3] [overflow-wrap:anywhere] ${
                            open
                              ? "line-clamp-2 text-[11.5px] sm:text-[12px]"
                              : "line-clamp-1 text-[13px]"
                          }`}
                        >
                          {branch.title}
                        </p>
                        {open && (
                          <p
                            className={`mt-1.5 line-clamp-2 text-[10px] leading-[1.4] [overflow-wrap:anywhere] ${
                              highlighted
                                ? "text-[#EEF2FF]/85"
                                : "text-[#475569]"
                            }`}
                          >
                            {branch.note}
                          </p>
                        )}
                        <div className="mt-auto flex items-center gap-2 pt-2">
                          <div
                            role="progressbar"
                            aria-label={`Skor relevansi ${branch.title}`}
                            aria-valuemin={0}
                            aria-valuemax={100}
                            aria-valuenow={score}
                            className={`h-1 flex-1 overflow-hidden rounded-full ${
                              highlighted ? "bg-white/25" : "bg-[#F1F5F9]"
                            }`}
                          >
                            <div
                              data-score-fill
                              className={`h-full rounded-full ${
                                highlighted ? "bg-white" : "bg-[#4F6BED]"
                              }`}
                              style={{
                                width: `${score ?? 0}%`,
                                transition: reduced
                                  ? "none"
                                  : "width 180ms linear",
                              }}
                            />
                          </div>
                          <span
                            data-score-label
                            className="w-6 text-right font-mono text-[10px] tabular-nums"
                          >
                            {score === undefined ? "—" : Math.round(score)}
                          </span>
                        </div>
                      </div>
                    );
                  })}
              </div>

              {chosen && status !== "branching" && otherCount > 0 && (
                <button
                  type="button"
                  data-approaches-toggle
                  aria-expanded={isExpanded}
                  aria-controls={deckId}
                  disabled={disabled}
                  onClick={() => {
                    if (expanded === undefined) setLocalExpanded(!isExpanded);
                    onExpandedChange?.(!isExpanded);
                  }}
                  className="flex min-h-6 items-center gap-1.5 rounded-md px-1 text-[11px] font-medium text-[#475569] outline-none hover:text-[#0F172A] focus-visible:ring-2 focus-visible:ring-[#4F6BED] disabled:opacity-40"
                >
                  <ChevronDown
                    className={`size-3 transition-transform motion-reduce:transition-none ${
                      isExpanded ? "rotate-180" : ""
                    }`}
                    aria-hidden="true"
                  />
                  {isExpanded
                    ? `Sembunyikan ${otherCount} rujukan lainnya`
                    : `Lihat ${otherCount} rujukan lainnya`}
                </button>
              )}

              {(status === "answering" || status === "done") && (
                <div
                  data-answer
                  role="region"
                  aria-label="Jawaban terverifikasi"
                  aria-live="off"
                  className="mt-2.5 whitespace-pre-wrap rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 text-[13px] leading-[1.6] text-[#0F172A] [overflow-wrap:anywhere]"
                >
                  {answer}
                  {status === "answering" && (
                    <span
                      data-stream-cursor
                      aria-hidden="true"
                      className="ml-1 inline-block h-3 w-1 translate-y-0.5 rounded-full bg-[#3B3E95] motion-safe:animate-pulse"
                    />
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>

      <form
        data-composer
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
        className="mt-3 shrink-0 rounded-2xl border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 transition-colors focus-within:border-[#4F6BED] focus-within:bg-[#FFFFFF] focus-within:ring-[3px] focus-within:ring-[#EEF2FF]"
      >
        <label htmlFor={inputId} className="sr-only">
          Pertanyaan teknis DuPont FilmTec
        </label>
        <textarea
          id={inputId}
          value={inputValue}
          placeholder={placeholder}
          disabled={disabled}
          rows={1}
          onChange={(event) => changeValue(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing &&
              event.keyCode !== 229
            ) {
              event.preventDefault();
              submit();
            }
          }}
          className="block h-9 w-full resize-none rounded-lg border-0 bg-transparent px-1.5 py-1.5 text-[13px] leading-5 text-[#0F172A] outline-none placeholder:text-[#94A3B8] focus-visible:shadow-none focus-visible:[box-shadow:none] disabled:opacity-40"
        />
        <div
          className={`flex items-center gap-3 pt-1 ${
            composerHint ? "justify-between" : "justify-end"
          }`}
        >
          {composerHint && (
            <span className="pl-1.5 text-[10.5px] text-[#64748B]">
              {composerHint}
            </span>
          )}
          <button
            type={busy ? "button" : "submit"}
            aria-label={busy ? "Hentikan pencarian" : "Kirim pertanyaan"}
            data-action={busy ? "stop" : "send"}
            disabled={
              disabled || (busy ? !onStop : !inputValue.trim() || !onSubmit)
            }
            onClick={
              busy
                ? (event) => {
                    event.preventDefault();
                    onStop?.();
                  }
                : undefined
            }
            className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-[#3B3E95] text-white outline-none transition-colors hover:bg-[#2B2E73] focus-visible:ring-2 focus-visible:ring-[#4F6BED] focus-visible:ring-offset-2 focus-visible:ring-offset-[#F8FAFC] disabled:opacity-35"
          >
            {busy ? (
              <Square className="size-3 fill-current" aria-hidden="true" />
            ) : (
              <ArrowUp className="size-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </form>
      <p
        role="status"
        aria-live="polite"
        aria-atomic="true"
        data-announcement
        className="sr-only"
      >
        {announcement}
      </p>
    </div>
  );
}

export default BranchingReasoningChatInput;
