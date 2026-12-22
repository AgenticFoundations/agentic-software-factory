import { z } from "zod";

const problemDocument = z.object({
  title: z.string().optional(),
  detail: z.string().optional(),
});

export class ApiError<Problem = unknown> extends Error {
  override readonly name = "ApiError";
  readonly status: number;
  readonly problem: unknown;

  constructor(status: number, message: string, problem?: Problem) {
    super(message);
    this.status = status;
    this.problem = problem;
  }
}

/**
Orval types the error of every generated hook with this export.
*/
export type ErrorType<Problem> = ApiError<Problem>;

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    // Proxies and gateways can fail with a body that is not JSON.
    return undefined;
  }
}

export async function fetchOk(
  url: string,
  options?: RequestInit,
): Promise<Response> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await readJson(response);
    const problem = problemDocument.safeParse(body);
    const message = problem.success
      ? (problem.data.detail ?? problem.data.title)
      : undefined;
    throw new ApiError(
      response.status,
      message ?? `Request failed (HTTP ${String(response.status)}).`,
      body,
    );
  }
  return response;
}

export async function request<T>(
  url: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetchOk(url, options);
  const text = await response.text();
  // A 204 or empty body has nothing to parse; the generated type for those responses is void.
  return (text === "" ? undefined : JSON.parse(text)) as T;
}
