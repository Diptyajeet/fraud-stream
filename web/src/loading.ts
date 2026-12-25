// Says what the demo is doing while it loads the model. Always empty with a server.
import { useSyncExternalStore } from "react";

let message = "";
const listeners = new Set<() => void>();

export function setModelLoading(text: string) {
  message = text;
  listeners.forEach((changed) => changed());
}
export const useModelLoading = () =>
  useSyncExternalStore((changed) => { listeners.add(changed); return () => listeners.delete(changed); }, () => message);
