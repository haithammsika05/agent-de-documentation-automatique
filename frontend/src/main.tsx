import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "@/components/layout/Layout";
import { ProjectProvider } from "@/lib/project-context";
import Dashboard from "@/pages/Dashboard";
import Projects from "@/pages/Projects";
import CodeAnalysis from "@/pages/CodeAnalysis";
import Documentation from "@/pages/Documentation";
import ApiExplorer from "@/pages/ApiExplorer";
import Architecture from "@/pages/Architecture";
import Drift from "@/pages/Drift";
import DatasetManager from "@/pages/DatasetManager";
import Llm from "@/pages/Llm";
import FineTuning from "@/pages/FineTuning";
import Evaluation from "@/pages/Evaluation";
import HistoryPage from "@/pages/History";
import SettingsPage from "@/pages/Settings";
import "./index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ProjectProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/projects" element={<Projects />} />
            <Route path="/analysis" element={<CodeAnalysis />} />
            <Route path="/documentation" element={<Documentation />} />
            <Route path="/api-explorer" element={<ApiExplorer />} />
            <Route path="/architecture" element={<Architecture />} />
            <Route path="/drift" element={<Drift />} />
            <Route path="/dataset" element={<DatasetManager />} />
            <Route path="/llm" element={<Llm />} />
            <Route path="/fine-tuning" element={<FineTuning />} />
            <Route path="/evaluation" element={<Evaluation />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Dashboard />} />
          </Routes>
        </Layout>
      </ProjectProvider>
    </BrowserRouter>
  </StrictMode>,
);
