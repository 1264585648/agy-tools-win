/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - components/ui/Menu::Menu, MenuItem (POS: 下拉菜单)
 * - domain/quota::healthOf (POS: 额度读取)
 * - domain/types::Account, ClientsStatus, ClientTarget (POS: 领域类型)
 * - state/ide::CLIENT_LABELS, installedTargets, switchTargetOf, useIde (POS: 客户端与 IDE 启动)
 * - state/settings::useSettings (POS: 用户设置)
 * [OUTPUT]
 * - SwitchControl: 账号的「切换」按钮与更多切换方式
 * - switchItems: 下拉菜单项（供测试复用）
 * - canSwitchTo: 账号能否被切换进客户端
 * [POS] 切换按钮。一键把设置里的目标客户端切换到这个账号（当前账号显示「使用中」）；下拉里可换别的
 *       客户端，或只切换不打开。
 */

import { healthOf } from '../domain/quota';
import type { Account, ClientTarget, ClientsStatus } from '../domain/types';
import { CLIENT_LABELS, installedTargets, switchTargetOf, useIde } from '../state/ide';
import { useSettings } from '../state/settings';
import { Button } from './ui/Button';
import { Icon } from './ui/Icon';
import { Menu } from './ui/Menu';
import type { MenuItem } from './ui/Menu';

/** A login Google no longer accepts cannot be put into a client. */
export function canSwitchTo(account: Account): boolean {
  return account.has_login && healthOf(account) !== 'login';
}

export function switchItems(
  account: Account,
  clients: ClientsStatus | undefined,
  busy: boolean,
  open: (target: ClientTarget, launch: boolean) => void,
): MenuItem[] {
  const installed = installedTargets(clients);
  if (installed.length === 0) {
    return [{ key: 'none', label: '本机没有找到 Antigravity 客户端', disabled: true, run: () => undefined }];
  }
  const disabled = busy || !canSwitchTo(account);
  return installed.flatMap(({ target, status }): MenuItem[] => {
    const label = CLIENT_LABELS[target];
    const here = status.email === account.email;
    if (target === 'acp') {
      return [{ key: 'acp', label: `同步到 ${label}`, hint: here ? '当前' : undefined, active: here, disabled, run: () => { open(target, false); } }];
    }
    return [
      {
        key: `${target}-open`,
        label: status.running ? `切换 ${label}` : `切换并打开 ${label}`,
        hint: here ? '当前' : status.running ? '运行中，热切换' : undefined,
        active: here,
        disabled,
        run: () => {
          open(target, true);
        },
      },
      ...(status.running
        ? []
        : [
            {
              key: `${target}-only`,
              label: `只切换 ${label}，不打开`,
              disabled,
              run: () => {
                open(target, false);
              },
            },
          ]),
    ];
  });
}

export function SwitchControl({
  account,
  clients,
  emphasis = 'primary',
}: {
  account: Account;
  clients: ClientsStatus | undefined;
  emphasis?: 'primary' | 'secondary';
}) {
  const opening = useIde((state) => state.opening);
  const open = useIde((state) => state.open);
  const switchTo = useIde((state) => state.switchTo);
  const preferred = useSettings((state) => state.switchTarget);
  const launch = useSettings((state) => state.launchAfterSwitch);
  const target = switchTargetOf(clients, preferred);
  const isCurrent = target !== null && clients?.[target].email === account.email;
  const busyHere = opening?.email === account.email;
  const usable = canSwitchTo(account);
  const items = switchItems(account, clients, opening !== null, (to, launchIt) => {
    void open(to, account.email, { launch: launchIt });
  });
  const targetLabel = target ? CLIENT_LABELS[target] : 'Antigravity 客户端';

  return (
    <div className="switch-control">
      {isCurrent ? (
        <span className="switch-control__current" title={`${targetLabel} 当前登录的就是这个账号`}>
          <span className="switch-control__dot" aria-hidden="true" />
          使用中
        </span>
      ) : (
        <Button
          small
          variant={emphasis}
          busy={busyHere}
          disabled={opening !== null || target === null || !usable}
          aria-label={`切换到 ${account.email}`}
          title={
            !usable
              ? '这个账号需要重新登录后才能切换'
              : target === null
                ? '本机没有找到 Antigravity 客户端或 IDE'
                : `把 ${targetLabel} 切换到这个账号${launch ? '并打开' : '（不自动打开）'}`
          }
          icon={<Icon name="rotate" size={13} />}
          onClick={() => void switchTo(account.email)}
        >
          切换
        </Button>
      )}
      <Menu
        label={<Icon name="chevronDown" size={12} />}
        ariaLabel={`${account.email} 的更多切换方式`}
        title="切换到其它客户端，或只切换不打开"
        items={items}
      />
    </div>
  );
}
