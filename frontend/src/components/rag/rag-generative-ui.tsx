"use client";

import * as React from "react";
import {
  AlertCircle,
  Calculator,
  CheckCircle2,
  Info,
  Sparkles,
} from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { RagUiWidget } from "@/lib/types";

function SpecCardsWidget({
  widget,
}: {
  widget: Extract<RagUiWidget, { type: "spec_cards" }>;
}) {
  const items = Array.isArray(widget.items) ? widget.items : [];
  if (items.length === 0) return null;

  return (
    <Card className="py-3.5 gap-3">
      <CardHeader className="px-4 pb-0">
        <CardTitle className="text-[13.5px] text-[#0F172A] flex items-center gap-2">
          <Sparkles className="size-3.5 text-[#3B3E95]" aria-hidden="true" />
          <span>{widget.title || "Parameter & Batas Operasi"}</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="px-4">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          {items.map((it, idx) => {
            const statusCls =
              it.status === "critical"
                ? "bg-[#FEE2E2] text-[#B91C1C] border-[#FCA5A5]"
                : it.status === "warning"
                  ? "bg-[#FEF3C7] text-[#B45309] border-[#FDE68A]"
                  : "bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]";
            const statusLabel =
              it.status === "critical"
                ? "Kritis"
                : it.status === "warning"
                  ? "Perhatian"
                  : "Normal";
            return (
              <div
                key={idx}
                className="rounded-[11px] border border-[#D8E1EC] bg-gradient-to-b from-[#FFFFFF] to-[#F5F8FC] p-3 shadow-[0_1px_2px_rgba(15,23,42,0.05),inset_0_1px_0_#FFFFFF]"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="text-[12px] font-medium text-[#64748B] leading-snug">
                    {it.label}
                  </span>
                  {it.status ? (
                    <Badge variant="outline" className={`text-[10.5px] px-2 py-0 ${statusCls}`}>
                      {statusLabel}
                    </Badge>
                  ) : null}
                </div>
                <div className="mt-1.5 flex items-baseline gap-1">
                  <span className="mono-num text-[19px] font-semibold text-[#0F172A] tracking-tight">
                    {it.value}
                  </span>
                  {it.unit ? (
                    <span className="text-[12px] text-[#64748B]">{it.unit}</span>
                  ) : null}
                </div>
                {it.note ? (
                  <p className="mt-1 text-[11.5px] text-[#475569] leading-snug">
                    {it.note}
                  </p>
                ) : null}
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function ComparisonTableWidget({
  widget,
}: {
  widget: Extract<RagUiWidget, { type: "comparison_table" }>;
}) {
  const cols = Array.isArray(widget.columns) ? widget.columns : [];
  const rows = Array.isArray(widget.rows) ? widget.rows : [];
  if (cols.length === 0 || rows.length === 0) return null;

  return (
    <Card className="py-0 gap-0 overflow-hidden">
      <CardHeader className="px-4 py-3 border-b border-[#E2E8F0] flex flex-row items-center justify-between gap-2">
        <CardTitle className="text-[13.5px] text-[#0F172A] flex items-center gap-2">
          <Sparkles className="size-3.5 text-[#3B3E95]" aria-hidden="true" />
          <span>{widget.title || "Perbandingan Parameter"}</span>
        </CardTitle>
        <Badge variant="secondary" className="text-[11px] tabular-nums">
          {rows.length} baris
        </Badge>
      </CardHeader>
      <Table>
        <TableHeader>
          <TableRow>
            {cols.map((c, idx) => (
              <TableHead key={idx} className="px-4 py-2.5 text-[12px]">
                {c}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row, rIdx) => (
            <TableRow key={rIdx}>
              {cols.map((_, cIdx) => (
                <TableCell
                  key={cIdx}
                  className={`px-4 py-2.5 text-[13px] ${
                    cIdx === 0 ? "font-semibold text-[#0F172A]" : "text-[#334155]"
                  }`}
                >
                  {row[cIdx] ?? "—"}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}

function ChecklistWidget({
  widget,
}: {
  widget: Extract<RagUiWidget, { type: "checklist" }>;
}) {
  const steps = Array.isArray(widget.steps) ? widget.steps : [];
  const [checked, setChecked] = React.useState<Record<number, boolean>>({});
  const baseId = React.useId();

  if (steps.length === 0) return null;

  const doneCount = steps.filter((_, idx) => Boolean(checked[idx])).length;
  const pct = Math.round((doneCount / steps.length) * 100);

  return (
    <Card className="py-3.5 gap-3">
      <CardHeader className="px-4 pb-0">
        <CardTitle className="text-[13.5px] text-[#0F172A] flex items-center gap-2">
          <CheckCircle2 className="size-4 text-[#3B3E95]" aria-hidden="true" />
          <span>{widget.title || "Checklist Prosedur"}</span>
        </CardTitle>
        <CardAction>
          <Badge variant="secondary" className="text-[11px] tabular-nums">
            {doneCount}/{steps.length} selesai
          </Badge>
        </CardAction>
      </CardHeader>
      <CardContent className="px-4 space-y-3">
        <Progress value={pct} aria-label="Progres checklist prosedur" />
        <div className="space-y-2">
          {steps.map((step, idx) => {
            const id = `${baseId}-step-${idx}`;
            const isDone = Boolean(checked[idx]);
            return (
              <div
                key={idx}
                className={`flex items-start gap-2.5 rounded-[10px] border p-2.5 transition-colors ${
                  isDone
                    ? "border-[#86EFAC] bg-[#F0FDF4]/70"
                    : "border-[#E2E8F0] bg-white"
                }`}
              >
                <Checkbox
                  id={id}
                  checked={isDone}
                  onCheckedChange={(v) =>
                    setChecked((prev) => ({ ...prev, [idx]: v === true }))
                  }
                  className="mt-0.5"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <Label
                      htmlFor={id}
                      className={`text-[13px] font-semibold cursor-pointer ${
                        isDone
                          ? "line-through text-[#64748B]"
                          : "text-[#0F172A]"
                      }`}
                    >
                      {step.title}
                    </Label>
                    {step.badge ? (
                      <Badge variant="outline" className="text-[10.5px] shrink-0">
                        {step.badge}
                      </Badge>
                    ) : null}
                  </div>
                  {step.detail ? (
                    <p className="mt-0.5 text-[12px] text-[#475569] leading-snug">
                      {step.detail}
                    </p>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function BarChartWidget({
  widget,
}: {
  widget: Extract<RagUiWidget, { type: "bar_chart" }>;
}) {
  const items = Array.isArray(widget.items) ? widget.items : [];
  if (items.length === 0) return null;

  const autoMax = Math.max(...items.map((i) => Number(i.max || i.value || 1)), 1);

  return (
    <Card className="py-3.5 gap-3">
      <CardHeader className="px-4 pb-0">
        <CardTitle className="text-[13.5px] text-[#0F172A] flex items-center gap-2">
          <Sparkles className="size-3.5 text-[#3B3E95]" aria-hidden="true" />
          <span>{widget.title || "Visualisasi Data"}</span>
        </CardTitle>
      </CardHeader>
      <CardContent className="px-4 space-y-2.5">
        {items.map((item, idx) => {
          const maxVal = Math.max(Number(item.max || autoMax), 1);
          const pct = Math.min(100, Math.max(4, Math.round((Number(item.value || 0) / maxVal) * 100)));
          return (
            <div key={idx} className="space-y-1">
              <div className="flex items-baseline justify-between gap-2 text-[12.5px]">
                <span className="font-medium text-[#0F172A] truncate">
                  {item.label}
                  {item.note ? (
                    <span className="font-normal text-[#64748B]"> · {item.note}</span>
                  ) : null}
                </span>
                <span className="mono-num font-semibold text-[#3B3E95] shrink-0">
                  {item.value}
                  {widget.unit ? ` ${widget.unit}` : ""}
                </span>
              </div>
              <Progress value={pct} aria-label={item.label} />
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

function CalculatorWidget({
  widget,
}: {
  widget: Extract<RagUiWidget, { type: "calculator" }>;
}) {
  const d = widget.defaults || {};
  const baseId = React.useId();

  // SMBS dosing state
  const [flow, setFlow] = React.useState<number>(Number(d.feed_flow_m3h ?? 8));
  const [cl2, setCl2] = React.useState<number>(Number(d.chlorine_ppm ?? 0.5));
  const [ratio, setRatio] = React.useState<number>(Number(d.ratio ?? 3.0));

  // Flux state
  const [prodFlow, setProdFlow] = React.useState<number>(Number(d.product_flow_m3h ?? 4));
  const [elements, setElements] = React.useState<number>(Number(d.elements ?? 4));
  const [areaM2, setAreaM2] = React.useState<number>(Number(d.area_m2 ?? 37.2));

  // CIP tank state
  const [pvQty, setPvQty] = React.useState<number>(Number(d.pv_qty ?? 2));
  const [elsPerPv, setElsPerPv] = React.useState<number>(Number(d.elements_per_pv ?? 4));
  const [lPerEl, setLPerEl] = React.useState<number>(Number(d.liters_per_element ?? 38));

  const renderBody = () => {
    if (widget.formula_type === "smbs_dosing") {
      const ppmSmbs = cl2 * ratio;
      const kgPerDay = (flow * ppmSmbs * 24) / 1000;
      const gPerHour = flow * ppmSmbs;
      return (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-flow`} className="text-[12px]">Feed Flow (m³/jam)</Label>
              <Input
                id={`${baseId}-flow`}
                type="number"
                step="0.5"
                min={0}
                value={flow}
                onChange={(e) => setFlow(Number(e.target.value || 0))}
                className="h-9 mono-num"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-cl2`} className="text-[12px]">Free Chlorine (ppm)</Label>
              <Input
                id={`${baseId}-cl2`}
                type="number"
                step="0.05"
                min={0}
                value={cl2}
                onChange={(e) => setCl2(Number(e.target.value || 0))}
                className="h-9 mono-num"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-ratio`} className="text-[12px]">Rasio SMBS (mg/mg)</Label>
              <Input
                id={`${baseId}-ratio`}
                type="number"
                step="0.1"
                min={1.34}
                value={ratio}
                onChange={(e) => setRatio(Number(e.target.value || 0))}
                className="h-9 mono-num"
              />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 rounded-[10px] border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] p-3">
            <div>
              <div className="text-[11px] text-[#475569]">Dosis SMBS</div>
              <div className="mono-num text-[16px] font-semibold text-[#3B3E95]">
                {ppmSmbs.toFixed(2)} ppm
              </div>
            </div>
            <div>
              <div className="text-[11px] text-[#475569]">Kebutuhan / Jam</div>
              <div className="mono-num text-[16px] font-semibold text-[#0F172A]">
                {gPerHour.toFixed(1)} g/jam
              </div>
            </div>
            <div>
              <div className="text-[11px] text-[#475569]">Kebutuhan / Hari</div>
              <div className="mono-num text-[16px] font-semibold text-[#15803D]">
                {kgPerDay.toFixed(3)} kg/hari
              </div>
            </div>
          </div>
        </div>
      );
    }

    if (widget.formula_type === "cip_tank") {
      const totalEls = Math.max(1, pvQty * elsPerPv);
      const volumeL = Math.round(totalEls * lPerEl * 1.15);
      return (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-pv`} className="text-[12px]">Jumlah Vessel (PV)</Label>
              <Input
                id={`${baseId}-pv`}
                type="number"
                min={1}
                value={pvQty}
                onChange={(e) => setPvQty(Number(e.target.value || 1))}
                className="h-9 mono-num"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-epv`} className="text-[12px]">Elemen / Vessel</Label>
              <Input
                id={`${baseId}-epv`}
                type="number"
                min={1}
                value={elsPerPv}
                onChange={(e) => setElsPerPv(Number(e.target.value || 1))}
                className="h-9 mono-num"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor={`${baseId}-lpe`} className="text-[12px]">Volume / Elemen (L)</Label>
              <Input
                id={`${baseId}-lpe`}
                type="number"
                min={5}
                value={lPerEl}
                onChange={(e) => setLPerEl(Number(e.target.value || 10))}
                className="h-9 mono-num"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2 rounded-[10px] border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] p-3">
            <div>
              <div className="text-[11px] text-[#475569]">Total Elemen</div>
              <div className="mono-num text-[16px] font-semibold text-[#0F172A]">
                {totalEls} elemen
              </div>
            </div>
            <div>
              <div className="text-[11px] text-[#475569]">Rekomendasi Tangki CIP (+15% pipa)</div>
              <div className="mono-num text-[16px] font-semibold text-[#3B3E95]">
                {volumeL.toLocaleString("id-ID")} Liter
              </div>
            </div>
          </div>
        </div>
      );
    }

    // Default: flux_lmh / recovery_pct
    const totalArea = Math.max(0.1, elements * areaM2);
    const fluxLmh = (prodFlow * 1000) / totalArea;
    const isHighFlux = fluxLmh > 27;
    return (
      <div className="space-y-3">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div className="space-y-1">
            <Label htmlFor={`${baseId}-pf`} className="text-[12px]">Permeate Flow (m³/jam)</Label>
            <Input
              id={`${baseId}-pf`}
              type="number"
              step="0.5"
              min={0.1}
              value={prodFlow}
              onChange={(e) => setProdFlow(Number(e.target.value || 0.1))}
              className="h-9 mono-num"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`${baseId}-els`} className="text-[12px]">Jumlah Elemen</Label>
            <Input
              id={`${baseId}-els`}
              type="number"
              min={1}
              value={elements}
              onChange={(e) => setElements(Number(e.target.value || 1))}
              className="h-9 mono-num"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor={`${baseId}-area`} className="text-[12px]">Luas Aktif (m²/el)</Label>
            <Input
              id={`${baseId}-area`}
              type="number"
              step="0.1"
              min={1}
              value={areaM2}
              onChange={(e) => setAreaM2(Number(e.target.value || 1))}
              className="h-9 mono-num"
            />
          </div>
        </div>
        <div className="grid grid-cols-2 gap-2 rounded-[10px] border border-[#C7D2FE] bg-gradient-to-b from-[#F5F7FF] to-[#EEF2FF] p-3">
          <div>
            <div className="text-[11px] text-[#475569]">Total Luas Membran</div>
            <div className="mono-num text-[16px] font-semibold text-[#0F172A]">
              {totalArea.toFixed(1)} m²
            </div>
          </div>
          <div>
            <div className="text-[11px] text-[#475569]">Average Design Flux</div>
            <div
              className={`mono-num text-[16px] font-semibold ${
                isHighFlux ? "text-[#B45309]" : "text-[#15803D]"
              }`}
            >
              {fluxLmh.toFixed(1)} LMH
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <Card className="py-3.5 gap-3">
      <CardHeader className="px-4 pb-0">
        <CardTitle className="text-[13.5px] text-[#0F172A] flex items-center gap-2">
          <Calculator className="size-4 text-[#3B3E95]" aria-hidden="true" />
          <span>{widget.title || "Kalkulator Interaktif RO"}</span>
        </CardTitle>
        {widget.formula_label ? (
          <CardDescription className="text-[12px] mono-num mt-0.5">
            {widget.formula_label}
          </CardDescription>
        ) : null}
      </CardHeader>
      <div className="px-4">
        <Separator />
      </div>
      <CardContent className="px-4 space-y-2">
        {renderBody()}
        {widget.note ? (
          <p className="text-[11.5px] text-[#64748B] leading-snug">{widget.note}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function RagGenerativeWidgets({
  widgets,
}: {
  widgets?: RagUiWidget[];
}) {
  if (!widgets || widgets.length === 0) return null;

  return (
    <div className="space-y-3 max-w-[72ch]" aria-label="Visualisasi interaktif RAG">
      {widgets.map((widget, idx) => {
        if (widget.type === "spec_cards") {
          return <SpecCardsWidget key={idx} widget={widget} />;
        }
        if (widget.type === "comparison_table") {
          return <ComparisonTableWidget key={idx} widget={widget} />;
        }
        if (widget.type === "checklist") {
          return <ChecklistWidget key={idx} widget={widget} />;
        }
        if (widget.type === "bar_chart") {
          return <BarChartWidget key={idx} widget={widget} />;
        }
        if (widget.type === "calculator") {
          return <CalculatorWidget key={idx} widget={widget} />;
        }
        if (widget.type === "callout") {
          return (
            <Alert
              key={idx}
              variant={widget.variant === "danger" ? "destructive" : "default"}
              className={
                widget.variant === "warning"
                  ? "border-[#FDE68A] bg-gradient-to-b from-[#FFFDF4] to-[#FEF3C7]/70 text-[#92400E]"
                  : undefined
              }
            >
              {widget.variant === "danger" || widget.variant === "warning" ? (
                <AlertCircle className="size-4" aria-hidden="true" />
              ) : (
                <Info className="size-4 text-[#3B3E95]" aria-hidden="true" />
              )}
              <AlertTitle>{widget.title}</AlertTitle>
              <AlertDescription>{widget.body}</AlertDescription>
            </Alert>
          );
        }
        return null;
      })}
    </div>
  );
}
