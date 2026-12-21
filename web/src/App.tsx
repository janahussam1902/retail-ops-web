import type { ReactNode } from "react";
import type { PageId } from "../shared/types";
import { AppProvider, useApp } from "./app/store";
import { RangePicker, Shell } from "./components/Shell";
import { Dashboard } from "./pages/Dashboard";
import { Insights } from "./pages/Insights";
import { Pos } from "./pages/Pos";
import { Products } from "./pages/Products";
import { Inventory } from "./pages/Inventory";
import { Purchases } from "./pages/Purchases";
import { Money } from "./pages/Money";
import { Import } from "./pages/Import";
import { Settings } from "./pages/Settings";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { RuntimeGate } from "./api/runtime";

const PAGES: Record<PageId, { view: () => ReactNode; range?: boolean }> = {
  dashboard: { view: () => <Dashboard />, range: true },
  insights: { view: () => <Insights />, range: true },
  money: { view: () => <Money />, range: true },
  pos: { view: () => <Pos /> },
  products: { view: () => <Products /> },
  inventory: { view: () => <Inventory /> },
  purchases: { view: () => <Purchases />, range: true },
  import: { view: () => <Import /> },
  settings: { view: () => <Settings /> },
};

function Screen() {
  const { page, t } = useApp();
  const current = PAGES[page];
  return (
    <Shell toolbar={current.range ? <RangePicker /> : null}>
      <ErrorBoundary resetKey={page} message={t.errors.internal} retry={t.common.retry}>
        {current.view()}
      </ErrorBoundary>
    </Shell>
  );
}

export function App() {
  return (
    <AppProvider>
      <RuntimeGate>
        <Screen />
      </RuntimeGate>
    </AppProvider>
  );
}
