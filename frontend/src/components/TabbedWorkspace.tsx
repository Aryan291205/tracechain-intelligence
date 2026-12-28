import React, { useEffect, useState } from 'react';
import { LucideIcon } from 'lucide-react';

export interface TabDef {
  id: string;
  label: string;
  icon: LucideIcon;
  content: React.ReactNode;
}

export function TabbedWorkspace({
  tabs,
  initialTab,
}: {
  tabs: TabDef[];
  initialTab?: string;
}) {
  const [active, setActive] = useState(initialTab || tabs[0].id);

  useEffect(() => {
    if (initialTab && tabs.some((t) => t.id === initialTab)) {
      setActive(initialTab);
    }
  }, [initialTab]);

  const current = tabs.find((t) => t.id === active) || tabs[0];

  return (
    <div className="space-y-4">
      <div className="inline-flex flex-wrap gap-1 rounded-lg border border-borderline bg-panel p-1">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = tab.id === current.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActive(tab.id)}
              className={`inline-flex items-center gap-2 rounded-md px-3.5 py-1.5 text-xs font-medium transition ${
                isActive
                  ? 'bg-cyan-500/15 text-cyan-300 shadow-sm ring-1 ring-cyan-500/30'
                  : 'text-slate-400 hover:bg-surface hover:text-slate-200'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>
      <div>{current.content}</div>
    </div>
  );
}
