/**
 * A bridge that simulates the backend: for previewing the interface in a plain browser and for
 * tests.
 *
 * [INPUT]
 * - bridge/mock-data::account, quotaOf, sampleSnapshot (POS: 模拟桥样例数据)
 * - bridge/types::AddAccountEvent, Bridge, MenuAction, RefreshEvent, Unsubscribe (POS: 后端桥接口)
 * - domain/types::AccountsSnapshot, ClientsStatus, DiscoveredAccount, Health (POS: 领域类型)
 * [OUTPUT]
 * - createMockBridge: 创建模拟桥及其控制接口
 * - mockToken: 模拟账号的刷新令牌
 * - MockOptions / MockControls / MockBridge: 选项与控制类型
 * [POS] 模拟后端桥。在普通浏览器里预览界面、也供测试使用的模拟后端：账号、额度刷新、
 *       添加账号、打开客户端与刷新令牌。
 */

import type {
  AccountsSnapshot,
  ClientsStatus,
  DiscoveredAccount,
  Health,
} from '../domain/types';
import type { ReleaseUpdate } from '../domain/updateCheck';
import { account, quotaOf, sampleSnapshot } from './mock-data';
import type {
  AddAccountEvent,
  Bridge,
  MenuAction,
  RefreshEvent,
  Unsubscribe,
} from './types';

/** A stable fake refresh token per account, shaped like Google's. */
export function mockToken(email: string): string {
  let body = '';
  for (let index = 0; index < email.length; index += 1) body += email.charCodeAt(index).toString(36);
  return `1//0g${body.padEnd(40, 'x').slice(0, 60)}`;
}

export interface MockOptions {
  /** Artificial latency of every call, in milliseconds. */
  delay?: number;
  snapshot?: AccountsSnapshot;
  health?: Health;
  update?: ReleaseUpdate | null;
  /** Logins the simulated machine has lying around; none by default. */
  discovered?: DiscoveredAccount[];
  /** Override detected Antigravity desktop / IDE / ACP clients. */
  clients?: ClientsStatus;
}

export interface MockControls {
  emitMenu: (action: MenuAction) => void;
  /** Cancels whatever the simulation still has scheduled. */
  dispose: () => void;
}

export type MockBridge = Bridge & { controls: MockControls };

class Listeners<A extends unknown[]> {
  private readonly handlers = new Set<(...args: A) => void>();

  add(handler: (...args: A) => void): Unsubscribe {
    this.handlers.add(handler);
    return () => {
      this.handlers.delete(handler);
    };
  }

  emit(...args: A): void {
    this.handlers.forEach((handler) => {
      handler(...args);
    });
  }
}

const NEW_ACCOUNT = 'new.user@gmail.com';

