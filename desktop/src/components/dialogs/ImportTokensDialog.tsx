/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - components/ui/Icon::Icon (POS: 图标)
 * - domain/types::TokenImportResult (POS: 领域类型)
 * - state/tokens::countTokensInText, importTokens (POS: 刷新令牌操作)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - TokenImportPanel: 可复用的 RT 粘贴 / 文件批量导入表单
 * - ImportTokensDialog: 通过刷新令牌批量导入账号的对话框
 * [POS] RT 导入。粘贴一个或多个刷新令牌（每行一个），或选择 Agy 管家 / Antigravity Tools 导出的
 *       JSON / TXT 文件，逐个换成账号并列出结果。
 */

import { useRef, useState } from 'react';
import type { ChangeEvent } from 'react';
import type { TokenImportResult } from '../../domain/types';
import { countTokensInText, importTokens } from '../../state/tokens';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Icon } from '../ui/Icon';

function Results({ results }: { results: readonly TokenImportResult[] }) {
  return (
    <ul className="token-results" aria-label="导入结果">
      {results.map((result, index) => (
        <li key={`${String(index)}-${result.token_hint}`} className={result.error ? 'is-failed' : 'is-ok'}>
          <code>{result.token_hint}</code>
          <span>
            {result.error
              ? result.error
              : `${result.email}${result.is_new ? '（新账号）' : '（已更新登录）'}`}
          </span>
        </li>
      ))}
    </ul>
  );
}

interface TokenImportPanelProps {
  text: string;
  busy: boolean;
  results: readonly TokenImportResult[];
  onChangeText: (next: string) => void;
}

export function TokenImportPanel({ text, busy, results, onChangeText }: TokenImportPanelProps) {
  const fileInput = useRef<HTMLInputElement>(null);
  const notify = useUi((state) => state.notify);
  const detected = countTokensInText(text);

  const handleFiles = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = '';
    if (files.length === 0) return;
    try {
      const contents = await Promise.all(files.map((file) => file.text()));
      const merged = [text.trim(), ...contents.map((item) => item.trim())].filter(Boolean).join('\n');
      onChangeText(merged);
      const count = countTokensInText(merged);
      notify(
        count > 0
          ? `已读取 ${String(files.length)} 个文件，共识别 ${String(count)} 个 RT`
          : `已读取 ${String(files.length)} 个文件，但未识别到 1// 开头的 RT`,
        count > 0 ? 'success' : 'error',
      );
    } catch {
      notify('读取文件失败，请重试', 'error');
    }
  };

  return (
    <>
      <p className="muted">
        粘贴以 <code>1//</code> 开头的刷新令牌（每行一个），或选择 Agy 管家 / Antigravity Tools
        导出的 JSON、TXT 文件。已有的账号会换成新的登录。
      </p>
      <div className="token-import__bar">
        <input
          ref={fileInput}
          type="file"
          accept=".json,.txt,application/json,text/plain"
          multiple
          hidden
          aria-label="选择导入文件"
          onChange={(event) => void handleFiles(event)}
        />
        <Button
          small
          disabled={busy}
          icon={<Icon name="folder" size={13} />}
          onClick={() => {
            fileInput.current?.click();
          }}
        >
          选择文件导入
        </Button>
        {detected > 0 && <span className="muted">已识别 {detected} 个 RT</span>}
        <span className="acct-toolbar__spacer" />
        {text.trim() !== '' && (
          <Button
            small
            variant="ghost"
            disabled={busy}
            onClick={() => {
              onChangeText('');
            }}
          >
            清空
          </Button>
        )}
      </div>
      <textarea
        className="token-input"
        aria-label="刷新令牌"
        data-autofocus
        spellCheck={false}
        rows={7}
        value={text}
        placeholder={'1//0g...\n1//0e...'}
        disabled={busy}
        onChange={(event) => {
          onChangeText(event.target.value);
        }}
      />
      {results.length > 0 && <Results results={results} />}
    </>
  );
}

export function ImportTokensDialog({ inert }: { inert: boolean }) {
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
      title="通过 RT 批量导入账号"
      inert={inert}
      dismissible={!busy}
      onClose={close}
      width={560}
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
      <TokenImportPanel text={text} busy={busy} results={results} onChangeText={setText} />
    </Dialog>
  );
}
