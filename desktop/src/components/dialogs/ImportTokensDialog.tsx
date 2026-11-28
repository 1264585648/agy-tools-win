/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - domain/types::TokenImportResult (POS: 领域类型)
 * - state/tokens::importTokens (POS: 刷新令牌操作)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - ImportTokensDialog: 通过刷新令牌导入账号的对话框
 * [POS] RT 导入。粘贴一个或多个刷新令牌（每行一个，或导出的 JSON），逐个换成账号并列出结果。
 */

import { useState } from 'react';
import type { TokenImportResult } from '../../domain/types';
import { importTokens } from '../../state/tokens';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';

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
      title="通过 RT 导入账号"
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
      <p className="muted">
        粘贴以 <code>1//</code> 开头的刷新令牌，每行一个；也可以直接粘贴导出的 JSON 文件内容。
        已有的账号会换成新的登录。
      </p>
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
          setText(event.target.value);
        }}
      />
      {results.length > 0 && <Results results={results} />}
    </Dialog>
  );
}
