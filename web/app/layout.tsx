import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Cedar Ridge invoice intake",
  description: "Foundations skeleton for the invoice intake agent.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="bg-stone-50 text-neutral-900 antialiased">{children}</body>
    </html>
  );
}
