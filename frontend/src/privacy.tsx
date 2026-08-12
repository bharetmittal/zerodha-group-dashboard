import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";

/** Privacy mode ("hide amounts") -- masks anything that reveals how much
 * money is in these accounts, for screen-sharing or reading the dashboard
 * in public. Deliberately does NOT mask percentages, prices/NAVs, sector
 * names or counts: those are either public market data or the part that's
 * still useful to look at when the rupee figures are hidden.
 *
 * Purely cosmetic and client-side -- the API still returns real values, so
 * this is a shoulder-surfing guard, not an access control.
 */

const STORAGE_KEY = "hideAmounts";
const MASK = "••••••";

interface PrivacyValue {
  hidden: boolean;
  toggle: () => void;
  /** Formats a rupee amount, or masks it when privacy mode is on. */
  inr: (n: number) => string;
  /** Passes an already-formatted string through, or masks it. */
  mask: (value: string) => string;
}

const PrivacyContext = createContext<PrivacyValue | null>(null);

export function PrivacyProvider({ children }: { children: ReactNode }) {
  const [hidden, setHidden] = useState(() => localStorage.getItem(STORAGE_KEY) === "true");

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, String(hidden));
  }, [hidden]);

  const toggle = useCallback(() => setHidden((h) => !h), []);

  const value = useMemo<PrivacyValue>(
    () => ({
      hidden,
      toggle,
      inr: (n: number) => (hidden ? MASK : n.toLocaleString("en-IN", { maximumFractionDigits: 2 })),
      mask: (v: string) => (hidden ? MASK : v),
    }),
    [hidden, toggle]
  );

  return <PrivacyContext.Provider value={value}>{children}</PrivacyContext.Provider>;
}

export function usePrivacy(): PrivacyValue {
  const ctx = useContext(PrivacyContext);
  if (!ctx) throw new Error("usePrivacy must be used inside a PrivacyProvider");
  return ctx;
}
