import { QueryClient } from "@tanstack/react-query";

/**
 * Single server-state client. SSE events call `invalidateQueries` rather than
 * mutating local state by hand (document 03 §1.3).
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});
