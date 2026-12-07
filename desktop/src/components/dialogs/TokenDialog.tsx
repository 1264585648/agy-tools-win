/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/Spinner::Spinner (POS: 加载指示)
 * - state/tokens::copyText, exportTokens, maskToken (POS: 刷新令牌操作)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - TokenDialog: 查看账号刷新令牌的对话框
 * [POS] 查看 RT。打开时才向后端读取一个账号的刷新令牌，默认遮挡，可显示、复制或导出为文件。
 */

import { useEffect, useState } from 'react';
import { getBridge } from '../../bridge';
import { copyText, exportTokens, formatTokensJson, maskToken } from '../../state/tokens';
import { errorMessage, useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Icon } from '../ui/Icon';
import { Spinner } from '../ui/Spinner';

type Loaded = { phase: 'loading' } | { phase: 'ready'; token: string } | { phase: 'failed'; message: string };

export function TokenDialog({ email, inert }: { email: string; inert: boolean }) {
  const close = useUi((state) => state.close);
  const [loaded, setLoaded] = useState<Loaded>({ phase: 'loading' });
  const [revealed, setRevealed] = useState(false);

  useEffect(() => {
    let live = true;
    getBridge()
      .accountTokens([email])
      .then((tokens) => {
        if (!live) return;
        const token = tokens[0]?.refresh_token ?? '';
        setLoaded(
          token
            ? { phase: 'ready', token }
            : { phase: 'failed', message: '这个账号没有保存刷新令牌，请重新登录一次' },
        );
      })
      .catch((error: unknown) => {
        if (live) setLoaded({ phase: 'failed', message: errorMessage(error) });
      });
    return () => {
      live = false;
    };
  }, [email]);

  const token = loaded.phase === 'ready' ? loaded.token : '';

  return (
    <Dialog
      title="刷新令牌（RT）"
      inert={inert}
      onClose={close}
      width={560}
      footer={
        <>
          <Button
            disabled={token === ''}
            icon={<Icon name="arrowDown" />}
            onClick={() => void exportTokens([email])}
          >
            导出为文件
          </Button>
          <Button
            disabled={token === ''}
            icon={<Icon name="copy" />}
            onClick={() => void copyText(formatTokensJson([{ email, refresh_token: token }]), '完整 JSON')}
          >
            复制 JSON
          </Button>
          <Button
            disabled={token === ''}
            icon={<Icon name="copy" />}
            onClick={() => void copyText(token, ' RT')}
          >
            复制 RT
          </Button>
          <Button variant="primary" onClick={close}>
            完成
          </Button>
        </>
      }
    >
      <p className="token-dialog__who">{email}</p>
      {loaded.phase === 'loading' && (
        <p className="token-dialog__loading">
          <Spinner /> 正在读取…
        </p>
      )}
      {loaded.phase === 'failed' && <p className="notice notice--error">{loaded.message}</p>}
      {loaded.phase === 'ready' && (
        <div className="token-box">
          <code className="token-box__value" aria-label="刷新令牌">
            {revealed ? token : maskToken(token)}
          </code>
          <Button
            small
            variant="ghost"
            onClick={() => {
              setRevealed((prev) => !prev);
            }}
          >
            {revealed ? '隐藏' : '显示'}
          </Button>
        </div>
      )}
      <p className="token-dialog__warn">
        <Icon name="alert" size={13} />
        持有 RT 就能直接使用这个账号，不要发给别人。导出的文件可在另一台电脑的 Agy 管家或
        Antigravity Tools 里导入。
      </p>
    </Dialog>
  );
}
