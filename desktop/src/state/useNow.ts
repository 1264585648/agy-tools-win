/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - useNow: 当前时间的 React 钩子
 * [POS] 当前时间钩子。按间隔刷新的当前时间，让「5 分钟前」与倒计时保持准确。
 */

import { useEffect, useState } from 'react';

/** The current time, refreshed so that "5 minutes ago" and countdowns stay right. */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
    }, intervalMs);
    return () => {
      clearInterval(timer);
    };
  }, [intervalMs]);
  return now;
}
