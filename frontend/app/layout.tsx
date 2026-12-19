import type { Metadata } from "next";
import { Fredoka, Nunito } from "next/font/google";
import { MotionConfig } from "motion/react";
import "./globals.css";

const fredoka = Fredoka({
  subsets: ["latin"],
  weight: ["500", "600", "700"],
  variable: "--font-fredoka",
});

const nunito = Nunito({
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
  variable: "--font-nunito",
});

export const metadata: Metadata = {
  title: "MailSquish — Joyful AI Gmail Triage",
  description:
    "Push-driven, queue-worker AI Gmail triage with circuit-breaking LLM failover and tactile jelly controls.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={`${fredoka.variable} ${nunito.variable}`}>
      <body className="font-sans antialiased min-h-screen text-plum">
        <MotionConfig reducedMotion="user">{children}</MotionConfig>
      </body>
    </html>
  );
}
