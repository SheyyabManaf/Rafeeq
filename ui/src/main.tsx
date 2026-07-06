import "./index.css";
import App from "./App.tsx";
import { createRoot } from "react-dom/client";
import { StreamProvider } from "./providers/Stream.tsx";
import { ThreadProvider } from "./providers/Thread.tsx";
import { AuthProvider } from "./providers/Auth.tsx";
import { AppInsightsProvider } from "./providers/AppInsights.tsx";
import { Toaster } from "@/components/ui/sonner";
import { NuqsAdapter } from "nuqs/adapters/react-router/v6";
import { BrowserRouter } from "react-router-dom";
import { MsalProvider } from "@azure/msal-react";
import { initAuth } from "./lib/initAuth.ts";

(async () => {
  const msalInstance = await initAuth();

  createRoot(document.getElementById("root")!).render(
    <MsalProvider instance={msalInstance}>
      <AuthProvider>
        <AppInsightsProvider>
          <BrowserRouter>
            <NuqsAdapter>
              <ThreadProvider>
                <StreamProvider>
                  <App />
                </StreamProvider>
              </ThreadProvider>
              <Toaster />
            </NuqsAdapter>
          </BrowserRouter>
        </AppInsightsProvider>
      </AuthProvider>
    </MsalProvider>,
  );
})();
