import type { ErrorComponentProps, ToPathOption } from "@tanstack/react-router";
import { useRouter } from "@tanstack/react-router";
import type { JSX } from "react";

import { AppBreadcrumb } from "@/components/AppBreadcrumb";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";
import { RetryAlert } from "@/components/RetryAlert";

export function RouteError({
  title,
  root,
  ...properties
}: ErrorComponentProps & {
  readonly title: string;
  readonly root?: { label: string; to: ToPathOption };
}): JSX.Element {
  const router = useRouter();
  return (
    <PageSurface>
      <div className="flex flex-col gap-1">
        {root !== undefined && <AppBreadcrumb root={root} />}
        <PageHeading title={title} />
      </div>
      <RetryAlert
        message={
          properties.error instanceof Error
            ? properties.error.message
            : String(properties.error)
        }
        onRetry={() => void router.invalidate()}
      />
    </PageSurface>
  );
}
