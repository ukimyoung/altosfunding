// 소수점 자릿수 검사. value * 100 처럼 곱해서 비교하면 부동소수점 오차로
// 0.07 * 100 = 7.000000000000001 이 되어 올바른 값도 틀렸다고 나오므로 작은 오차를 허용한다.
export const hasAtMostDecimals = (value: number, digits = 2) => {
  if (!Number.isFinite(value)) return false;
  const scaled = value * 10 ** digits;
  return Math.abs(scaled - Math.round(scaled)) < 1e-6;
};
