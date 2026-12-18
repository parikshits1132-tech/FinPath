import { ArrowLeftRight, LayoutList, TrendingDown, TrendingUp } from "lucide-react";

import { Tabs, TabsList, TabsTrigger } from "../ui/tabs";

export type TransactionTab = "all" | "income" | "spending" | "transfers";

const TABS: {
  value: TransactionTab;
  label: string;
  icon: typeof LayoutList;
}[] = [
  { value: "all", label: "All transactions", icon: LayoutList },
  { value: "income", label: "Income", icon: TrendingUp },
  { value: "spending", label: "Spending", icon: TrendingDown },
  { value: "transfers", label: "Transfers", icon: ArrowLeftRight },
];

export function TransactionTabs({
  value,
  onChange,
}: {
  value: TransactionTab;
  onChange: (value: TransactionTab) => void;
}) {
  return (
    <Tabs value={value} onValueChange={(next) => onChange(next as TransactionTab)}>
      <TabsList aria-label="Transaction type" className="ui-transaction-tabs">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          return (
            <TabsTrigger key={tab.value} value={tab.value}>
              <Icon size={14} aria-hidden="true" />
              {tab.label}
            </TabsTrigger>
          );
        })}
      </TabsList>
    </Tabs>
  );
}
