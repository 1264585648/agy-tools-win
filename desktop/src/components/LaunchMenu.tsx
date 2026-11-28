/**
 * [INPUT]
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/Menu::Menu, MenuItem (POS: 下拉菜单)
 * - domain/quota::healthOf (POS: 额度读取)
 * - domain/types::Account, ClientsStatus, ClientTarget (POS: 领域类型)
 * - state/ide::CLIENT_LABELS, installedTargets, useIde (POS: 客户端与 IDE 启动)
 * [OUTPUT]
 * - LaunchMenu: 用指定账号打开客户端的菜单
 * - launchItems: 菜单项（供测试复用）
 * [POS] 启动菜单。用一个账号打开任一种已安装的 Antigravity 客户端：Antigravity 客户端、
 *       Antigravity IDE 或 IDE 插件；运行中的客户端会热切换到这个账号。
 */

import { healthOf } from '../domain/quota';
import type { Account, ClientTarget, ClientsStatus } from '../domain/types';
import { CLIENT_LABELS, installedTargets, useIde } from '../state/ide';
import { Icon } from './ui/Icon';
import { Menu } from './ui/Menu';
import type { MenuItem } from './ui/Menu';

interface Opening {
  target: string;
  email: string;
}

/** What choosing the client will do for this account. */
function hintOf(target: ClientTarget, running: boolean, signedIn: boolean): string {
  if (signedIn) return running ? '当前账号' : '打开';
  if (target === 'acp') return '同步';
  return running ? '热切换' : '切换并打开';
}

export function launchItems(
  account: Account,
  clients: ClientsStatus | undefined,
  opening: Opening | null,
  openClient: (target: ClientTarget, email: string) => void,
): MenuItem[] {
  const installed = installedTargets(clients);
  if (installed.length === 0) {
    return [{ key: 'none', label: '本机没有找到 Antigravity 客户端', disabled: true, run: () => undefined }];
  }
  return installed.map(({ target, status }) => {
    const signedIn = status.email === account.email;
    return {
      key: target,
      label: CLIENT_LABELS[target],
      hint: hintOf(target, status.running, signedIn),
      active: signedIn,
      disabled: opening !== null || !account.has_login || healthOf(account) === 'login',
      run: () => {
        openClient(target, account.email);
      },
    };
  });
}

export function LaunchMenu({
  account,
  clients,
  variant = 'secondary',
}: {
  account: Account;
  clients: ClientsStatus | undefined;
  variant?: 'secondary' | 'primary' | 'ghost';
}) {
  const opening = useIde((state) => state.opening);
  const open = useIde((state) => state.open);
  const items = launchItems(account, clients, opening, (target, email) => {
    void open(target, email);
  });
  return (
    <Menu
      label="打开"
      ariaLabel={`用 ${account.email} 打开客户端`}
      icon={<Icon name="external" size={13} />}
      variant={variant}
      busy={opening?.email === account.email}
      title="切换到这个账号并打开 Antigravity 客户端、IDE 或插件"
      items={items}
    />
  );
}
