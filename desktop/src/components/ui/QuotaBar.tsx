/**
 * [INPUT]
 * - domain/quota::Tone (POS: 额度读取与自动选号)
 * [OUTPUT]
 * - QuotaBar: 额度条
 * [POS] 额度条。按剩余百分比与状态着色的额度条。
 */

import type { Tone } from '../../domain/quota';

interface QuotaBarProps {
  pct: number | null;
  tone: Tone;
  label: string;
}

export function QuotaBar({ pct, tone, label }: QuotaBarProps) {
  return (
    <div
      className={`quota-bar tone-${tone}`}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct ?? undefined}
    >
      <div className="quota-bar__fill" style={{ width: `${String(pct ?? 0)}%` }} />
    </div>
  );
}
