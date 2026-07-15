import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';

export default function History() {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [expandedSession, setExpandedSession] = useState(null);
  const [sessionDetails, setSessionDetails] = useState(null);

  async function loadSessions() {
    setLoading(true);
    try {
      const data = await api.listSessions();
      setSessions(data);
    } catch (err) {
      console.error('Failed to load session history:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSessions();
  }, []);

  const handleExpandRow = async (sessionId) => {
    if (expandedSession === sessionId) {
      setExpandedSession(null);
      setSessionDetails(null);
      return;
    }
    setExpandedSession(sessionId);
    try {
      const details = await api.getSessionStatus(sessionId);
      setSessionDetails(details);
    } catch (err) {
      console.error('Failed to fetch details:', err);
    }
  };

  return (
    <div className="page-container history-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Session History</h1>
          <p className="page-subtitle">Historical records of automated form filling workflows completed on this machine.</p>
        </div>
      </div>

      <GlassCard title="Autofill Sessions Log" icon="📋">
        {loading ? (
          <p>Loading session history...</p>
        ) : sessions.length > 0 ? (
          <div className="sessions-table-wrapper">
            <table className="sessions-table">
              <thead>
                <tr>
                  <th>Session ID</th>
                  <th>Status</th>
                  <th>Progress</th>
                  <th>Completed At</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sessions.map(s => {
                  const isExpanded = expandedSession === s.session_id;
                  return (
                    <React.Fragment key={s.session_id}>
                      <tr className="session-main-row">
                        <td>
                          <div className="session-id-cell">
                            <span className="session-dot dot-green" />
                            <div className="session-id">{s.session_id.substring(0, 12)}...</div>
                          </div>
                        </td>
                        <td>
                          <span className={`status-badge badge-${s.status}`}>{s.status.toUpperCase()}</span>
                        </td>
                        <td>{s.current_step} / {s.total_steps} fields</td>
                        <td>{s.completed_at ? new Date(s.completed_at).toLocaleString() : 'N/A'}</td>
                        <td>
                          <button className="btn-secondary btn-sm" onClick={() => handleExpandRow(s.session_id)}>
                            {isExpanded ? 'Hide Details' : 'View Details'}
                          </button>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="session-expanded-row">
                          <td colSpan={5}>
                            <div className="session-expand-content glass-panel">
                              {sessionDetails ? (
                                <div className="details-grid">
                                  <div className="details-info">
                                    <h4>Form Details</h4>
                                    <p><strong>Title:</strong> {sessionDetails.plan.form_title}</p>
                                    <p><strong>URL:</strong> <a href={sessionDetails.plan.form_url} target="_blank" rel="noreferrer">{sessionDetails.plan.form_url}</a></p>
                                    <p><strong>Avg Confidence:</strong> {Math.round(sessionDetails.plan.estimated_confidence * 100)}%</p>
                                    
                                    <h4 className="margin-top">Steps Executed</h4>
                                    <div className="steps-bullets-list">
                                      {sessionDetails.steps.map(step => (
                                        <div key={step.step_number} className="step-bullet">
                                          <span className={`step-dot dot-${step.status}`} />
                                          <span>Step {step.step_number}: {step.action} '{step.field_label}' → {step.status}</span>
                                        </div>
                                      ))}
                                    </div>
                                  </div>

                                  <div className="details-logs">
                                    <h4>Pipeline Execution Logs</h4>
                                    <div className="logs-scroll-container">
                                      {sessionDetails.logs.map((log, idx) => (
                                        <div className="log-line" key={idx}>{log}</div>
                                      ))}
                                    </div>
                                  </div>
                                </div>
                              ) : (
                                <p>Loading details...</p>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty-state-text">No form-filling sessions executed yet.</p>
        )}
      </GlassCard>
    </div>
  );
}
