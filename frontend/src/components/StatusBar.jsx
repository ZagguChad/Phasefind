import React, { useState, useEffect } from 'react';
import useWebSocket from '../hooks/useWebSocket';
import { api } from '../services/api';

/**
 * Bottom status bar component for POMpil agent dashboard.
 */
export default function StatusBar() {
  const [ollamaStatus, setOllamaStatus] = useState('checking');
  const [agentStatus, setAgentStatus] = useState('idle');
  const [activeTask, setActiveTask] = useState('All systems nominal');

  // Listen to connection changes from websocket
  const { status: wsConnectionStatus } = useWebSocket('connection_change', (data) => {
    // Optionally trigger something on connection
  });

  // Track progress status to update active task
  useWebSocket('form_progress', (data) => {
    if (data.status === 'completed') {
      setAgentStatus('idle');
      setActiveTask('Form filling completed.');
    } else if (data.status === 'waiting_approval') {
      setAgentStatus('waiting');
      setActiveTask('Awaiting safety approval before submit.');
    } else if (data.status === 'filling' || data.status === 'submitting') {
      setAgentStatus('busy');
      setActiveTask(`Processing field ${data.current_step}/${data.total_steps}`);
    }
  });

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const health = await api.healthCheck();
        setOllamaStatus(health.services.ollama === 'running' ? 'online' : 'offline');
      } catch (err) {
        setOllamaStatus('offline');
      }
    };
    checkHealth();
    const interval = setInterval(checkHealth, 10000);
    return () => clearInterval(interval);
  }, []);

  return (
    <footer className="status-bar">
      <div className="status-item">
        <span className={`status-dot dot-${wsConnectionStatus === 'connected' ? 'green' : 'red'}`} />
        <span>Agent Core: {wsConnectionStatus === 'connected' ? 'Connected' : 'Offline'}</span>
      </div>
      
      <div className="status-item">
        <span className={`status-dot dot-${ollamaStatus === 'online' ? 'green' : 'red'}`} />
        <span>Ollama (Qwen3): {ollamaStatus === 'online' ? 'Online' : 'Offline'}</span>
      </div>

      <div className="status-item task-status">
        <span className={`status-badge badge-${agentStatus}`}>
          {agentStatus.toUpperCase()}
        </span>
        <span className="task-text">{activeTask}</span>
      </div>

      <div className="status-item version-info">
        <span>v0.1.0 (Local-First)</span>
      </div>
    </footer>
  );
}
