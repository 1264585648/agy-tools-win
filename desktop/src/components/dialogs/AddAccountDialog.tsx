/**
 * [INPUT]
 * - components/dialogs/useAddAccountFlow::AddAccountPhase, useAddAccountFlow (POS: 添加账号流程)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * - state/ui::useUi (POS: 界面状态)
 * - state/useNow::useNow (POS: 当前时间钩子)
 * [OUTPUT]
 * - AddAccountDialog: 添加账号对话框
 * [POS] 添加账号对话框。引导用浏览器登录 Google：复制登录链接（不自动打开浏览器）、接收授权码并报告结果。
 */

import { useEffect, useRef, useState } from 'react';
import type { TokenImportResult } from '../../domain/types';
import { importTokens } from '../../state/tokens';
import { useNow } from '../../state/useNow';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Icon } from '../ui/Icon';
import { Spinner } from '../ui/Spinner';
import { TokenImportPanel } from './ImportTokensDialog';
import { useAddAccountFlow } from './useAddAccountFlow';
import type { AddAccountPhase } from './useAddAccountFlow';

function Busy({ text, hint }: { text: string; hint?: string }) {
  return (
    <div className="flow-state">
      <Spinner />
      <p>{text}</p>
      {hint && <p className="faint">{hint}</p>}
    </div>
  );
}

/** The sign-in link, to paste into whichever browser the user wants to sign in with. */
function LinkField({ url, onCopy }: { url: string; onCopy: () => Promise<boolean> }) {
  const notify = useUi((state) => state.notify);
  const copy = () => {
    void onCopy().then((copied) => {
      if (copied) notify('已复制链接', 'success');
      else notify('没能复制，请选中链接后手动复制', 'error');
    });
  };
  return (
    <div className="code-entry">
      <input
        className="input input--mono"
        readOnly
        value={url}
        aria-label="登录链接"
        onFocus={(event) => {
          event.currentTarget.select();
        }}
      />
      <Button onClick={copy}>复制链接</Button>
    </div>
  );
}

function footnote(checking: boolean, secondsLeft: number | null): string {
  if (checking) return '正在验证授权码，通常几秒钟就好。';
  if (secondsLeft === null) return '不限时间，慢慢来：登录完成后把授权码粘贴到上面，再点确认。';
  return secondsLeft > 0 ? `请在 ${String(secondsLeft)} 秒内完成` : '时间到了，请重新开始';
}

function SignIn({
  phase,
  onSubmit,
  onCopy,
}: {
  phase: Extract<AddAccountPhase, { kind: 'sign-in' }>;
  onSubmit: (code: string) => void;
  onCopy: () => Promise<boolean>;
}) {
  const [code, setCode] = useState('');
  const field = useRef<HTMLInputElement>(null);
  const now = useNow(1000);
  const left =
    phase.deadline === null ? null : Math.max(0, Math.ceil((phase.deadline - now) / 1000));
  const filled = code.trim() !== '';

  // The code is shown in the browser; whoever comes back can paste without clicking first.
  // After a rejected code the field is selected, so the next paste replaces it.
  useEffect(() => {
    field.current?.focus();
    if (phase.rejection) field.current?.select();
  }, [phase.rejection]);
  return (
    <form
      className="steps"
      onSubmit={(event) => {
        event.preventDefault();
        if (filled && !phase.checking) onSubmit(code.trim());
      }}
    >
      <ol>
        <li>
          {phase.copied
            ? '登录链接已复制，请粘贴到你要使用的浏览器中打开。'
            : '请复制下面的登录链接，粘贴到你要使用的浏览器中打开。'}
        </li>
        <li>选择要添加的账号，并点击允许。</li>
        <li>页面会显示一段授权码，复制后粘贴到下面。</li>
      </ol>
      <LinkField url={phase.url} onCopy={onCopy} />
      <div className="code-entry">
        <input
          ref={field}
          className="input input--mono"
          value={code}
          disabled={phase.checking}
          spellCheck={false}
          autoComplete="off"
          placeholder="在这里粘贴授权码"
          aria-label="授权码"
          onChange={(event) => {
            setCode(event.target.value);
          }}
        />
        <Button variant="primary" type="submit" disabled={!filled} busy={phase.checking}>
          {phase.checking ? '验证中…' : '确认'}
        </Button>
      </div>
      {phase.rejection && !phase.checking && (
        <p className="tone-low" role="alert">
          {phase.rejection}
        </p>
      )}
      <p className="faint">{footnote(phase.checking, left)}</p>
    </form>
  );
}

function Outcome({
  tone,
  title,
  detail,
}: {
  tone: 'good' | 'low';
  title: string;
  detail: string;
}) {
  return (
    <div className="flow-state">
      <span className={`flow-state__icon tone-${tone}`}>
        <Icon name={tone === 'good' ? 'check' : 'alert'} size={22} />
      </span>
      <p className="flow-state__title">{title}</p>
      <p className="muted">{detail}</p>
    </div>
  );
}

type AddMode = 'choose' | 'oauth' | 'rt';

