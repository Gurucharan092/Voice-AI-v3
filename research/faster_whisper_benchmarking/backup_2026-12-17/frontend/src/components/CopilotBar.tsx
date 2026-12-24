import { AlertTriangle, Loader2, Send, Sparkles, TrendingDown, TrendingUp, X } from 'lucide-react';
import type { AcuityUpdate, AISuggestion } from '../types/conversation';

interface AcuityBannerProps {
  update: AcuityUpdate;
  onClose: () => void;
}

/** Non-intrusive banner shown when a voice turn changes NEWS2 or ESI (deterministic scorers). */
export function AcuityBanner({ update, onClose }: AcuityBannerProps) {
  const { previous, current, worsened } = update;
  const parts: string[] = [];
  if (previous.news2_total !== current.news2_total) parts.push(`NEWS2 ${previous.news2_total} → ${current.news2_total}`);
  if (previous.esi_level !== current.esi_level) parts.push(`ESI ${previous.esi_level} → ${current.esi_level}`);
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${
        worsened ? 'border-rose-500/70 bg-rose-500/15 text-rose-100' : 'border-amber-500/50 bg-amber-500/10 text-amber-100'
      }`}
    >
      {worsened ? <TrendingUp className="w-4 h-4 shrink-0" /> : <TrendingDown className="w-4 h-4 shrink-0" />}
      <span className="font-bold">{worsened ? 'Acuity worsened' : 'Acuity changed'}:</span>
      <span className="font-semibold">{parts.join(' · ')}</span>
      <span className="hidden sm:inline text-[10px] opacity-75">({current.news2_band}, deterministic NEWS2 / ESI)</span>
      <button type="button" onClick={onClose} aria-label="Dismiss acuity banner" className="ml-auto p-1 rounded hover:bg-white/10">
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}

interface CopilotBarProps {
  aiLabel: string;
  /** Already cut to the two highest-priority questions */
  suggestions: AISuggestion[];
  busyId: string | null;
  disabled?: boolean;
  acuityUpdate: AcuityUpdate | null;
  onCloseAcuity: () => void;
  onSend: (s: AISuggestion) => void;
}

/**
 * ER-only copilot dock: the two highest-priority questions to ask the paramedic. One click on a
 * question sends it (with its translation when the paramedic speaks Tamil or Hindi).
 */
export default function CopilotBar({
  aiLabel,
  suggestions,
  busyId,
  disabled = false,
  acuityUpdate,
  onCloseAcuity,
  onSend,
}: CopilotBarProps) {
  return (
    <div className="space-y-2">
      {acuityUpdate && <AcuityBanner update={acuityUpdate} onClose={onCloseAcuity} />}
      <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-violet-300">
        <Sparkles className="w-3.5 h-3.5" />
        <span>Suggested questions · tap to send</span>
        <span className="ml-auto normal-case tracking-normal font-semibold text-[10px] text-amber-300/90 flex items-center gap-1">
          <AlertTriangle className="w-3 h-3" />
          {aiLabel}
        </span>
      </div>
      {suggestions.length === 0 ? (
        <p className="text-xs text-slate-500">No suggested questions right now.</p>
      ) : (
        <ul className="grid grid-cols-1 sm:grid-cols-2 gap-2" aria-label="Suggested questions">
          {suggestions.map((s) => {
            const busy = busyId === s.id;
            const high = s.priority === 'high';
            return (
              <li key={s.id}>
                <button
                  type="button"
                  onClick={() => onSend(s)}
                  disabled={busy || disabled}
                  aria-label={`Send to paramedic: ${s.suggestion_text}`}
                  title={s.rationale || undefined}
                  className={`w-full h-full text-left rounded-xl border p-2.5 flex items-start gap-2 transition disabled:opacity-50 ${
                    high
                      ? 'border-rose-500/60 bg-rose-500/10 hover:bg-rose-500/20'
                      : 'border-sky-500/50 bg-sky-500/10 hover:bg-sky-500/20'
                  }`}
                >
                  <span className="min-w-0 flex-1">
                    {high && (
                      <span className="inline-block mb-1 text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-rose-500 text-white">
                        High priority
                      </span>
                    )}
                    <span className="block text-sm font-semibold leading-snug text-white">{s.suggestion_text}</span>
                    {s.translated_suggestion && (
                      <span className="block mt-1 text-[11px] text-slate-300 leading-snug">
                        Paramedic hears: {s.translated_suggestion}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 mt-0.5 w-8 h-8 rounded-lg bg-violet-600 grid place-items-center text-white" aria-hidden>
                    {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
