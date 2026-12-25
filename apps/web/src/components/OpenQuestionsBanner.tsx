import Alert from "@mui/material/Alert";
import type { JSX } from "react";

import { useListQuestions } from "@/api/generated/runtime";

// The product manager also opens questions in runs outside this chat, so the count is checked again now and then.
const REFRESH_MS = 30_000;

export function OpenQuestionsBanner({
  projectId,
}: {
  readonly projectId: string;
}): JSX.Element | null {
  const questions = useListQuestions(projectId, {
    query: { refetchInterval: REFRESH_MS },
  });
  // A hint only: while it loads or can't load, the chat goes on without it.
  const count = questions.data?.items.length ?? 0;
  if (count === 0) return null;
  return (
    <Alert severity="info" className="mx-2">
      {count === 1
        ? "1 question is waiting for you."
        : `${String(count)} questions are waiting for you.`}{" "}
      Ask about them here when you're ready.
    </Alert>
  );
}
