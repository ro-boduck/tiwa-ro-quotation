"use client";

import { Clock, ShieldCheck } from "lucide-react";
import { AuditLogEntry } from "@/lib/types";

interface Props {
  auditLogs: AuditLogEntry[];
}

const ACTION_META: Record<
  string,
  { label: string; toneClass: string }
> = {
  CREATE_PROJECT: {
    label: "Buat Proyek",
    toneClass:
      "border-[#86EFAC] bg-gradient-to-b from-[#F0FDF4] to-[#DCFCE7] text-[#15803D]",
  },
  UPDATE_PROJECT: {
    label: "Update Proyek",
    toneClass:
      "border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#E8EDFF] text-[#3B3E95]",
  },
  EXPORT_PROPOSAL_PDF: {
    label: "Ekspor PDF",
    toneClass:
      "border-[#BAE6FD] bg-gradient-to-b from-[#F0F9FF] to-[#E0F2FE] text-[#0369A1]",
  },
  EXPORT_PROPOSAL_DOCX: {
    label: "Ekspor Word",
    toneClass:
      "border-[#BAE6FD] bg-gradient-to-b from-[#F0F9FF] to-[#E0F2FE] text-[#0369A1]",
  },
  EXPORT_HPP_EXCEL: {
    label: "Ekspor Excel",
    toneClass:
      "border-[#A7F3D0] bg-gradient-to-b from-[#ECFDF5] to-[#D1FAE5] text-[#047857]",
  },
  COPILOT_MUTATE: {
    label: "Ubah BoM AI",
    toneClass:
      "border-[#DDD6FE] bg-gradient-to-b from-[#F5F3FF] to-[#EDE9FE] text-[#6D28D9]",
  },
  APPROVE_PROJECT: {
    label: "Approval Direktur",
    toneClass:
      "border-[#86EFAC] bg-gradient-to-b from-[#F0FDF4] to-[#DCFCE7] text-[#15803D]",
  },
};

const FIELD_LABELS: Record<string, string> = {
  field_notes_json: "Opsi Proposal & Lapangan",
  pricing_mode: "Mode Harga",
  markup_material: "Markup Material",
  markup_labor: "Markup Tenaga Kerja",
  include_ppn: "PPN 11%",
  active_modules_json: "Modul Proses",
  lab_params_json: "Data Uji Lab",
  projection_params_json: "Data WAVE",
  narrative_json: "Narasi Teknis",
};

function formatTimestampParts(iso: string): { date: string; time: string } {
  const normalized = (iso || "").replace("T", " ");
  return {
    date: normalized.slice(0, 10) || "-",
    time: normalized.slice(11, 19) || "",
  };
}

function buildDetailChips(detail: Record<string, unknown> | null | undefined): string[] {
  if (!detail || typeof detail !== "object") return ["—"];
  const chips: string[] = [];

  if (Array.isArray(detail.fields) && detail.fields.length > 0) {
    const mapped = detail.fields.map((f) => FIELD_LABELS[String(f)] || String(f));
    chips.push(`Diubah: ${mapped.join(", ")}`);
  }
  if (detail.file) {
    chips.push(`File: ${String(detail.file)}`);
  }
  if (detail.proposal_no) {
    chips.push(`No: ${String(detail.proposal_no)}`);
  }
  if (detail.system_type) {
    chips.push(`Sistem: ${String(detail.system_type)}`);
  }
  if (detail.capacity_m3_day != null) {
    chips.push(`Kapasitas: ${String(detail.capacity_m3_day)} m³/hari`);
  }
  if (detail.instruction) {
    chips.push(`Perintah: "${String(detail.instruction)}"`);
  }
  if (Array.isArray(detail.actions) && detail.actions.length > 0) {
    chips.push(`${detail.actions.length} aksi diterapkan`);
  }
  if (detail.status) {
    chips.push(`Status: ${String(detail.status)}`);
  }

  const handledKeys = new Set([
    "fields",
    "file",
    "proposal_no",
    "system_type",
    "capacity_m3_day",
    "instruction",
    "actions",
    "status",
  ]);
  for (const [k, v] of Object.entries(detail)) {
    if (handledKeys.has(k) || v === null || v === undefined || v === "") continue;
    const formatted = typeof v === "object" ? JSON.stringify(v) : String(v);
    chips.push(`${k}: ${formatted}`);
  }

  return chips.length > 0 ? chips : ["—"];
}

