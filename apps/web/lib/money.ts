export const egp = (p: number) => (p / 100).toLocaleString("en", { minimumFractionDigits: p % 100 ? 2 : 0 }) + " ج";
export const STATUS_AR: Record<string, string> = { paid: "مدفوع", unpaid: "غير مدفوع", partial: "جزئي", overdue: "متأخر" };
export const STATUS_CLS: Record<string, string> = { paid: "bg-success/10 text-success", unpaid: "bg-muted/10 text-muted", partial: "bg-warning/10 text-warning", overdue: "bg-danger/10 text-danger" };
