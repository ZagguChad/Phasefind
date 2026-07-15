import React, { useState, useEffect, useRef } from 'react';
import useWebSocket from '../hooks/useWebSocket';
import GlassCard from '../components/GlassCard';

export default function Logs() {
  const [logs, setLogs] = useState([]);
  const [filterLevel, setFilterLevel] = useState('ALL');
  const logsEndRef = useRef(null);

  // Subscribe to real-time websocket logs
  useWebSocket('log_update', (data) => {
    const timestamp = new Date().toLocaleTimeString();
    setLogs((prev) => [
      ...prev,
      {
        id: Math.random().toString(36).substr(2, 9),
        time: timestamp,
        level: data.level || 'INFO',
        message: data.message
      }
    ]);
  });

  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs]);

  const filteredLogs = logs.filter(log => {
    if (filterLevel === 'ALL') return true;
    return log.level === filterLevel;
  });

  const getLogClass = (level) => {
    switch (level) {
      case 'ERROR': return 'log-error';
      case 'WARNING': return 'log-warning';
      case 'DEBUG': return 'log-debug';
      default: return 'log-info';
    }
  };

  const handleClearLogs = () => {
    setLogs([]);
  };

  return (
    <div className="page-container logs-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Live System Logs</h1>
          <p className="page-subtitle">Inspect the background pipeline execution, browser actions, and local model parameters in real time.</p>
        </div>
        <button className="btn-secondary" onClick={handleClearLogs}>Clear logs</button>
      </div>

      <div className="log-filters-bar glass-panel">
        <span>Filter level:</span>
        <div className="filter-buttons">
          {['ALL', 'INFO', 'DEBUG', 'WARNING', 'ERROR'].map(lvl => (
            <button
              key={lvl}
              className={`filter-btn ${filterLevel === lvl ? 'active' : ''}`}
              onClick={() => setFilterLevel(lvl)}
            >
              {lvl}
            </button>
          ))}
        </div>
      </div>

      <GlassCard title="Real-time Stream" icon="📊" className="full-height-logs-card">
        <div className="logs-terminal-container">
          <div className="logs-terminal-body">
            {filteredLogs.length > 0 ? (
              filteredLogs.map(log => (
                <div className={`log-terminal-line ${getLogClass(log.level)}`} key={log.id}>
                  <span className="log-time">[{log.time}]</span>
                  <span className="log-lvl">[{log.level}]</span>
                  <span className="log-msg">{log.message}</span>
                </div>
              ))
            ) : (
              <div className="terminal-empty-state">No live log outputs yet. System is waiting for requests...</div>
            )}
            <div ref={logsEndRef} />
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
