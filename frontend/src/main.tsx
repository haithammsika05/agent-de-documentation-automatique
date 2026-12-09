import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/layout/Layout";
import { ProjectProvider } from "@/lib/project-context";
import { ThemeProvider } from "@/lib/theme-context";
import { ToastProvider } from "@/lib/toast-context";
import Architecture from "@/pages/Architecture";
import Assistant from "@/pages/Assistant";
import CodeAnalysis from "@/pages/CodeAnalysis";
import CodeExplorer from "@/pages/CodeExplorer";
import DatasetTraining from "@/pages/DatasetTraining";
import Dashboard from "@/pages/Dashboard";
import Documentation from "@/pages/Documentation";
import HistoryPage from "@/pages/History";
import ImportProject from "@/pages/ImportProject";
import Projects from "@/pages/Projects";
import SettingsPage from "@/pages/Settings";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <ToastProvider>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <ProjectProvider>
            <Layout>
              <Routes>
                <Route path="/" element={<Dashboard />} />
                <Route path="/projects" element={<Projects />} />
                <Route path="/import" element={<ImportProject />} />
                <Route path="/explorer" element={<CodeExplorer />} />
                <Route path="/analysis" element={<CodeAnalysis />} />
                <Route path="/architecture" element={<Architecture />} />
                <Route path="/documentation" element={<Documentation />} />
                <Route path="/assistant" element={<Assistant />} />
                <Route path="/training" element={<DatasetTraining />} />
                <Route path="/history" element={<HistoryPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="*" element={<Dashboard />} />
              </Routes>
            </Layout>
          </ProjectProvider>
        </BrowserRouter>
      </ToastProvider>
    </ThemeProvider>
  </StrictMode>,
);
