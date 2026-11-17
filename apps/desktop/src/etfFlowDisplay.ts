import type { EtfView } from './etfFlowClient';

/** 格式化服务端十进制结果，缺值与真实零区分；单位转换不产生业务结论。 */
export function etfNumber(value: string | null | undefined, divisor = 1, digits = 2): string {
  if (value === null || value === undefined) return '—';
  const number = Number(value) / divisor;
  if (number === 0) return '0';
  if (Math.abs(number) < 10 ** -digits) return `${number < 0 ? '−' : '+'}<${(10 ** -digits).toFixed(digits)}`;
  return number.toLocaleString('zh-CN', { minimumFractionDigits: digits, maximumFractionDigits: digits });
}
export const etfPercent = (value: string | null | undefined) => value == null ? '—' : etfNumber(value, .01) + '%';
/** 有符号展示仍使用服务原值；正变化显式加号，真实零保持中性。 */
export function etfSignedNumber(value: string | null | undefined, divisor = 1, digits = 2): string {
  const formatted = etfNumber(value, divisor, digits);
  return value != null && Number(value) > 0 && !formatted.startsWith('+') ? '+' + formatted : formatted;
}
export const etfAmount = (value: string | null | undefined) => value == null ? '—' : etfNumber(value, 1e8) + ' 亿元';
export const etfTone = (value: string | null | undefined) => value == null || Number(value) === 0 ? 'm-flat' : Number(value) > 0 ? 'm-up' : 'm-down';
export const etfTime = (value: string | null | undefined) => value ? new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false }) : '未记录';
export const etfState = (state: EtfView['data_status']['state']) => ({ unrecorded: '当时未记录', insufficient: '数据不足',
  parameters_pending: '参数待确认', abnormal_subscription: '异常净申购', abnormal_redemption: '异常净赎回', not_triggered: '未触发异常' })[state];

/** 定稿日期与圆环的紧凑百分数展示，不改变后端数值。 */
export const etfDate = (value: string | null | undefined) => value ? value.replaceAll('-', '.') : '—';
/** 成员表只显示标题中已有的年份和报告类型，不带基金全称。 */
export const etfReportPeriod = (label: string | null | undefined) =>
  label?.match(/\d{4}年(?:年度|中期|半年度|第[一二三四]季度)报告/)?.[0] ?? label ?? '—';
export const etfCompactPercent = (value: string | null | undefined) => value == null ? '—' : Number((Number(value) * 100).toFixed(2)) + '%';

/** 只作十进制换单位和最终四舍五入，避免1.005等原值先转浮点导致错舍入。 */
function roundedDisplay(value: string, divisor: number, digits: number): string {
  const power = Math.log10(divisor);
  if (!Number.isInteger(power)) throw new Error('ETF展示单位必须为10的整数次幂');
  const negative = value.startsWith('-');
  const [integer, fraction = ''] = value.replace(/^-/, '').split('.');
  let magnitude = BigInt(integer + fraction);
  const shift = fraction.length + power - digits;
  if (shift > 0) {
    const scale = 10n ** BigInt(shift);
    magnitude = (magnitude + scale / 2n) / scale;
  } else magnitude *= 10n ** BigInt(-shift);
  const raw = magnitude.toString().padStart(digits + 1, '0');
  const formatted = digits ? raw.slice(0, -digits) + '.' + raw.slice(-digits) : raw;
  return (negative && magnitude !== 0n ? '-' : '') + formatted;
}
/** 主表/图表舍入零使用中性色；旧明细继续使用上方原格式化方法。 */
export function etfViewNumber(value: string | null | undefined, divisor = 1, digits = 2): string {
  return value == null ? '—' : roundedDisplay(value, divisor, digits);
}
export function etfViewSigned(value: string | null | undefined, divisor = 1, digits = 2): string {
  if (value == null) return '—';
  const formatted = roundedDisplay(value, divisor, digits);
  return formatted.startsWith('-') ? '−' + formatted.slice(1) : /[1-9]/.test(formatted) ? '+' + formatted : formatted;
}
export function etfViewTone(value: string | null | undefined, divisor = 1): string {
  if (value == null) return 'm-flat';
  const formatted = roundedDisplay(value, divisor, 2);
  return formatted.startsWith('-') ? 'm-down' : /[1-9]/.test(formatted) ? 'm-up' : 'm-flat';
}
/** 单位按未舍入十进制原值判断，避免接近1亿的数在浮点转换时跨过单位边界。 */
export function etfScaled(value: string | null | undefined, suffix: '份' | '元') {
  if (value == null) return {text:'—',unit:'',tone:'m-flat'};
  const large = value.replace(/^-/, '').split('.')[0].length >= 9;
  const divisor = large ? 1e8 : 1e4;
  return {text:etfViewSigned(value,divisor),unit:(large?'亿':'万')+suffix,tone:etfViewTone(value,divisor)};
}
export function etfScaledText(value: string | null | undefined, suffix: '份' | '元'): string {
  const result = etfScaled(value,suffix);
  return result.text + (result.unit ? ' ' + result.unit : '');
}
export const etfRingPercent = (value: string | null | undefined) => value == null ? '—' : etfViewNumber(value,.01,0)+'%';