export function AuditTrailPanel({ auditLogs }: Props) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span
            aria-hidden="true"
            className="size-8 rounded-[9px] border border-[#D8E1EC] bg-gradient-to-b from-white to-[#F1F5F9] shadow-[inset_0_1px_0_#ffffff,0_1px_2px_rgba(15,23,42,0.06)] grid place-items-center text-[#3B3E95]"
          >
            <ShieldCheck className="w-4 h-4" strokeWidth={1.9} />
          </span>
          <div>
            <h3
              id="audit-log-heading"
              className="text-[14px] font-bold text-[#0F172A] leading-tight"
            >
              Jejak Audit &amp; Approval
            </h3>
            <p className="text-[12px] text-[#64748B]">
              Riwayat perubahan parameter, ekspor dokumen, dan persetujuan proyek
            </p>
          </div>
        </div>
        <span className="inline-flex items-center rounded-full border border-[#D4DCE7] bg-[#F1F5F9] px-2.5 py-1 text-[11.5px] font-semibold text-[#475569] tabular-nums shadow-[inset_0_1px_2px_rgba(15,23,42,0.08),0_1px_0_#ffffff]">
          {auditLogs.length} aktivitas
        </span>
      </div>

      {auditLogs.length === 0 ? (
        <div className="rounded-[12px] border border-dashed border-[#CBD5E1] bg-gradient-to-b from-[#FAFBFD] to-[#F1F5F9] p-5 text-center text-[13px] text-[#64748B] shadow-[inset_0_1px_0_rgba(255,255,255,0.85)]">
          Belum ada aktivitas tercatat untuk proyek ini.
        </div>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-labelledby="audit-log-heading"
          className="audit-table-wrap thin-scrollbar rounded-[12px] border border-[#D4DCE7] bg-[#F8FAFC] shadow-[inset_0_1.5px_3px_rgba(15,23,42,0.07),0_1px_0_#ffffff] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#4F6BED]"
        >
          <table className="audit-table w-full text-[12.5px] text-left">
            <thead>
              <tr>
                <th scope="col" className="py-2.5 px-3.5 font-semibold text-[#475569]">
                  Waktu
                </th>
                <th scope="col" className="py-2.5 px-3.5 font-semibold text-[#475569]">
                  Aktor
                </th>
                <th scope="col" className="py-2.5 px-3.5 font-semibold text-[#475569]">
                  Aksi
                </th>
                <th scope="col" className="py-2.5 px-3.5 font-semibold text-[#475569]">
                  Detail Perubahan
                </th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log, idx) => {
                const { date, time } = formatTimestampParts(log.created_at);
                const meta = ACTION_META[log.action] || {
                  label: log.action,
                  toneClass:
                    "border-[#CBD5E1] bg-gradient-to-b from-white to-[#F1F5F9] text-[#334155]",
                };
                const chips = buildDetailChips(log.detail_json);

                return (
                  <tr
                    key={log.id}
                    className={
                      idx % 2 === 0
                        ? "bg-white hover:bg-[#F8FAFF]"
                        : "bg-[#FAFBFD] hover:bg-[#F5F7FF]"
                    }
                  >
                    <th scope="row" className="py-2.5 px-3.5 font-normal align-top whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5 text-[12px] text-[#0F172A] mono-num">
                        <Clock
                          className="w-3.5 h-3.5 text-[#94A3B8] shrink-0"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                        <span className="font-semibold">{date}</span>
                        {time ? (
                          <span className="text-[#64748B]">{time}</span>
                        ) : null}
                      </div>
                    </th>
                    <td className="py-2.5 px-3.5 align-top whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <span className="font-semibold text-[#0F172A]">
                          {log.actor_username}
                        </span>
                        <span className="rounded-[6px] border border-[#DCE3EE] bg-[#F1F5F9] px-1.5 py-0.5 text-[10.5px] font-semibold uppercase tracking-[0.02em] text-[#475569] shadow-[inset_0_1px_0_#ffffff]">
                          {log.actor_role}
                        </span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3.5 align-top whitespace-nowrap">
                      <span
                        title={log.action}
                        className={`inline-flex items-center rounded-[8px] border px-2.5 py-1 text-[11.5px] font-semibold shadow-[inset_0_1px_0_rgba(255,255,255,0.85),0_1px_2px_rgba(15,23,42,0.06)] ${meta.toneClass}`}
                      >
                        {meta.label}
                      </span>
                    </td>
                    <td className="py-2.5 px-3.5 align-top">
                      <div className="flex flex-wrap gap-1.5">
                        {chips.map((chip, cIdx) => (
                          <span
                            key={cIdx}
                            className="inline-flex items-center rounded-[7px] border border-[#E2E8F0] bg-gradient-to-b from-white to-[#F8FAFC] px-2 py-0.5 text-[11.5px] text-[#334155] shadow-[inset_0_1px_0_#ffffff,0_1px_1px_rgba(15,23,42,0.04)] [overflow-wrap:anywhere]"
                          >
                            {chip}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
