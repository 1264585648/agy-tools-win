/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - Icon / IconName: 图标与图标名
 * [POS] 图标。界面用到的全部图标。
 */

const PATHS = {
  plus: 'M8 3v10M3 8h10',
  x: 'M4 4l8 8M12 4l-8 8',
  folder:
    'M2 4.5A1.5 1.5 0 0 1 3.5 3H6l1.5 1.5h5A1.5 1.5 0 0 1 14 6v5.5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 11.5z',
  refresh: 'M13 8a5 5 0 1 1-1.5-3.5M13 3v3h-3',
  check: 'M3 8.5l3.2 3L13 5',
  alert: 'M8 2.5l6 10.5H2zM8 7v3M8 11.6v.01',
  rotate: 'M3 7a5 5 0 0 1 8.7-2.5M13 3v3h-3M13 9a5 5 0 0 1-8.7 2.5M3 13v-3h3',
  chevron: 'M6 3.5L10.5 8 6 12.5',
  external: 'M9 3h4v4M13 3L7.5 8.5M12 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h2.5',
  copy: 'M5.5 5.5h6a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-6a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1zM3.5 10.5v-7a1 1 0 0 1 1-1h6',
  trash: 'M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.5 8.5h6l.5-8.5',
  user: 'M8 8a2.6 2.6 0 1 0 0-5.2 2.6 2.6 0 0 0 0 5.2zM3 13.5c.5-2.5 2.5-3.5 5-3.5s4.5 1 5 3.5',
  terminal: 'M2.5 3.5h11a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1zM4.5 6.5l2 1.5-2 1.5M8 10h3',
  spark: 'M8 2l1.5 4.5L14 8l-4.5 1.5L8 14l-1.5-4.5L2 8l4.5-1.5z',
} as const;

export type IconName = keyof typeof PATHS;

interface IconProps {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 16 }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
