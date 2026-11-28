/**
 * [INPUT]
 * - components/pages/PageHeader::PageHeader (POS: 页面标题栏)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ide::CLIENT_LABELS, launchableTargets, switchTargetOf (POS: 客户端与 IDE 启动)
 * - state/settings::DEFAULT_SETTINGS, REFRESH_CHOICES, SwitchTarget, useSettings, WatchFamily (POS: 用户设置)
 * [OUTPUT]
 * - SettingsPage: 设置页
 * [POS] 设置页。「切换」作用的客户端与切换后是否打开；当前账号的额度检查间隔、低额度阈值与关注的额度；
 *       低额度提醒与自动切换开关。改动立即生效并保存。
 */

import { useState } from 'react';
import type { ReactNode } from 'react';
import { useAccounts } from '../../state/accounts';
import { CLIENT_LABELS, launchableTargets, switchTargetOf } from '../../state/ide';
import { DEFAULT_SETTINGS, REFRESH_CHOICES, useSettings } from '../../state/settings';
import type { SwitchTarget, WatchFamily } from '../../state/settings';
import { PageHeader } from './PageHeader';

function Row({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <div className="setting">
      <div className="setting__text">
        <span className="setting__title">{title}</span>
        {hint && <span className="setting__hint">{hint}</span>}
      </div>
      <div className="setting__control">{children}</div>
    </div>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <input
      type="checkbox"
      role="switch"
      className="toggle"
      aria-label={label}
      checked={checked}
      onChange={(event) => {
        onChange(event.target.checked);
      }}
    />
  );
}

/** Typed freely (it may be empty for a moment); saved once it is a valid number. */
function ThresholdField() {
  const saved = useSettings((state) => state.lowQuotaPct);
  const update = useSettings((state) => state.update);
  const [text, setText] = useState(String(saved));
  const commit = () => {
    const value = Number(text);
    if (text.trim() !== '' && Number.isFinite(value)) update({ lowQuotaPct: value });
    setText(String(useSettings.getState().lowQuotaPct));
  };
  return (
    <span className="number-field">
      <input
        type="number"
        aria-label="低额度阈值"
        min={1}
        max={90}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
        }}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === 'Enter') commit();
        }}
      />
      %
    </span>
  );
}

const WATCH_LABELS: Record<WatchFamily, string> = {
  both: 'Gemini 与 Claude 取较低者',
  gemini: '只看 Gemini',
  claude: '只看 Claude · GPT',
};

export function SettingsPage() {
  const settings = useSettings();
  const clients = useAccounts((state) => state.snapshot?.clients);
  const installed = launchableTargets(clients);
  const effective = switchTargetOf(clients, settings.switchTarget);

  return (
    <section className="page" aria-label="设置">
      <PageHeader title="设置" subtitle="改动立即生效" />
      <div className="page__body">
        <div className="card settings">
          <h2>切换账号</h2>
          <Row
            title="「切换」作用于"
            hint={effective ? `现在会切换：${CLIENT_LABELS[effective]}` : '本机没有找到 Antigravity 客户端或 IDE'}
          >
            <select
              className="select"
              aria-label="切换目标"
              value={settings.switchTarget}
              onChange={(event) => {
                settings.update({ switchTarget: event.target.value as SwitchTarget });
              }}
            >
              <option value="auto">自动（已安装的第一个）</option>
              <option value="classic" disabled={!installed.some((item) => item.target === 'classic')}>
                {CLIENT_LABELS.classic}
              </option>
              <option value="ide" disabled={!installed.some((item) => item.target === 'ide')}>
                {CLIENT_LABELS.ide}
              </option>
            </select>
          </Row>
          <Row title="切换后打开客户端" hint="关闭时只替换登录，客户端下次打开时生效；运行中的客户端总是直接热切换">
            <Toggle
              label="切换后打开客户端"
              checked={settings.launchAfterSwitch}
              onChange={(on) => {
                settings.update({ launchAfterSwitch: on });
              }}
            />
          </Row>
        </div>

        <div className="card settings">
          <h2>额度看护</h2>
          <Row title="检查当前账号额度" hint="在后台定时刷新正在使用的账号，窗口不在前台时也会检查">
            <select
              className="select"
              aria-label="检查间隔"
              value={settings.refreshMinutes}
              onChange={(event) => {
                settings.update({ refreshMinutes: Number(event.target.value) });
              }}
            >
              {REFRESH_CHOICES.map((minutes) => (
                <option key={minutes} value={minutes}>
                  {minutes === 0 ? '不定时检查' : `每 ${String(minutes)} 分钟`}
                </option>
              ))}
            </select>
          </Row>
          <Row title="低额度阈值" hint={`剩余低于这个比例就算额度不足（默认 ${String(DEFAULT_SETTINGS.lowQuotaPct)}%）`}>
            <ThresholdField />
          </Row>
          <Row title="关注的额度">
            <select
              className="select"
              aria-label="关注的额度"
              value={settings.watchFamily}
              onChange={(event) => {
                settings.update({ watchFamily: event.target.value as WatchFamily });
              }}
            >
              {(Object.keys(WATCH_LABELS) as WatchFamily[]).map((key) => (
                <option key={key} value={key}>
                  {WATCH_LABELS[key]}
                </option>
              ))}
            </select>
          </Row>
          <Row title="额度不足时提醒">
            <Toggle
              label="额度不足时提醒"
              checked={settings.alertLow}
              onChange={(on) => {
                settings.update({ alertLow: on });
              }}
            />
          </Row>
          <Row title="额度不足时自动切换" hint="换到剩余最多、且高于阈值的账号；客户端运行中会热切换，不关窗口">
            <Toggle
              label="额度不足时自动切换"
              checked={settings.autoSwitch}
              onChange={(on) => {
                settings.update({ autoSwitch: on });
              }}
            />
          </Row>
        </div>
      </div>
    </section>
  );
}
