import { z } from "zod";

const problem = z.object({ detail: z.string() });

export class ApiError extends Error {
  override readonly name = "ApiError";
  readonly status: number;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

async function problemDetail(response: Response): Promise<string | undefined> {
  try {
    return problem.parse(await response.json()).detail;
  } catch {
    // Proxies and gateways can fail with a body that is not a problem document.
    return undefined;
  }
}

export async function request<T>(
  url: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const detail = await problemDetail(response);
    throw new ApiError(
      response.status,
      detail ?? `Request failed (HTTP ${String(response.status)}).`,
    );
  }
  return (await response.json()) as T;
}
