import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import StatusBar from './components/StatusBar';
import Dashboard from './pages/Dashboard';
import Memory from './pages/Memory';
import Documents from './pages/Documents';
import Browser from './pages/Browser';
import History from './pages/History';
import Knowledge from './pages/Knowledge';
import Settings from './pages/Settings';
import Logs from './pages/Logs';

export default function App() {
  return (
    <div className="app-layout">
      <Sidebar />
      <div className="app-main">
        <div className="app-content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/memory" element={<Memory />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/browser" element={<Browser />} />
            <Route path="/history" element={<History />} />
            <Route path="/knowledge" element={<Knowledge />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/logs" element={<Logs />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
        <StatusBar />
      </div>
    </div>
  );
}
