import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import useWebSocket from '../hooks/useWebSocket';
import GlassCard from '../components/GlassCard';
import Modal from '../components/Modal';

export default function Browser() {
  const [url, setUrl] = useState('');
  const [browserStatus, setBrowserStatus] = useState(null);
  const [screenshot, setScreenshot] = useState('');
  const [navigating, setNavigating] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [logs, setLogs] = useState([]);
  
  // Active session and plan
  const [activeSession, setActiveSession] = useState(null);
  const [activePlan, setActivePlan] = useState(null);
  const [reviewId, setReviewId] = useState(null);
  const [reviewData, setReviewData] = useState(null);
  const [isReviewOpen, setIsReviewOpen] = useState(false);
  const [modifiedAnswers, setModifiedAnswers] = useState({});

  const logsEndRef = useRef(null);

  // Load status on mount
  useEffect(() => {
    async function loadStatus() {
      try {
        const status = await api.getBrowserStatus();
        setBrowserStatus(status);
        if (status.screenshot_base64) {
          setScreenshot(status.screenshot_base64);
        }
        if (status.url) {
          setUrl(status.url);
        }
      } catch (err) {
        console.error('Failed to load browser status:', err);
      }
    }
    loadStatus();
  }, []);

  // Auto-scroll logs
  useEffect(() => {
    if (logsEndRef.current) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs]);

  // WebSocket subscriptions
  useWebSocket('connection_change', (data) => {
    // WebSocket connected
  });

  useWebSocket('log_update', (data) => {
    const timestamp = new Date().toLocaleTimeString();
    setLogs((prev) => [...prev, `[${timestamp}] ${data.message}`]);
  });

  useWebSocket('form_progress', (data) => {
    setActiveSession(data);
    if (data.logs && data.logs.length > 0) {
      setLogs(data.logs);
    }
    if (data.status === 'completed' || data.status === 'cancelled') {
      // Reload screenshot when session terminates
      setTimeout(refreshScreenshot, 1000);
    }
  });

  useWebSocket('review_ready', async (data) => {
    setReviewId(data.review_id);
    try {
      const review = await api.getReview(data.review_id);
      setReviewData(review);
      
      // Initialize modified answers
      const answersMap = {};
      review.answers.forEach(a => {
        answersMap[a.field_id] = a.proposed_answer;
      });
      setModifiedAnswers(answersMap);
      setIsReviewOpen(true);
    } catch (err) {
      console.error('Failed to load review data:', err);
    }
  });

  const refreshScreenshot = async () => {
    try {
      const status = await api.getBrowserStatus();
      setBrowserStatus(status);
      if (status.screenshot_base64) {
        setScreenshot(status.screenshot_base64);
      }
    } catch (err) {
      console.error('Failed to refresh screenshot:', err);
    }
  };

  const handleLaunch = async () => {
    try {
      await api.launchBrowser();
      const status = await api.getBrowserStatus();
      setBrowserStatus(status);
      if (status.screenshot_base64) setScreenshot(status.screenshot_base64);
    } catch (err) {
      alert(`Launch failed: ${err.message}`);
    }
  };

  const handleNavigate = async (e) => {
    e.preventDefault();
    if (!url.trim()) return;

    setNavigating(true);
    setLogs([]);
    try {
      const res = await api.navigateBrowser(url.trim());
      setScreenshot(res.screenshot);
      setBrowserStatus({
        url: res.url,
        title: res.title,
        is_alive: true,
        is_loading: false
      });
    } catch (err) {
      alert(`Navigation failed: ${err.message}`);
    } finally {
      setNavigating(false);
    }
  };

  const handleCreatePlan = async () => {
    setPlanning(true);
    setLogs([]);
    try {
      const plan = await api.createPlan(url);
      setActivePlan(plan);
      
      // Auto execute plan since we have resolutions
      const session = await api.executePlan(plan.plan_id);
      setActiveSession(session);
    } catch (err) {
      alert(`Planning failed: ${err.message}`);
    } finally {
      setPlanning(false);
    }
  };

  const handleAnswerChange = (fieldId, value) => {
    setModifiedAnswers(prev => ({
      ...prev,
      [fieldId]: value
    }));
  };

  const handleApprove = async () => {
    try {
      // 1. Submit modifications first
      await api.modifyReview(reviewId, modifiedAnswers);
      // 2. Approve submission
      await api.approveReview(reviewId);
      setIsReviewOpen(false);
      alert('Form submission approved and triggered.');
      setTimeout(refreshScreenshot, 2000);
    } catch (err) {
      alert(`Approval failed: ${err.message}`);
    }
  };

  const handleReject = async () => {
    try {
      await api.rejectReview(reviewId, 'User rejected the review summary.');
      setIsReviewOpen(false);
      alert('Form submission cancelled.');
      setTimeout(refreshScreenshot, 1000);
    } catch (err) {
      alert(`Rejection failed: ${err.message}`);
    }
  };

  const handleCancelSession = async () => {
    if (!activeSession) return;
    try {
      await api.cancelSession(activeSession.session_id);
      setActiveSession(null);
    } catch (err) {
      alert(`Failed to cancel session: ${err.message}`);
    }
  };

  return (
    <div className="page-container browser-page">
      <div className="browser-header">
        <form onSubmit={handleNavigate} className="url-bar-form">
          <input
            type="text"
            className="url-input"
            placeholder="Enter form URL (e.g. Google Forms, Microsoft Forms)..."
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <button type="submit" className="btn-secondary" disabled={navigating}>
            {navigating ? '🌐 Loading...' : 'Go'}
          </button>
        </form>
        
        {browserStatus?.is_alive ? (
          <button 
            className="btn-primary" 
            onClick={handleCreatePlan}
            disabled={planning || activeSession?.status === 'filling'}
          >
            {planning ? '🧠 Reasoning...' : '⚡ Autofill Form'}
          </button>
        ) : (
          <button className="btn-primary" onClick={handleLaunch}>
            🔌 Launch Playwright Browser
          </button>
        )}
      </div>

      <div className="browser-content-grid">
        <div className="browser-screenshot-column">
          <GlassCard title={browserStatus?.title || 'No Webpage Loaded'} icon="🖼️">
            <div className="screenshot-wrapper">
              {screenshot ? (
                <img 
                  src={`data:image/png;base64,${screenshot}`} 
                  alt="Live Browser View" 
                  className="live-screenshot"
                />
              ) : (
                <div className="screenshot-empty-state">
                  <p>Browser is offline. Enter a URL and click Go, or Launch Browser.</p>
                </div>
              )}
            </div>
          </GlassCard>
        </div>

        <div className="browser-status-column">
          <GlassCard title="Execution Status" icon="🤖">
            {activeSession ? (
              <div className="execution-status-panel">
                <div className="status-progress-wrapper">
                  <span className="status-label">Agent State:</span>
                  <span className={`status-badge badge-${activeSession.status}`}>
                    {activeSession.status.toUpperCase()}
                  </span>
                </div>
                
                {activeSession.total_steps > 0 && (
                  <div className="progress-bar-group">
                    <div className="progress-details">
                      <span>Fields Filled:</span>
                      <span>{activeSession.current_step} / {activeSession.total_steps}</span>
                    </div>
                    <div className="progress-track">
                      <div 
                        className="progress-fill"
                        style={{ width: `${(activeSession.current_step / activeSession.total_steps) * 100}%` }}
                      />
                    </div>
                  </div>
                )}

                <div className="session-actions">
                  <button className="btn-danger btn-sm" onClick={handleCancelSession}>
                    Cancel Autofill
                  </button>
                </div>
              </div>
            ) : (
              <p className="empty-state-text">No active form-filling session. Enter a URL above to start.</p>
            )}
          </GlassCard>

          <GlassCard title="Reasoning & Process Logs" icon="📋" className="logs-panel">
            <div className="logs-scroll-container">
              {logs.length > 0 ? (
                logs.map((log, index) => (
                  <div className="log-line" key={index}>{log}</div>
                ))
              ) : (
                <div className="log-empty-state">System logs will stream here...</div>
              )}
              <div ref={logsEndRef} />
            </div>
          </GlassCard>
        </div>
      </div>

      {/* Pre-submit Review Dialog */}
      <Modal
        isOpen={isReviewOpen}
        onClose={() => setIsReviewOpen(false)}
        title="Safety Submission Review Gate"
        size="lg"
        footer={
          <div className="review-actions-group">
            <button className="btn-danger" onClick={handleReject}>Reject & Cancel</button>
            <button className="btn-primary" onClick={handleApprove}>Approve & Submit Form</button>
          </div>
        }
      >
        {reviewData && (
          <div className="review-scroll-wrapper">
            <div className="review-form-header">
              <h3>Form Title: {reviewData.form_title}</h3>
              <p>URL: <a href={reviewData.form_url} target="_blank" rel="noreferrer">{reviewData.form_url}</a></p>
            </div>
            
            {reviewData.warnings.length > 0 && (
              <div className="review-warnings-box">
                <h4>⚠️ Safety Warnings:</h4>
                <ul>
                  {reviewData.warnings.map((w, idx) => <li key={idx}>{w}</li>)}
                </ul>
              </div>
            )}

            <div className="answers-review-list">
              <h4>Review Proposed Autocomplete Values:</h4>
              {reviewData.answers.map(ans => (
                <div key={ans.field_id} className={`review-answer-row ${ans.needs_attention ? 'low-confidence' : ''}`}>
                  <div className="field-info">
                    <span className="field-label">{ans.field_label}</span>
                    <span className="field-type-badge">{ans.field_type.toUpperCase()}</span>
                    <span className="source-tag">{ans.source}</span>
                  </div>
                  <div className="field-editor-box">
                    <input 
                      type="text" 
                      value={modifiedAnswers[ans.field_id] || ''}
                      onChange={(e) => handleAnswerChange(ans.field_id, e.target.value)}
                      className="form-input"
                    />
                  </div>
                  <div className="reasoning-text">
                    <small>Reason: {ans.reasoning}</small>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
