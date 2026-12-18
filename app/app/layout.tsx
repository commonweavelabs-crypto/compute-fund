import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Shell from "../components/Shell";
import StackBar from "../components/stack-bar";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Compute Fund — fund compute, not promises",
  description: "Patronage crowdfunding for LLM compute. Money in, compute out, public receipts. A CommonWeave Labs project.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable}`}>
      <body><Shell>{children}</Shell><StackBar /></body>
    </html>
  );
}
