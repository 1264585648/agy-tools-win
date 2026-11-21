/**
 * [INPUT]
 * - bridge::getBridge (POS: 后端桥入口)
 * - components/ui/Button::Button (POS: 按钮)
 * - components/ui/Icon::Icon (POS: 图标)
 * - domain/format::folderName (POS: 文案格式化)
 * - state/prefs::loadLaunch (POS: 本地偏好)
 * - state/ui::errorMessage, useUi (POS: 界面状态)
 * [OUTPUT]
 * - DirectoryField: 目录选择
 * [POS] 目录选择。新会话的工作目录：手输、系统目录选择器与最近用过的目录；目录固定时只读。
 */

import { useId, useMemo } from 'react';
import { getBridge } from '../../bridge';
import { folderName } from '../../domain/format';
import { loadLaunch } from '../../state/prefs';
import { errorMessage, useUi } from '../../state/ui';
import { Button } from '../ui/Button';
import { Icon } from '../ui/Icon';

const RECENT_SHOWN = 4;

interface DirectoryFieldProps {
  value: string;
  onChange: (value: string) => void;
  locked?: boolean;
}

export function DirectoryField({ value, onChange, locked = false }: DirectoryFieldProps) {
  const inputId = useId();
  const home = useUi((state) => state.home);
  const notify = useUi((state) => state.notify);
  const recent = useMemo(
    () => loadLaunch().recent.filter((dir) => dir !== value).slice(0, RECENT_SHOWN),
    [value],
  );

  const choose = async () => {
    try {
      const chosen = await getBridge().pickDirectory(value === '' ? home : value);
      if (chosen !== null) onChange(chosen);
    } catch (error) {
      notify(errorMessage(error), 'error');
    }
  };

  return (
    <div className="field">
      <label className="field__label" htmlFor={inputId}>
        工作目录
      </label>
      <div className="dir-field">
        <input
          id={inputId}
          className="input input--mono"
          value={value}
          readOnly={locked}
          spellCheck={false}
          autoComplete="off"
          placeholder="例如 /Users/你的名字/项目"
          onChange={(event) => {
            onChange(event.target.value);
          }}
        />
        {!locked && (
          <Button icon={<Icon name="folder" />} onClick={() => void choose()}>
            选择…
          </Button>
        )}
      </div>
      {!locked && recent.length > 0 && (
        <div className="recent" aria-label="最近用过的文件夹">
          {recent.map((dir) => (
            <button
              key={dir}
              type="button"
              className="chip chip--button"
              title={dir}
              onClick={() => {
                onChange(dir);
              }}
            >
              <Icon name="folder" size={12} />
              {folderName(dir)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