export function createMockBridge(options: MockOptions = {}): MockBridge {
  const delay = options.delay ?? 0;
  let snapshot = options.snapshot ?? sampleSnapshot();
  if (!snapshot.clients) {
    snapshot = {
      ...snapshot,
      clients: options.clients ?? {
        // Desktop client 2.x shares agy's sign-in, so it starts out on the slot's account.
        classic: { installed: true, running: false, email: snapshot.slot_email ?? '', target: 'classic', version: '2.34.0' },
        ide: { installed: true, running: false, email: '', target: 'ide' },
        acp: { installed: false, running: false, email: '', target: 'acp' },
      },
    };
  }
  const discovered = options.discovered ?? [];
  const refresh = new Listeners<[RefreshEvent]>();
  const adding = new Listeners<[AddAccountEvent]>();
  const menu = new Listeners<[MenuAction]>();
  const timers = new Set<ReturnType<typeof setTimeout>>();
  const controls: MockControls = {
    emitMenu: (action) => {
      menu.emit(action);
    },
    dispose: () => {
      timers.forEach(clearTimeout);
      timers.clear();
    },
  };
  let refreshing = false;
  let addingAccount = false;

  const later = (ms: number, action: () => void) => {
    const timer = setTimeout(() => {
      timers.delete(timer);
      action();
    }, ms);
    timers.add(timer);
  };
  const answer = <T>(value: T): Promise<T> =>
    delay === 0
      ? Promise.resolve(value)
      : new Promise((resolve) => {
          later(delay, () => {
            resolve(value);
          });
        });

  return {
    controls,
    health: () => answer(options.health ?? { agy_installed: true, hook_problem: null, recovered_login: false }),
    accounts: () => answer(structuredClone(snapshot)),
    removeAccounts: (emails) => {
      snapshot = { ...snapshot, accounts: snapshot.accounts.filter((item) => !emails.includes(item.email)) };
      return answer(undefined);
    },
    setAccountMeta: (email, tags, note, country) => {
      if (tags.some((tag) => tag.length > 24)) return Promise.reject(new Error('标签最长 24 个字'));
      snapshot = {
        ...snapshot,
        accounts: snapshot.accounts.map((item) =>
          item.email === email
            ? { ...item, tags, note, ...(country !== undefined ? { country } : {}) }
            : item,
        ),
      };
      return answer(undefined);
    },
    openClient: (target, email, launch = true) => {
      const current = snapshot.clients?.[target];
      const wasRunning = current?.running ?? false;
      const switched = email !== undefined && email !== '' && email !== current?.email;
      const hotSwitched = switched && (wasRunning || target === 'acp');
      // Switch-only leaves a stopped client stopped.
      const running = target === 'acp' ? wasRunning : wasRunning || launch;
      if (snapshot.clients) {
        snapshot = {
          ...snapshot,
          clients: {
            ...snapshot.clients,
            [target]: {
              ...snapshot.clients[target],
              running,
              email: email ?? snapshot.clients[target].email,
            },
          },
        };
      }
      return answer({
        target,
        started: running && !wasRunning,
        switched,
        hot_switched: hotSwitched,
        email: email ?? current?.email ?? '',
        running,
      });
    },
    discoverAccounts: () => {
      const pooled = new Set(snapshot.accounts.map((item) => item.email));
      return answer(
        discovered.map((item) =>
          pooled.has(item.email) ? { ...item, status: 'in_pool' as const } : item,
        ),
      );
    },
    importAccounts: (emails) => {
      const pooled = new Set(snapshot.accounts.map((item) => item.email));
      const chosen = discovered.filter(
        (item) =>
          item.status !== 'in_pool' &&
          !pooled.has(item.email) &&
          (emails === null || emails.includes(item.email)),
      );
      snapshot = {
        ...snapshot,
        accounts: [...snapshot.accounts, ...chosen.map((item) => account(item.email))],
      };
      return answer(chosen.map((item) => item.email));
    },
    accountTokens: (emails) => {
      const chosen = emails.length === 0 ? snapshot.accounts.map((item) => item.email) : emails;
      const known = new Set(snapshot.accounts.map((item) => item.email));
      const missing = chosen.find((email) => !known.has(email));
      if (missing !== undefined) return Promise.reject(new Error(`账号 ${missing} 不在账号列表中`));
      return answer(chosen.map((email) => ({ email, refresh_token: mockToken(email), auth_method: 'consumer' })));
    },
    exportTokens: (emails) =>
      answer({
        exported: emails.length === 0 ? snapshot.accounts.length : emails.length,
        path: '/Users/me/agy-refresh-tokens.json',
      }),
    importTokens: (text) => {
      const pasted = [...new Set(text.match(/1\/\/[A-Za-z0-9_-]{8,}/g) ?? [])];
      if (pasted.length === 0) {
        return Promise.reject(new Error('没有找到刷新令牌：请粘贴以 1// 开头的令牌，或导出的 JSON'));
      }
      const results = pasted.map((token, index) => {
        const hint = `…${token.slice(-6)}`;
        if (token.includes('dead')) {
          return { token_hint: hint, email: '', is_new: false, error: '令牌已失效或被撤销' };
        }
        const email = `imported${String(index + 1)}@gmail.com`;
        const isNew = !snapshot.accounts.some((item) => item.email === email);
        if (isNew) snapshot = { ...snapshot, accounts: [...snapshot.accounts, account(email)] };
        return { token_hint: hint, email, is_new: isNew, error: '' };
      });
      return answer(results);
    },
    openUrl: () => answer(undefined),

    startRefresh: (_force, email) => {
      if (refreshing) return answer(undefined);
      refreshing = true;
      const targets = email
        ? snapshot.accounts.filter((item) => item.email === email)
        : snapshot.accounts;
      const total = targets.length;
      targets.forEach((item, index) => {
        later(120 * (index + 1), () => {
          refresh.emit({ event: 'progress', position: index + 1, total, email: item.email });
        });
      });
      later(120 * (total + 1), () => {
        refreshing = false;
        refresh.emit({ event: 'done' });
        refresh.emit({ event: 'exit', code: 0 });
      });
      return answer(undefined);
    },
    startAddAccount: () => {
      if (addingAccount) return Promise.reject(new Error('已有一个添加账号的流程正在进行'));
      addingAccount = true;
      later(400, () => {
        adding.emit({ event: 'url', url: 'https://accounts.google.com/o/oauth2/auth?mock=1', expires_in: 0 });
      });
      return answer(undefined);
    },
    submitAuthCode: (code) => {
      if (!addingAccount) return Promise.reject(new Error('添加账号的流程已经结束，请重新开始'));
      later(300, () => {
        if (code.trim() === 'used') {
          // A rejected code keeps the attempt going: another code can be pasted.
          adding.emit({ event: 'rejected', message: '授权码无效或已经用过' });
          return;
        }
        addingAccount = false;
        if (code.trim() === 'bad') {
          adding.emit({ event: 'error', message: '授权没有完成，请重新添加' });
        } else {
          snapshot = {
            ...snapshot,
            accounts: [
              ...snapshot.accounts,
              account(NEW_ACCOUNT, { quota: quotaOf({ gw: 100, g5: 100, cw: 100, c5: 100 }) }),
            ],
          };
          adding.emit({ event: 'added', email: NEW_ACCOUNT, is_new: true, auth_method: 'consumer' });
        }
        adding.emit({ event: 'exit', code: 0 });
      });
      return answer(undefined);
    },
    cancelAddAccount: () => {
      if (addingAccount) {
        addingAccount = false;
        later(50, () => {
          adding.emit({ event: 'cancelled' });
          adding.emit({ event: 'exit', code: 130 });
        });
      }
      return answer(undefined);
    },

    quit: () => answer(undefined),
    updateTray: () => answer(undefined),
    checkUpdate: () => answer(options.update ?? null),
    prepareUpdate: (info) => answer(info.version),
    applyUpdate: () => answer(undefined),

    onRefresh: (handler) => refresh.add(handler),
    onAddAccount: (handler) => adding.add(handler),
    onMenu: (handler) => menu.add(handler),
  };
}
