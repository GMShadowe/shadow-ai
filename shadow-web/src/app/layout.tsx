import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

const geist = localFont({
  src: "./fonts/Geist-Variable.woff2",
  variable: "--font-geist",
  weight: "100 900",
  display: "swap",
});

const geistMono = localFont({
  src: "./fonts/GeistMono-Variable.woff2",
  variable: "--font-geist-mono",
  weight: "100 900",
  display: "swap",
});

const geistSerif = localFont({
  src: "./fonts/GeistSerif-Regular.woff2",
  variable: "--font-geist-serif",
  weight: "400",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Shadow: own your data",
  description:
    "Shadow is an AI assistant that runs on your computer. Your chats, files and memories stay on it. Join the waitlist.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geist.variable} ${geistMono.variable} ${geistSerif.variable} overscroll-none bg-charcoal antialiased`}
    >
      <body className="min-h-dvh bg-charcoal">{children}</body>
    </html>
  );
}
