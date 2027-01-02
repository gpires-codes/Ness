import { createRootRoute, Outlet } from "@tanstack/react-router";
import { TanStackRouterDevtools } from "@tanstack/react-router-devtools";

import { ChatSessionProvider } from "@/components/chat/ChatSession";
import { IslandBridge } from "@/components/chat/IslandBridge";
import { DownloadsProvider } from "@/components/downloads/DownloadsProvider";
import { Notifications } from "@/components/Notifications";
import { RemindersProvider } from "@/components/reminders/RemindersProvider";
import { TitleBar } from "@/core/shell/TitleBar";
import { useSetting } from "@/core/settings/SettingsProvider";
import { useSystemIntegration } from "@/core/shell/useSystemIntegration";
import { useLanguage } from "@/core/i18n";
import { isTauri } from "@/core/platform";
import { useTheme } from "@/core/theme";

function RootLayout() {
  useSystemIntegration();
  useTheme(useSetting<string>("theme"));
  useLanguage(useSetting<string>("language"));

  return (
    <div className="app-shell app-backdrop text-foreground">
      <TitleBar title="Ness" />

      <div className="flex-1 app-scrollbar">
        <ChatSessionProvider>
          <RemindersProvider>
            <DownloadsProvider>
              {isTauri && <IslandBridge />}
              {isTauri && <Notifications />}
              <Outlet />
            </DownloadsProvider>
          </RemindersProvider>
        </ChatSessionProvider>
        <TanStackRouterDevtools />
      </div>
    </div>
  );
}

export const Route = createRootRoute({ component: RootLayout });
