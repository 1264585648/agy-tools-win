/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - WaveBars: 运行中三柱律动动画
 * [POS] 运行指示。三根错峰起伏的竖条，用于表示会话或账号正在活跃运行中。
 */

export function WaveBars({
  className,
  label,
  title,
}: {
  className?: string;
  label?: string;
  title?: string;
}) {
  return (
    <span
      className={className ? `wave-bars ${className}` : 'wave-bars'}
      role={label ? 'status' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      title={title}
    >
      <span className="wave-bars__bar" />
      <span className="wave-bars__bar" />
      <span className="wave-bars__bar" />
    </span>
  );
}
