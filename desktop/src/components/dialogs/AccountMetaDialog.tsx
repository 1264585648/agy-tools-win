/**
 * [INPUT]
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Dialog::Dialog (POS: 对话框外壳)
 * - state/accounts::useAccounts (POS: 账号状态)
 * - state/ui::useUi (POS: 界面状态)
 * [OUTPUT]
 * - AccountMetaDialog: 编辑账号标签与备注的对话框
 * - parseTags: 把输入框里的文字拆成标签
 * [POS] 标签与备注。给账号加标签（逗号分隔，标签里可以有空格；可点已有标签快速添加）和一句备注。
 */

import { useState } from 'react';
import { useAccounts } from '../../state/accounts';
import { useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';

/** Tags typed as text: separated by commas (either width); a tag may contain spaces. */
export function parseTags(text: string): string[] {
  return [
    ...new Set(
      text
        .split(/[,，、]/)
        .map((tag) => tag.trim().replace(/\s+/g, ' '))
        .filter(Boolean),
    ),
  ];
}

export function AccountMetaDialog({ email, inert }: { email: string; inert: boolean }) {
  const close = useUi((state) => state.close);
  const accounts = useAccounts((state) => state.snapshot?.accounts ?? []);
  const setMeta = useAccounts((state) => state.setMeta);
  const account = accounts.find((item) => item.email === email);
  const [tagText, setTagText] = useState((account?.tags ?? []).join(', '));
  const [note, setNote] = useState(account?.note ?? '');
  const [saving, setSaving] = useState(false);
  const used = [...new Set(accounts.flatMap((item) => item.tags ?? []))].sort();
  const chosen = parseTags(tagText);

  const save = async () => {
    setSaving(true);
    const done = await setMeta(email, chosen, note);
    setSaving(false);
    if (done) close();
  };

  return (
    <Dialog
      title="标签与备注"
      inert={inert}
      onClose={close}
      dismissible={!saving}
      width={480}
      footer={
        <>
          <Button disabled={saving} onClick={close}>
            取消
          </Button>
          <Button variant="primary" busy={saving} onClick={() => void save()}>
            保存
          </Button>
        </>
      }
    >
      <p className="token-dialog__who">{email}</p>
      <label className="field">
        <span className="field__name">标签</span>
        <input
          className="input"
          data-autofocus
          value={tagText}
          placeholder="用逗号分隔，例如：主力, 备用, Google AI Pro"
          onChange={(event) => {
            setTagText(event.target.value);
          }}
        />
      </label>
      {used.length > 0 && (
        <div className="tag-suggest" aria-label="已有标签">
          {used.map((tag) => (
            <button
              key={tag}
              type="button"
              className={`tag-chip${chosen.includes(tag) ? ' is-on' : ''}`}
              aria-pressed={chosen.includes(tag)}
              onClick={() => {
                setTagText(
                  (chosen.includes(tag) ? chosen.filter((item) => item !== tag) : [...chosen, tag]).join(', '),
                );
              }}
            >
              {tag}
            </button>
          ))}
        </div>
      )}
      <label className="field">
        <span className="field__name">备注</span>
        <input
          className="input"
          value={note}
          maxLength={200}
          placeholder="一句话，比如用途或到期时间"
          onChange={(event) => {
            setNote(event.target.value);
          }}
        />
      </label>
    </Dialog>
  );
}
