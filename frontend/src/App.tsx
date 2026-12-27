import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { Layout } from './components/Layout';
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

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedRoutes />}>
              <Route path="/" element={<OverviewPage />} />
              <Route path="/cases" element={<CasesPage />} />
              <Route path="/complaints" element={<ComplaintsPage />} />
              <Route path="/wallets" element={<WalletsPage />} />
              <Route path="/transactions" element={<TransactionsPage />} />
              <Route path="/graph" element={<GraphPage />} />
              <Route path="/vasp" element={<VaspPage />} />
              <Route path="/cross-chain" element={<CrossChainPage />} />
              <Route path="/correlations" element={<CorrelationsPage />} />
              <Route path="/assistant" element={<AIAssistantPage />} />
              <Route path="/evidence" element={<EvidencePage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/integrations" element={<IntegrationsPage />} />
              <Route path="/security" element={<SecurityAuditPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
