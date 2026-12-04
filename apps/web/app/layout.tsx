import "./globals.css";
export const metadata = { title: "مُعلّمي", description: "إدارة المعلمين والسناتر", icons: { icon: "/icon.svg" } };
export default function Root({ children }: { children: React.ReactNode }) { return <html lang="ar" dir="rtl"><body>{children}</body></html>; }
