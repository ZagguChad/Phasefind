import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';

export default function Dashboard() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState(null);
  const [stats, setStats] = useState({
    memories: 0,
    documents: 0,
    knowledge: 0,
    sessions: 0
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const prof = await api.getProfile();
        setProfile(prof);
      } catch (err) {
        console.log('No profile created yet.');
      }

      try {
        const mems = await api.getMemories();
        const files = await api.getFiles();
        const kb = await api.getKnowledge();
        const sessions = await api.listSessions();
        setStats({
          memories: mems.length,
          documents: files.length,
          knowledge: kb.length,
          sessions: sessions.length
        });
      } catch (err) {
        console.error('Failed to load dashboard stats:', err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  return (
    <div className="page-container dashboard-page">
      <div className="welcome-banner">
        <h1 className="banner-title">Welcome back, {profile?.name || 'User'}</h1>
        <p className="banner-subtitle">POMpil local AI assistant is online and ready to fill forms.</p>
      </div>

      <div className="stats-grid">
        <GlassCard title="Memories" subtitle="Semantic memories stored" icon="🧠">
          <div className="stats-value">{stats.memories}</div>
        </GlassCard>
        <GlassCard title="Documents" subtitle="Registered files & resumes" icon="📄">
          <div className="stats-value">{stats.documents}</div>
        </GlassCard>
        <GlassCard title="Knowledge Base" subtitle="Learned form answers" icon="📚">
          <div className="stats-value">{stats.knowledge}</div>
        </GlassCard>
        <GlassCard title="Submissions" subtitle="Total form-fill sessions" icon="📋">
          <div className="stats-value">{stats.sessions}</div>
        </GlassCard>
      </div>

      <div className="dashboard-grid">
        <GlassCard title="Quick Actions" icon="⚡" className="actions-card">
          <div className="quick-actions-list">
            <button className="btn-primary" onClick={() => navigate('/browser')}>
              🌐 Launch Browser Fill
            </button>
            <button className="btn-secondary" onClick={() => navigate('/memory')}>
              🧠 Manage Memories
            </button>
            <button className="btn-secondary" onClick={() => navigate('/documents')}>
              📁 Upload Documents
            </button>
            <button className="btn-secondary" onClick={() => navigate('/settings')}>
              ⚙️ System Settings
            </button>
          </div>
        </GlassCard>

        <GlassCard title="Profile Summary" icon="👤" className="profile-summary-card">
          {loading ? (
            <p>Loading profile...</p>
          ) : profile ? (
            <div className="profile-compact-list">
              <div className="profile-item"><span className="label">Email:</span> {profile.email}</div>
              <div className="profile-item"><span className="label">Phone:</span> {profile.phone}</div>
              <div className="profile-item"><span className="label">College:</span> {profile.college_name}</div>
              <div className="profile-item"><span className="label">Degree:</span> {profile.degree} ({profile.branch})</div>
              <div className="profile-item"><span className="label">CGPA:</span> {profile.cgpa}</div>
            </div>
          ) : (
            <div className="no-profile-warning">
              <p>No user profile detected. Complete the initial setup to enable autocomplete.</p>
              <button className="btn-primary btn-sm" onClick={() => navigate('/settings')}>
                Setup Profile Now
              </button>
            </div>
          )}
        </GlassCard>
      </div>
    </div>
  );
}
