import { useState } from 'react';
import { modelsOf } from '../../domain/gemini4';
import { familyOf, autoPick, selectable } from '../../domain/quota';
import { currentAccount } from '../../domain/session';
import { AUTO } from '../../domain/types';
import type { Account, Family } from '../../domain/types';
import { useAccounts } from '../../state/accounts';
import { startSession } from '../../state/commands';
import { loadLaunch } from '../../state/prefs';
import { useSessions } from '../../state/sessions';
import { useUi } from '../../state/ui';
import type { SessionPreset } from '../../state/ui';
import { useNow } from '../../state/useNow';
import { localPart } from '../../domain/format';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Icon } from '../ui/Icon';
import { AccountChoice } from './AccountChoice';
import { DirectoryField } from './DirectoryField';

/** `~/x` means the home directory; the core wants an absolute path. */
function expandHome(path: string, home: string): string {
  if (path === '~') return home;
  return path.startsWith('~/') ? `${home}${path.slice(1)}` : path;
}

function initialAccount(
  accounts: Account[],
  wanted: string | undefined,
  family: Family | null,
  now: number,
  excluding: string,
): string {
  const candidates = accounts.filter((account) => account.email !== excluding);
  const valid = (value: string) =>
    value === AUTO
      ? autoPick(candidates, family, now) !== null
      : candidates.some((account) => account.email === value && selectable(account));
  if (wanted !== undefined && valid(wanted)) return wanted;
  const best = autoPick(candidates.filter(selectable), family, now);
  return best?.email ?? AUTO;
}

export function NewSessionDialog({ preset, inert }: { preset?: SessionPreset; inert: boolean }) {
  const close = useUi((state) => state.close);
  const home = useUi((state) => state.home);
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  const models = useAccounts((state) => state.models);
  const openDialog = useUi((state) => state.open);
  const resume = preset?.resume;
  const replaced = useSessions((state) =>
    state.sessions.find((session) => session.id === resume?.replaces),
  );
  const now = useNow(60_000);
  const [saved] = useState(loadLaunch);

  const [cwd, setCwd] = useState(preset?.cwd ?? (saved.cwd === '' ? home : saved.cwd));
  const [model, setModel] = useState(preset?.model ?? saved.model);
  const [account, setAccount] = useState(() =>
    initialAccount(
      accounts,
      resume ? undefined : saved.account,
      familyOf(model),
      now,
      replaced ? currentAccount(replaced) : '',
    ),
  );
  const [starting, setStarting] = useState(false);

  const family = familyOf(model);
  const ready = cwd.trim() !== '' && accounts.some(selectable) && !starting;

  const submit = async () => {
    if (!ready) return;
    setStarting(true);
    try {
      await startSession({
        account,
        model,
        cwd: expandHome(cwd.trim(), home),
        resume: resume?.conversationId,
      });
      if (resume) useSessions.getState().close(resume.replaces);
      close();
    } catch {
      setStarting(false);
    }
  };

  const explanation =
    account === AUTO
      ? '额度用完时，会自动换到下一个账号，并接着原来的对话继续。'
      : `这个会话只使用 ${localPart(account)}，额度用完时会停下来提醒你，不会自动换号。`;

  let modelHint = '';
  if (models.length === 0) modelHint = '正在读取可用模型…';
  else if (family === null) modelHint = '选「默认模型」时，账号旁显示的是各类模型里剩余最少的一项。';
  else {
    // What the session would use: the chosen account, or the one auto rotation starts on.
    const used =
      account === AUTO ? autoPick(accounts, family, now) : accounts.find((item) => item.email === account);
    const shared = used ? modelsOf(used, family) : [];
    if (shared.length > 0) modelHint = `共用额度的模型：${shared.join('、')}`;
  }

  return (
    <Dialog
      title={resume ? '换个账号继续' : '新建会话'}
      inert={inert}
      dismissible={!starting}
      onClose={close}
      width={560}
      footer={
        <>
          <Button onClick={close} disabled={starting}>
            取消
          </Button>
          <Button variant="primary" disabled={!ready} busy={starting} onClick={() => void submit()}>
            {resume ? '继续对话' : '开始会话'}
          </Button>
        </>
      }
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        {accounts.length === 0 ? (
          <div className="notice">
            <p>还没有可用的账号。先添加一个账号，才能开始会话。</p>
            <Button
              variant="primary"
              icon={<Icon name="plus" />}
              onClick={() => {
                openDialog({ kind: 'add-account' });
              }}
            >
              添加账号
            </Button>
          </div>
        ) : (
          <>
            <DirectoryField value={cwd} onChange={setCwd} locked={resume !== undefined} />
            <div className="field">
              <span className="field__label">账号</span>
              <AccountChoice
                accounts={accounts}
                value={account}
                onChange={setAccount}
                family={family}
                now={now}
              />
              <span className="field__hint">{explanation}</span>
            </div>
            <div className="field">
              <label className="field__label" htmlFor="session-model">
                模型
              </label>
              <select
                id="session-model"
                className="select"
                value={model}
                disabled={resume !== undefined}
                onChange={(event) => {
                  setModel(event.target.value);
                }}
              >
                <option value="">默认模型</option>
                {models.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
              {modelHint && <span className="field__hint">{modelHint}</span>}
            </div>
          </>
        )}
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
