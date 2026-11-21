/**
 * [INPUT] 无项目内依赖
 * [OUTPUT]
 * - Spinner: 加载指示
 * [POS] 加载指示。加载中的转圈。
 */

export function Spinner() {
  return <span className="spinner" role="progressbar" aria-label="请稍候" />;
}
