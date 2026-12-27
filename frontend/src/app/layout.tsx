import type { Metadata } from "next";
import { Toaster } from "sonner";
import "leaflet/dist/leaflet.css";
import "./globals.css";
import { AuthProvider } from "@/components/AuthContext";
import { HelpChatbot } from "@/components/HelpChatbot";

export const metadata: Metadata = {
  title: "CrisisGrid — AI Disaster Response & Geospatial Intelligence",
  description:
    "Decision-support platform for emergency reporting, AI-assisted triage, satellite hazard intelligence, rescue coordination, and relief shelter management.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="font-sans antialiased bg-ops-bg text-ops-text min-h-screen">
        <AuthProvider>
          {children}
          <HelpChatbot />
          <Toaster
            theme="dark"
            position="top-right"
            toastOptions={{
              style: {
                background: "#0f1627",
                border: "1px solid #2b3a55",
                color: "#f1f5f9",
              },
            }}
          />
        </AuthProvider>
      </body>
    </html>
  );
}
