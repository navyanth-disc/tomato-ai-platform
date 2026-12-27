import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Providers } from "../orchestration/Providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tomato AI Platform — Admin Control Plane",
  description: "Internal LLM Gateway & LLMOps Control Plane",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}

