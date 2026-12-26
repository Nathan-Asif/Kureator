"use client";

import { useEffect, useState } from "react";

type Result<T> =
  | { status: "ready"; data: T }
  | { status: "error"; error: unknown };

export function useMediaRequest<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [attempt, setAttempt] = useState(0);
  const [completed, setCompleted] = useState<{ load: typeof load; attempt: number; result: Result<T> }>();

  useEffect(() => {
    const controller = new AbortController();
    function finish(result: Result<T>) {
      if (!controller.signal.aborted) setCompleted({ load, attempt, result });
    }
    load(controller.signal).then(
      (data) => finish({ status: "ready", data }),
      (error: unknown) => finish({ status: "error", error }),
    );
    return () => controller.abort();
  }, [load, attempt]);

  return {
    result: completed?.load === load && completed.attempt === attempt ? completed.result : null,
    refresh: () => setAttempt((previous) => previous + 1),
  };
}
