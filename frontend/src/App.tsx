import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  FileText,
  FolderKanban,
  GitBranch,
  Link2,
  Lock,
  Network,
  Search,
  Server,
  Shield,
  ShieldAlert,
  Wallet,
} from 'lucide-react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { Layout } from './components/Layout';
import { TabbedWorkspace } from './components/TabbedWorkspace';
import { LoginPage } from './pages/LoginPage';
import { OverviewPage } from './pages/OverviewPage';
import { CasesPage } from './pages/CasesPage';
import { ComplaintsPage } from './pages/ComplaintsPage';
import { WalletsPage } from './pages/WalletsPage';
import { TransactionsPage } from './pages/TransactionsPage';
import { GraphPage } from './pages/GraphPage';
import { CorrelationsPage, CrossChainPage, VaspPage } from './pages/IntelPages';
import { AIAssistantPage } from './pages/AIAssistantPage';
import { EvidencePage, ReportsPage } from './pages/EvidenceReportsPage';
import { IntegrationsPage, SecurityAuditPage } from './pages/IntegrationsSecurityPage';

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
});

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-obsidian text-sm text-slate-400">
        Verifying session...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}

function InvestigationsHub({ tab = 'cases' }: { tab?: string }) {
  return (
    <TabbedWorkspace
      initialTab={tab}
      tabs={[
        { id: 'cases', label: 'Cases', icon: FolderKanban, content: <CasesPage /> },
        { id: 'complaints', label: 'Complaint Intake', icon: FileText, content: <ComplaintsPage /> },
        { id: 'related', label: 'Related Cases', icon: Link2, content: <CorrelationsPage /> },
      ]}
    />
  );
}

function TracingHub({ tab = 'wallets' }: { tab?: string }) {
  return (
    <TabbedWorkspace
      initialTab={tab}
      tabs={[
        { id: 'wallets', label: 'Wallets', icon: Wallet, content: <WalletsPage /> },
        { id: 'transactions', label: 'Transactions', icon: Search, content: <TransactionsPage /> },
        { id: 'graph', label: 'Fund Flow Graph', icon: Network, content: <GraphPage /> },
      ]}
    />
  );
}

function AttributionHub({ tab = 'exchanges' }: { tab?: string }) {
  return (
    <TabbedWorkspace
      initialTab={tab}
      tabs={[
        { id: 'exchanges', label: 'Exchanges & Services', icon: Shield, content: <VaspPage /> },
        { id: 'cross-chain', label: 'Cross-Chain', icon: GitBranch, content: <CrossChainPage /> },
      ]}
    />
  );
}

function EvidenceHub({ tab = 'vault' }: { tab?: string }) {
  return (
    <TabbedWorkspace
      initialTab={tab}
      tabs={[
        { id: 'vault', label: 'Evidence Vault', icon: Lock, content: <EvidencePage /> },
        { id: 'reports', label: 'Reports', icon: FileText, content: <ReportsPage /> },
      ]}
    />
  );
}

function SystemHub({ tab = 'integrations' }: { tab?: string }) {
  return (
    <TabbedWorkspace
      initialTab={tab}
      tabs={[
        { id: 'integrations', label: 'Integrations', icon: Server, content: <IntegrationsPage /> },
        { id: 'security', label: 'Security & Log', icon: ShieldAlert, content: <SecurityAuditPage /> },
      ]}
    />
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedRoutes />}>
              <Route path="/" element={<OverviewPage />} />

              {/* Primary 7 grouped workspaces */}
              <Route path="/investigations" element={<InvestigationsHub />} />
              <Route path="/tracing" element={<TracingHub />} />
              <Route path="/attribution" element={<AttributionHub />} />
              <Route path="/assistant" element={<AIAssistantPage />} />
              <Route path="/evidence" element={<EvidenceHub />} />
              <Route path="/system" element={<SystemHub />} />

              {/* Backward-compatible deep links opening the matching tab */}
              <Route path="/cases" element={<InvestigationsHub tab="cases" />} />
              <Route path="/complaints" element={<InvestigationsHub tab="complaints" />} />
              <Route path="/correlations" element={<InvestigationsHub tab="related" />} />
              <Route path="/wallets" element={<TracingHub tab="wallets" />} />
              <Route path="/transactions" element={<TracingHub tab="transactions" />} />
              <Route path="/graph" element={<TracingHub tab="graph" />} />
              <Route path="/vasp" element={<AttributionHub tab="exchanges" />} />
              <Route path="/cross-chain" element={<AttributionHub tab="cross-chain" />} />
              <Route path="/reports" element={<EvidenceHub tab="reports" />} />
              <Route path="/integrations" element={<SystemHub tab="integrations" />} />
              <Route path="/security" element={<SystemHub tab="security" />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
