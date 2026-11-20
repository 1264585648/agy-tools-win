import type { KeyboardEvent, ReactNode } from 'react';
import { HEALTH_TEXT, autoPick, healthOf, remaining, selectable, toneOf } from '../../domain/quota';
import { localPart } from '../../domain/format';
import { hasGemini4 } from '../../domain/gemini4';
import { AUTO } from '../../domain/types';
import type { Account, Family } from '../../domain/types';
import { Avatar } from '../ui/Avatar';
import { Gemini4Badge } from '../ui/Gemini4Badge';
import { Icon } from '../ui/Icon';
import { QuotaBar } from '../ui/QuotaBar';

interface AccountChoiceProps {
  accounts: Account[];
  value: string;
  onChange: (value: string) => void;
  family: Family | null;
  now: number;
}

interface Option {
  value: string;
  enabled: boolean;
}

const STEP_OF_KEY: Record<string, 1 | -1 | undefined> = {
  ArrowDown: 1,
  ArrowRight: 1,
  ArrowUp: -1,
  ArrowLeft: -1,
};

const wrap = (index: number, length: number): number => ((index % length) + length) % length;

function Radio({
  value,
  checked,
  enabled,
  onSelect,
  children,
}: {
  value: string;
  checked: boolean;
  enabled: boolean;
  onSelect: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      role="radio"
      data-value={value}
      aria-checked={checked}
      disabled={!enabled}
      tabIndex={checked ? 0 : -1}
      className={`choice${checked ? ' is-selected' : ''}`}
      onClick={onSelect}
    >
      <span className="choice__radio" aria-hidden="true" />
      {children}
    </button>
  );
}

export function AccountChoice({ accounts, value, onChange, family, now }: AccountChoiceProps) {
  const pick = autoPick(accounts, family, now);
  const options: Option[] = [
    { value: AUTO, enabled: pick !== null },
    ...accounts.map((account) => ({ value: account.email, enabled: selectable(account) })),
  ];

  const move = (event: KeyboardEvent<HTMLDivElement>) => {
    const step = STEP_OF_KEY[event.key];
    if (step === undefined) return;
    event.preventDefault();
    const index = options.findIndex((option) => option.value === value);
    for (let offset = 1; offset <= options.length; offset++) {
      const next = options[wrap(index + step * offset, options.length)];
      if (next?.enabled) {
        onChange(next.value);
        event.currentTarget.querySelector<HTMLElement>(`[data-value="${CSS.escape(next.value)}"]`)?.focus();
        return;
      }
    }
  };

  return (
    <div className="choices" role="radiogroup" aria-label="使用哪个账号" onKeyDown={move}>
      <Radio
        value={AUTO}
        checked={value === AUTO}
        enabled={pick !== null}
        onSelect={() => {
          onChange(AUTO);
        }}
      >
        <span className="choice__icon">
          <Icon name="rotate" size={15} />
        </span>
        <span className="choice__text">
          <span className="choice__title">自动轮换</span>
          <span className="choice__sub">
            {pick === null
              ? '没有参与轮换的账号，请先在账号管理里开启'
              : `从 ${localPart(pick.email)} 开始，额度用完自动换下一个`}
          </span>
        </span>
      </Radio>
      {accounts.map((account) => {
        const health = healthOf(account);
        const pct = remaining(account.quota, family, now);
        const tone = toneOf(pct);
        const usable = health === 'ok' || health === 'unreachable' || health === 'pending';
        return (
          <Radio
            key={account.email}
            value={account.email}
            checked={value === account.email}
            enabled={selectable(account)}
            onSelect={() => {
              onChange(account.email);
            }}
          >
            <Avatar email={account.email} size={26} />
            <span className="choice__text">
              <span className="choice__head">
                <span className="choice__title">{account.email}</span>
                <Gemini4Badge support={hasGemini4(account)} />
              </span>
              {health === 'ok' || health === 'unreachable' ? (
                <span className="choice__quota">
                  <QuotaBar pct={pct} tone={tone} label={`${account.email} 的额度`} />
                  <span className={`tone-${tone}`}>{pct === null ? '—' : `${String(pct)}%`}</span>
                </span>
              ) : (
                !usable && <span className="choice__sub choice__sub--warn">{HEALTH_TEXT[health]}</span>
              )}
            </span>
          </Radio>
        );
      })}
    </div>
  );
}
