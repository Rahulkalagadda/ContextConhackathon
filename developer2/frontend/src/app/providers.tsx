import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createAppQueryClient } from "@/lib/query-client";

export function AppProviders({
  children,
  client,
}: {
  children: React.ReactNode;
  client?: QueryClient;
}) {
  const [defaultClient] = useState(() => client ?? createAppQueryClient());
  return (
    <QueryClientProvider client={defaultClient}>
      {children}
    </QueryClientProvider>
  );
}