function ModeChooser({ onChoose }: { onChoose: (next: 'oauth' | 'rt') => void }) {
  return (
    <div className="add-mode-list" role="group" aria-label="选择添加方式">
      <button
        type="button"
        className="add-mode-card"
        onClick={() => {
          onChoose('rt');
        }}
      >
        <span className="add-mode-card__icon">
          <Icon name="key" size={18} />
        </span>
        <span className="add-mode-card__body">
          <strong>RT 令牌添加 / 批量导入</strong>
          <span className="muted">粘贴 1// 刷新令牌，或选择 JSON / TXT 文件（兼容 Antigravity Tools）</span>
        </span>
        <Icon name="chevron" size={14} />
      </button>
      <button
        type="button"
        className="add-mode-card"
        onClick={() => {
          onChoose('oauth');
        }}
      >
        <span className="add-mode-card__icon">
          <Icon name="external" size={18} />
        </span>
        <span className="add-mode-card__body">
          <strong>浏览器登录 Google</strong>
          <span className="muted">复制登录链接到任意浏览器完成 Google 授权，再粘贴授权码</span>
        </span>
        <Icon name="chevron" size={14} />
      </button>
    </div>
  );
}

function ModeTabs({
  mode,
  disabled,
  onChange,
}: {
  mode: 'oauth' | 'rt';
  disabled: boolean;
  onChange: (next: 'oauth' | 'rt') => void;
}) {
  return (
    <div className="segmented add-account__tabs" role="tablist" aria-label="添加账号方式">
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'rt'}
        className={mode === 'rt' ? 'is-active' : undefined}
        disabled={disabled}
        onClick={() => {
          onChange('rt');
        }}
      >
        RT 添加
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={mode === 'oauth'}
        className={mode === 'oauth' ? 'is-active' : undefined}
        disabled={disabled}
        onClick={() => {
          onChange('oauth');
        }}
      >
        浏览器登录
      </button>
    </div>
  );
}

function OAuthAddDialog({
  inert,
  onSwitchToRt,
}: {
  inert: boolean;
  onSwitchToRt: () => void;
}) {
  const close = useUi((state) => state.close);
  const { phase, submitCode, copyLink, retry } = useAddAccountFlow();

  const footer =
    phase.kind === 'added' ? (
      <Button variant="primary" onClick={close}>
        完成
      </Button>
    ) : phase.kind === 'failed' ? (
      <>
        <Button onClick={close}>关闭</Button>
        <Button variant="primary" onClick={retry}>
          重试
        </Button>
      </>
    ) : (
      <Button onClick={close}>取消</Button>
    );

  return (
    <Dialog title="添加账号" inert={inert} onClose={close} width={540} footer={footer}>
      <ModeTabs
        mode="oauth"
        disabled={phase.kind === 'sign-in' && phase.checking}
        onChange={(next) => {
          if (next === 'rt') onSwitchToRt();
        }}
      />
      {phase.kind === 'starting' && <Busy text="正在准备…" />}
      {phase.kind === 'waiting' && (
        <Busy text="正在等待其他操作完成…" hint="另一个操作正在使用登录信息，通常几秒钟后就会继续。" />
      )}
      {phase.kind === 'sign-in' && (
        <SignIn
          phase={phase}
          onSubmit={submitCode}
          onCopy={() => copyLink(phase.url)}
        />
      )}
      {phase.kind === 'added' && (
        <Outcome
          tone="good"
          title={`已添加 ${phase.email}`}
          detail={
            phase.isNew
              ? '它已加入自动轮换，可以在「账号管理」里调整。'
              : '这个账号的登录信息已经更新。'
          }
        />
      )}
      {phase.kind === 'failed' && <Outcome tone="low" title="没有添加成功" detail={phase.message} />}
    </Dialog>
  );
}

function RtAddDialog({
  inert,
  onSwitchToOAuth,
}: {
  inert: boolean;
  onSwitchToOAuth: () => void;
}) {
  const close = useUi((state) => state.close);
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<TokenImportResult[]>([]);

  const run = async () => {
    setBusy(true);
    try {
      setResults(await importTokens(text));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="添加账号"
      inert={inert}
      dismissible={!busy}
      onClose={close}
      width={540}
      footer={
        <>
          <Button disabled={busy} onClick={close}>
            {results.length > 0 ? '完成' : '取消'}
          </Button>
          <Button
            variant="primary"
            busy={busy}
            disabled={text.trim() === ''}
            onClick={() => void run()}
          >
            导入
          </Button>
        </>
      }
    >
      <ModeTabs
        mode="rt"
        disabled={busy}
        onChange={(next) => {
          if (next === 'oauth') onSwitchToOAuth();
        }}
      />
      <TokenImportPanel text={text} busy={busy} results={results} onChangeText={setText} />
    </Dialog>
  );
}

export function AddAccountDialog({ inert }: { inert: boolean }) {
  const close = useUi((state) => state.close);
  const [mode, setMode] = useState<AddMode>('choose');
  if (mode === 'choose') {
    return (
      <Dialog
        title="添加账号"
        inert={inert}
        onClose={close}
        width={520}
        footer={<Button onClick={close}>取消</Button>}
      >
        <p className="muted">请先选择添加账号的方式：</p>
        <ModeChooser onChoose={setMode} />
      </Dialog>
    );
  }
  if (mode === 'rt') {
    return (
      <RtAddDialog
        inert={inert}
        onSwitchToOAuth={() => {
          setMode('oauth');
        }}
      />
    );
  }
  return (
    <OAuthAddDialog
      inert={inert}
      onSwitchToRt={() => {
        setMode('rt');
      }}
    />
  );
}
