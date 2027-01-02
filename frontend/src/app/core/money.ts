/**
 * An amount in rupees as every practice screen shows it: "₹1,50,000.50", Indian grouping, always two
 * decimals. Screens had formatted it each in their own way ("₹5000.00", "₹150000.50", "₹1,50,000.5",
 * "₹7,500" beside "₹20,099.91").
 */
export function rupees(value: string | number | null | undefined): string {
  const n = Number(value ?? 0);
  const amount = Number.isFinite(n) ? n : 0;
  const text = Math.abs(amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // An amount below zero (an excess received, a credit) is "−₹5,900.00": it used to read "₹-5,900.00".
  return `${amount < 0 && text !== '0.00' ? '−' : ''}₹${text}`;
}
