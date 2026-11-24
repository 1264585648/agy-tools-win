/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - BrandMark: 应用品牌徽标
 * [POS] 应用品牌徽标。与桌面图标同源的「黑曜石轨道星芒」矢量标志，用于空状态引导等品牌展示位。
 */

import { useId } from 'react';

/** Obsidian orbital-prism emblem matching the macOS app icon. */
export function BrandMark({ size = 88 }: { size?: number }) {
  const uid = useId().replace(/:/g, '');
  const id = (name: string) => `${uid}-${name}`;

  return (
    <svg
      className="empty-stage__mark"
      width={size}
      height={size}
      viewBox="0 0 1024 1024"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <radialGradient id={id('bg')} cx="46%" cy="32%" r="76%">
          <stop offset="0%" stopColor="#1b2338" />
          <stop offset="38%" stopColor="#121726" />
          <stop offset="72%" stopColor="#0c101b" />
          <stop offset="100%" stopColor="#070910" />
        </radialGradient>
        <radialGradient id={id('bloom')} cx="50%" cy="40%" r="54%">
          <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.24" />
          <stop offset="45%" stopColor="#6366f1" stopOpacity="0.11" />
          <stop offset="100%" stopColor="#070910" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id('rim')} x1="512" y1="60" x2="512" y2="964" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.38" />
          <stop offset="26%" stopColor="#bae6fd" stopOpacity="0.15" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.05" />
        </linearGradient>
        <linearGradient id={id('cyan')} x1="292.4" y1="665.7" x2="711.1" y2="312.8" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#67e8f9" />
          <stop offset="45%" stopColor="#e0f2fe" />
          <stop offset="82%" stopColor="#38bdf8" />
          <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0.35" />
        </linearGradient>
        <linearGradient id={id('gold')} x1="775.9" y1="465.5" x2="411.6" y2="760.5" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#818cf8" stopOpacity="0.22" />
          <stop offset="45%" stopColor="#38bdf8" stopOpacity="0.65" />
          <stop offset="88%" stopColor="#fbbf24" stopOpacity="0.92" />
          <stop offset="100%" stopColor="#fde68a" />
        </linearGradient>
        <linearGradient id={id('left')} x1="360" y1="248" x2="512" y2="672" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="60%" stopColor="#e2e8f0" />
          <stop offset="100%" stopColor="#94a3b8" />
        </linearGradient>
        <linearGradient id={id('right')} x1="512" y1="248" x2="664" y2="672" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#f8fafc" />
          <stop offset="52%" stopColor="#bae6fd" />
          <stop offset="100%" stopColor="#38bdf8" />
        </linearGradient>
        <linearGradient id={id('star')} x1="512" y1="496" x2="512" y2="610" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" />
          <stop offset="100%" stopColor="#7dd3fc" />
        </linearGradient>
        <radialGradient id={id('goldOrb')} cx="36%" cy="34%" r="66%">
          <stop offset="0%" stopColor="#fef9c3" />
          <stop offset="42%" stopColor="#fbbf24" />
          <stop offset="100%" stopColor="#d97706" />
        </radialGradient>
        <radialGradient id={id('cyanOrb')} cx="36%" cy="34%" r="66%">
          <stop offset="0%" stopColor="#ecfeff" />
          <stop offset="48%" stopColor="#2dd4bf" />
          <stop offset="100%" stopColor="#0284c7" />
        </radialGradient>
      </defs>

      <rect x="60" y="60" width="904" height="904" rx="206" fill={`url(#${id('bg')})`} />
      <rect x="60" y="60" width="904" height="904" rx="206" fill={`url(#${id('bloom')})`} />
      <circle cx="512" cy="512" r="340" stroke="#ffffff" strokeOpacity="0.045" strokeWidth="2" />
      <circle
        cx="512"
        cy="512"
        r="204"
        stroke="#38bdf8"
        strokeOpacity="0.075"
        strokeWidth="1.5"
        strokeDasharray="6 10"
      />
      <rect x="61.5" y="61.5" width="901" height="901" rx="204.5" stroke={`url(#${id('rim')})`} strokeWidth="3" />

      <path
        d="M 292.4 665.7 A 268 268 0 0 1 711.1 312.8"
        stroke={`url(#${id('cyan')})`}
        strokeWidth="20"
        strokeLinecap="round"
      />
      <path
        d="M 775.9 465.5 A 268 268 0 0 1 411.6 760.5"
        stroke={`url(#${id('gold')})`}
        strokeWidth="18"
        strokeLinecap="round"
      />

      <path d="M 512 246 L 342 674 L 418 674 L 512 406 Z" fill={`url(#${id('left')})`} />
      <path d="M 512 246 L 682 674 L 606 674 L 512 406 Z" fill={`url(#${id('right')})`} />

      <path
        d="M 512 496 C 516.5 535, 526.5 546, 554 553 C 526.5 560, 516.5 571, 512 610 C 507.5 571, 497.5 560, 470 553 C 497.5 546, 507.5 535, 512 496 Z"
        fill={`url(#${id('star')})`}
      />

      <circle
        cx="711.1"
        cy="312.8"
        r="27"
        fill={`url(#${id('goldOrb')})`}
        stroke="#fef3c7"
        strokeOpacity="0.65"
        strokeWidth="2"
      />
      <circle
        cx="292.4"
        cy="665.7"
        r="19"
        fill={`url(#${id('cyanOrb')})`}
        stroke="#ecfeff"
        strokeOpacity="0.6"
        strokeWidth="2"
      />
    </svg>
  );
}
