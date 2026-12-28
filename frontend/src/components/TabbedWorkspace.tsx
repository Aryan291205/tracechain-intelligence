import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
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
  const [searchParams, setSearchParams] = useSearchParams();
  const urlTab = searchParams.get('tab');
  const resolvedInitial =
    urlTab && tabs.some((t) => t.id === urlTab)
      ? urlTab
      : initialTab && tabs.some((t) => t.id === initialTab)
        ? initialTab
        : tabs[0].id;

  const [active, setActive] = useState(resolvedInitial);

  useEffect(() => {
    if (urlTab && tabs.some((t) => t.id === urlTab)) {
      setActive(urlTab);
    } else if (initialTab && tabs.some((t) => t.id === initialTab)) {
      setActive(initialTab);
    }
  }, [urlTab, initialTab]);

  const handleSelect = (id: string) => {
    setActive(id);
    const next = new URLSearchParams(searchParams);
    next.set('tab', id);
    setSearchParams(next, { replace: true });
  };

  const current = tabs.find((t) => t.id === active) || tabs[0];

  return (
    <div className="space-y-5">
      <div className="inline-flex flex-wrap gap-1 rounded-xl border border-borderline/90 bg-panel/90 p-1 shadow-card backdrop-blur-sm">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = tab.id === current.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => handleSelect(tab.id)}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                isActive
                  ? 'bg-gradient-to-r from-cyan-500/20 to-indigo-500/20 text-cyan-200 ring-1 ring-cyan-400/35'
                  : 'text-slate-400 hover:bg-surface/70 hover:text-slate-100'
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${isActive ? 'text-cyan-300' : 'text-slate-500'}`} />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>
      <div>{current.content}</div>
    </div>
  );
}
