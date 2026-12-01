import type { ReactNode } from "react";
import "./globals.css";

export const metadata = { title: "FraudWatch", description: "Real-time transaction risk monitoring" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
