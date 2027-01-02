const METHODS: Record<string, string> = {
  bank_transfer: 'Bank transfer', upi: 'UPI', cheque: 'Cheque', cash: 'Cash', card: 'Card',
  razorpay: 'Online payment', mock: 'Online payment',
};

/** A receipt's method as a person reads it: "Bank transfer", not the stored "bank_transfer". */
export function paymentMethod(code: string | null | undefined): string {
  return code ? METHODS[code] ?? code.replace(/_/g, ' ') : '';
}
