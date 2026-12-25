import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import type { UseInfiniteQueryResult } from "@tanstack/react-query";
import type { JSX, ReactNode } from "react";

import { RetryAlert } from "@/components/RetryAlert";

type PagedQuery = Pick<
  UseInfiniteQueryResult<unknown, { readonly message: string }>,
  | "isPending"
  | "error"
  | "isFetchNextPageError"
  | "hasNextPage"
  | "isFetchingNextPage"
  | "fetchNextPage"
  | "refetch"
>;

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
