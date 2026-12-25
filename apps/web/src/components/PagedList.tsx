import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import type { JSX, ReactNode } from "react";

import { RetryAlert } from "@/components/RetryAlert";

interface PagedQuery {
  readonly isPending: boolean;
  readonly error: { readonly message: string } | null;
  readonly isFetchNextPageError: boolean;
  readonly hasNextPage: boolean;
  readonly isFetchingNextPage: boolean;
  readonly fetchNextPage: () => Promise<unknown>;
  readonly refetch: () => Promise<unknown>;
}

export function PagedList({
  query,
  loadingLabel,
  moreLabel,
  children,
}: {
  readonly query: PagedQuery;
  readonly loadingLabel: string;
  readonly moreLabel: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <>
      {query.isPending && <LinearProgress aria-label={loadingLabel} />}
      {query.error !== null && (
        <RetryAlert
          message={query.error.message}
          onRetry={() =>
            void (query.isFetchNextPageError
              ? query.fetchNextPage()
              : query.refetch())
          }
        />
      )}
      {children}
      {query.hasNextPage && !query.isFetchNextPageError && (
        <Button
          variant="outlined"
          className="self-center"
          loading={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
        >
          {moreLabel}
        </Button>
      )}
    </>
  );
}
