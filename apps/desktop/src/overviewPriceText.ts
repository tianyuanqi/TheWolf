/** 指数点位仅在文字展示时四舍五入到两位；不得用于绘图、比较或金融计算。 */
export function priceText(value: string | null | undefined, group = false): string {
  if (value == null) return "—";
  if (!/^-?\d+(?:\.\d+)?$/.test(value)) throw new Error("指数显示值无效");
  const negative = value.startsWith("-");
  const [whole, fraction = ""] = (negative ? value.slice(1) : value).split(".");
  const digits = fraction.padEnd(3, "0");
  const cents = BigInt(whole) * 100n + BigInt(digits.slice(0, 2)) + (digits[2] >= "5" ? 1n : 0n);
  const integer = (cents / 100n).toString();
  return (negative && cents !== 0n ? "-" : "")
    + (group ? integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",") : integer)
    + "." + (cents % 100n).toString().padStart(2, "0");
}

/** 只为显示换单位，保持与点位相同的十进制舍入。 */
export function scaledText(value: string | null | undefined, scale: number): string {
  if (value == null) return "—";
  const [whole, fraction = ""] = value.split(".");
  const padded = whole.padStart(scale + 1, "0");
  return priceText(padded.slice(0, -scale) + "." + padded.slice(-scale) + fraction, true);
}

export function amountText(value?: string | null): string {
  if (value == null) return "—";
  return value.split(".")[0].length > 12 ? scaledText(value, 12) + " 万亿" : scaledText(value, 8) + " 亿";
}
