import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./contexts/AuthContext";
import { ThemeProvider } from "./contexts/ThemeContext";
import { AppShell } from "./components/layout/AppShell";
import { LandingPage } from "./pages/LandingPage";
import { AuthPage } from "./pages/AuthPage";
import { KnowledgeMapPage } from "./pages/KnowledgeMapPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { DiagnosePage } from "./pages/DiagnosePage";
import { OverviewPage } from "./pages/OverviewPage";
import { MLResearchPage } from "./pages/MLResearchPage";
import { SkillGapAnalyzerPage } from "./pages/SkillGapAnalyzerPage";
import { LearningPathPage } from "./pages/LearningPathPage";
import { RevisionCenterPage } from "./pages/RevisionCenterPage";
import { PracticeLabPage } from "./pages/PracticeLabPage";
import { KnowledgePassportPage } from "./pages/KnowledgePassportPage";
import { PublicVerifyPage } from "./pages/PublicVerifyPage";
import { AssistantPage } from "./pages/AssistantPage";
import { SettingsPage } from "./pages/SettingsPage";

const queryClient = new QueryClient();

export default function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/auth" element={<AuthPage />} />
              <Route path="/verify/:token" element={<PublicVerifyPage />} />
              <Route element={<AppShell />}>
                <Route path="/map" element={<KnowledgeMapPage />} />
                <Route path="/overview" element={<OverviewPage />} />
                <Route path="/onboarding" element={<OnboardingPage />} />
                <Route path="/diagnose" element={<DiagnosePage />} />
                <Route path="/gaps" element={<SkillGapAnalyzerPage />} />
                <Route path="/path" element={<LearningPathPage />} />
                <Route path="/lab" element={<PracticeLabPage />} />
                <Route path="/revision" element={<RevisionCenterPage />} />
                <Route path="/passport" element={<KnowledgePassportPage />} />
                <Route path="/assistant" element={<AssistantPage />} />
                <Route path="/research" element={<MLResearchPage />} />
                <Route path="/settings" element={<SettingsPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
