/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - Switch: 开关
 * [POS] 开关。带无障碍标签的开关。
 */

interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  disabled?: boolean;
}

export function Switch({ checked, onChange, label, disabled = false }: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      className="switch"
      onClick={() => {
        onChange(!checked);
      }}
    />
  );
}
