import "./App.css";
import { Navigate, Route, Routes } from "react-router-dom";
import { Thread } from "@/components/thread";
import Disclaimer from "./components/thread/disclaimer";
import { PrivateRoutes } from "./components/PrivateRoutes";
import ProfilePage from "./pages/ProfilePage";
import SignUpPage from "./pages/SignUpPage";
import { AdminPage, AdminOverview, AdminAgents, AdminUsers, AdminGraphDebug } from "./pages/admin";
import { AdminRoute } from "./components/AdminRoute";
import { useState } from "react";
import { AgentIndexingPoller } from "@/components/AgentIndexingPoller";

function App() {
  const [startupOption, setStartupOption] = useState("none");

  return (
    <>
      <AgentIndexingPoller />
      <Routes>
        <Route path="/signup" element={<SignUpPage />} />
        <Route element={<PrivateRoutes />}>
          <Route path="/me" element={<ProfilePage />} />
          <Route
            path="/"
            element={
              <Thread
                startupOption={startupOption}
                setStartupOption={setStartupOption}
              />
            }
          />
          <Route path="/disclaimer" element={<Disclaimer />} />
          <Route element={<AdminRoute />}>
            <Route path="/admin" element={<AdminPage />}>
              <Route index element={<AdminOverview />} />
              <Route path="agents" element={<AdminAgents />} />
              <Route path="users" element={<AdminUsers />} />
              <Route path="graph-debug" element={<AdminGraphDebug />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/signup" replace />} />
      </Routes>
    </>
  );
}

export default App;
