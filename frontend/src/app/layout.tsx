import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Evalu8 · Hackathon Judging",
  description: "A secure workspace for hackathon evaluation and results.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
