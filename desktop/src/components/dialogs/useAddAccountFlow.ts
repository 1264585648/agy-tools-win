/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::errorMessage (POS: 界面状态)
 * [OUTPUT]
 * - useAddAccountFlow: 添加账号流程钩子
 * - AddAccountPhase: 流程阶段类型
 * [POS] 添加账号流程。一次添加账号尝试：启动、跟随事件、被放弃时取消。
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { getBridge } from '../../bridge';
import { useAccounts } from '../../state/accounts';
import { errorMessage } from '../../state/ui';

export type AddAccountPhase =
  | { kind: 'starting' }
  | { kind: 'waiting' }
  | {
      kind: 'sign-in';
      url: string;
      /** When the link runs out; null when it does not (the core waits as long as needed). */
      deadline: number | null;
      checking: boolean;
      copied: boolean;
      /** Why the last code did not work; the attempt goes on and takes another one. */
      rejection: string | null;
    }
  | { kind: 'added'; email: string; isNew: boolean }
  | { kind: 'failed'; message: string };

const INCOMPLETE = '添加没有完成，请重试';

/**
 * Puts the sign-in link on the clipboard instead of opening it: the default browser is
 * often not the one (or the profile) the user wants to sign in with. Whether it worked;
 * the dialog shows the link with a copy button either way.
 */
function copyToClipboard(url: string): Promise<boolean> {
  return navigator.clipboard.writeText(url).then(
    () => true,
    () => false,
  );
}

/** One attempt at adding an account: start it, follow its events, cancel it when abandoned. */
export function useAddAccountFlow() {
  const [phase, setPhase] = useState<AddAccountPhase>({ kind: 'starting' });
  /** The backend has an attempt under way. */
  const running = useRef(false);

  const launch = useCallback(() => {
    running.current = true;
    getBridge()
      .startAddAccount()
      .catch((error: unknown) => {
        running.current = false;
        setPhase({ kind: 'failed', message: errorMessage(error) });
      });
  }, []);

  const retry = useCallback(() => {
    setPhase({ kind: 'starting' });
    launch();
  }, [launch]);

  useEffect(() => {
    const bridge = getBridge();
    const unsubscribe = bridge.onAddAccount((event) => {
      switch (event.event) {
        case 'waiting':
          setPhase((current) => (current.kind === 'starting' ? { kind: 'waiting' } : current));
          break;
        case 'url': {
          const { url } = event;
          const deadline = event.expires_in > 0 ? Date.now() + event.expires_in * 1000 : null;
          void copyToClipboard(url).then((copied) => {
            setPhase((current) =>
              current.kind === 'starting' || current.kind === 'waiting'
                ? { kind: 'sign-in', url, deadline, checking: false, copied, rejection: null }
                : current,
            );
          });
          break;
        }
        case 'rejected':
          setPhase((current) =>
            current.kind === 'sign-in'
              ? { ...current, checking: false, rejection: event.message }
              : current,
          );
          break;
        case 'added':
          running.current = false;
          setPhase({ kind: 'added', email: event.email, isNew: event.is_new });
          void useAccounts.getState().reload();
          void useAccounts.getState().refreshQuota(false);
          break;
        case 'error':
          running.current = false;
          setPhase({ kind: 'failed', message: event.message });
          break;
        case 'cancelled':
          running.current = false;
          break;
        case 'exit':
          if (running.current) {
            running.current = false;
            setPhase((current) =>
              current.kind === 'added' || current.kind === 'failed'
                ? current
                : { kind: 'failed', message: INCOMPLETE },
            );
          }
          break;
      }
    });
    launch();
    return () => {
      unsubscribe();
      if (running.current) void bridge.cancelAddAccount();
    };
  }, [launch]);

  const submitCode = useCallback((code: string) => {
    setPhase((current) =>
      current.kind === 'sign-in' ? { ...current, checking: true, rejection: null } : current,
    );
    getBridge()
      .submitAuthCode(code)
      .catch((error: unknown) => {
        running.current = false;
        setPhase({ kind: 'failed', message: errorMessage(error) });
      });
  }, []);

  /** Copies the link again (after a failed automatic copy, or if the clipboard was reused). */
  const copyLink = useCallback((url: string) => {
    return copyToClipboard(url).then((copied) => {
      setPhase((current) => (current.kind === 'sign-in' ? { ...current, copied } : current));
      return copied;
    });
  }, []);

  return { phase, submitCode, copyLink, retry };
}
