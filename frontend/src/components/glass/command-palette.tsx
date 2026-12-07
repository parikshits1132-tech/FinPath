import { Command, CornerDownLeft, Plus, Search, Upload } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import { ALL_NAV_ITEMS } from "../../app/navigation";
import { cn } from "../../lib/cn";
import { Dialog, DialogContent, DialogTitle } from "../ui/dialog";

interface QuickAction {
  id: string;
  label: string;
  hint: string;
  to: string;
  icon: typeof Plus;
}

const QUICK_ACTIONS: QuickAction[] = [
  {
    id: "new-tx",
    label: "Record new transaction",
    hint: "Quick entry",
    to: "/transactions?new=1",
    icon: Plus,
  },
  {
    id: "import-csv",
    label: "Import bank statement",
    hint: "CSV / XLSX",
    to: "/imports",
    icon: Upload,
  },
];

export function GlassCommandPalette({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setActiveIndex(0);
    }
  }, [open]);

  const entries = useMemo(() => {
    const q = query.trim().toLowerCase();
    const navEntries = ALL_NAV_ITEMS.map((item) => ({
      id: `nav-${item.to}`,
      label: item.label,
      hint: item.hint,
      to: item.to,
      group: "Modules",
      icon: item.icon,
    }));
    const actionEntries = QUICK_ACTIONS.map((action) => ({
      ...action,
      group: "Quick actions",
    }));
    const combined = [...actionEntries, ...navEntries];
    if (!q) return combined;
    return combined.filter(
      (entry) =>
        entry.label.toLowerCase().includes(q) || entry.hint.toLowerCase().includes(q),
    );
  }, [query]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query]);

  function selectEntry(to: string) {
    onOpenChange(false);
    navigate(to);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="glass-surface ui-command-dialog">
        <DialogTitle className="visually-hidden">Command palette</DialogTitle>
        <div className="ui-command-input-wrap">
          <Search size={16} aria-hidden="true" />
          <input
            autoFocus
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (entries.length === 0) return;
              if (event.key === "ArrowDown") {
                event.preventDefault();
                setActiveIndex((prev) => (prev + 1) % entries.length);
              } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActiveIndex((prev) => (prev - 1 + entries.length) % entries.length);
              } else if (event.key === "Enter") {
                event.preventDefault();
                const target = entries[activeIndex] ?? entries[0];
                if (target) selectEntry(target.to);
              }
            }}
            placeholder="Jump to a module or action…"
            aria-label="Jump to a module or action"
            className="ui-command-input"
          />
          <kbd className="ui-kbd">ESC</kbd>
        </div>

        <div className="ui-command-list" role="listbox" aria-label="Navigation results">
          {entries.length === 0 ? (
            <p className="ui-command-empty">No matching modules or actions.</p>
          ) : (
            entries.map((entry, index) => {
              const Icon = entry.icon;
              const selected = index === activeIndex;
              return (
                <button
                  key={entry.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  className={cn("ui-command-item", selected && "ui-command-item-active")}
                  onMouseEnter={() => setActiveIndex(index)}
                  onClick={() => selectEntry(entry.to)}
                >
                  <span className="ui-command-item-icon" aria-hidden="true">
                    <Icon size={15} />
                  </span>
                  <span className="ui-command-item-text">
                    <strong>{entry.label}</strong>
                    <small>{entry.hint}</small>
                  </span>
                  <span className="ui-command-item-meta">
                    <span>{entry.group}</span>
                    {selected && <CornerDownLeft size={13} aria-hidden="true" />}
                  </span>
                </button>
              );
            })
          )}
        </div>

        <div className="ui-command-footer">
          <span>
            <Command size={12} aria-hidden="true" /> K to toggle
          </span>
          <span>↑↓ navigate · ↵ open</span>
        </div>
      </DialogContent>
    </Dialog>
  );
}
