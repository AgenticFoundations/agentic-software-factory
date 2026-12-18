import Alert from "@mui/material/Alert";
import type { UseMutationResult } from "@tanstack/react-query";
import type { JSX } from "react";

export function MutationError<TData, TError extends Error, TVariables>({
  mutation,
  className,
}: {
  readonly mutation: UseMutationResult<TData, TError, TVariables>;
  readonly className?: string;
}): JSX.Element | null {
  if (!mutation.isError) return null;
  return (
    <Alert severity="error" className={className}>
      {mutation.error.message}
    </Alert>
  );
}
