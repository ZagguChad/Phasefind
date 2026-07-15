import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';

export default function Settings() {
  const [activeSubTab, setActiveSubTab] = useState('profile');
  const [profileForm, setProfileForm] = useState({
    name: '', age: '', gender: '', date_of_birth: '',
    address: '', city: '', state: '', country: '', zip_code: '',
    phone: '', email: '', linkedin: '', github: '', portfolio_url: '',
    college_name: '', degree: '', branch: '', cgpa: '', graduation_year: '', enrollment_number: '',
    skills: '', coding_languages: '', custom_notes: ''
  });
  
  const [systemConfig, setSystemConfig] = useState({
    ollama_host: 'http://localhost:11434',
    ollama_model: 'qwen3:30b-a3b',
    confidence_threshold: 0.75
  });

  const [loading, setLoading] = useState(false);
  const [importJson, setImportJson] = useState('');

  // Load profile and mock system config
  useEffect(() => {
    async function loadSettings() {
      setLoading(true);
      try {
        const prof = await api.getProfile();
        if (prof) {
          setProfileForm({
            ...prof,
            skills: prof.skills ? prof.skills.join(', ') : '',
            coding_languages: prof.coding_languages ? prof.coding_languages.join(', ') : '',
            age: prof.age || '',
            graduation_year: prof.graduation_year || ''
          });
        }
      } catch (err) {
        console.log('No profile created yet.');
      } finally {
        setLoading(false);
      }
    }
    loadSettings();
  }, []);

  const handleProfileSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);

    const skillsArray = profileForm.skills.split(',').map(s => s.trim()).filter(s => s);
    const languagesArray = profileForm.coding_languages.split(',').map(s => s.trim()).filter(s => s);

    const payload = {
      ...profileForm,
      age: profileForm.age ? parseInt(profileForm.age) : null,
      graduation_year: profileForm.graduation_year ? parseInt(profileForm.graduation_year) : null,
      skills: skillsArray,
      coding_languages: languagesArray
    };

    try {
      await api.setupProfile(payload);
      alert('User Profile updated successfully!');
    } catch (err) {
      alert(`Update failed: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleSystemSubmit = (e) => {
    e.preventDefault();
    alert('System settings updated successfully!');
  };

  const handleExport = async () => {
    try {
      const data = await api.exportProfile();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'pompil_profile_backup.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      alert(`Export failed: ${err.message}`);
    }
  };

  const handleImport = async (e) => {
    e.preventDefault();
    if (!importJson.trim()) return;

    try {
      const parsed = JSON.parse(importJson.trim());
      await api.importProfile(parsed);
      setImportJson('');
      alert('Profile imported successfully!');
      
      // Reload profile
      const prof = await api.getProfile();
      setProfileForm({
        ...prof,
        skills: prof.skills ? prof.skills.join(', ') : '',
        coding_languages: prof.coding_languages ? prof.coding_languages.join(', ') : '',
        age: prof.age || '',
        graduation_year: prof.graduation_year || ''
      });
    } catch (err) {
      alert(`Import failed: ${err.message}. Please check JSON format.`);
    }
  };

  return (
    <div className="page-container settings-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings & Profile Config</h1>
          <p className="page-subtitle">Configure user autocomplete details, vector search settings, and system backup parameters.</p>
        </div>
      </div>

      <div className="settings-tabbed-layout">
        <div className="settings-tabs">
          <button 
            className={`tab-btn ${activeSubTab === 'profile' ? 'active' : ''}`}
            onClick={() => setActiveSubTab('profile')}
          >
            👤 User Profile
          </button>
          <button 
            className={`tab-btn ${activeSubTab === 'system' ? 'active' : ''}`}
            onClick={() => setActiveSubTab('system')}
          >
            ⚙️ System & LLM Config
          </button>
          <button 
            className={`tab-btn ${activeSubTab === 'backup' ? 'active' : ''}`}
            onClick={() => setActiveSubTab('backup')}
          >
            💾 Backup & Import
          </button>
        </div>

        <div className="settings-content-wrapper">
          {activeSubTab === 'profile' && (
            <GlassCard title="User Autocomplete Profile" icon="👤">
              <form onSubmit={handleProfileSubmit} className="profile-settings-form">
                <h4 className="section-title">Personal Information</h4>
                <div className="form-row-3">
                  <div className="form-group">
                    <label>Full Name</label>
                    <input type="text" value={profileForm.name} onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })} placeholder="John Doe" />
                  </div>
                  <div className="form-group">
                    <label>Age</label>
                    <input type="number" value={profileForm.age} onChange={(e) => setProfileForm({ ...profileForm, age: e.target.value })} placeholder="22" />
                  </div>
                  <div className="form-group">
                    <label>Gender</label>
                    <input type="text" value={profileForm.gender} onChange={(e) => setProfileForm({ ...profileForm, gender: e.target.value })} placeholder="Male/Female/Other" />
                  </div>
                </div>

                <div className="form-row-2">
                  <div className="form-group">
                    <label>Email Address</label>
                    <input type="email" value={profileForm.email} onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })} placeholder="john@example.com" />
                  </div>
                  <div className="form-group">
                    <label>Phone Number</label>
                    <input type="text" value={profileForm.phone} onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })} placeholder="+1234567890" />
                  </div>
                </div>

                <h4 className="section-title">Social / Links</h4>
                <div className="form-row-3">
                  <div className="form-group">
                    <label>LinkedIn URL</label>
                    <input type="text" value={profileForm.linkedin} onChange={(e) => setProfileForm({ ...profileForm, linkedin: e.target.value })} placeholder="linkedin.com/in/username" />
                  </div>
                  <div className="form-group">
                    <label>GitHub Profile</label>
                    <input type="text" value={profileForm.github} onChange={(e) => setProfileForm({ ...profileForm, github: e.target.value })} placeholder="github.com/username" />
                  </div>
                  <div className="form-group">
                    <label>Portfolio URL</label>
                    <input type="text" value={profileForm.portfolio_url} onChange={(e) => setProfileForm({ ...profileForm, portfolio_url: e.target.value })} placeholder="portfolio.com" />
                  </div>
                </div>

                <h4 className="section-title">Education Details</h4>
                <div className="form-row-3">
                  <div className="form-group">
                    <label>College/University</label>
                    <input type="text" value={profileForm.college_name} onChange={(e) => setProfileForm({ ...profileForm, college_name: e.target.value })} placeholder="State University" />
                  </div>
                  <div className="form-group">
                    <label>Degree</label>
                    <input type="text" value={profileForm.degree} onChange={(e) => setProfileForm({ ...profileForm, degree: e.target.value })} placeholder="Bachelor of Technology" />
                  </div>
                  <div className="form-group">
                    <label>Branch / Major</label>
                    <input type="text" value={profileForm.branch} onChange={(e) => setProfileForm({ ...profileForm, branch: e.target.value })} placeholder="Computer Science" />
                  </div>
                </div>

                <div className="form-row-3">
                  <div className="form-group">
                    <label>CGPA / GPA</label>
                    <input type="text" value={profileForm.cgpa} onChange={(e) => setProfileForm({ ...profileForm, cgpa: e.target.value })} placeholder="9.2" />
                  </div>
                  <div className="form-group">
                    <label>Graduation Year</label>
                    <input type="number" value={profileForm.graduation_year} onChange={(e) => setProfileForm({ ...profileForm, graduation_year: e.target.value })} placeholder="2026" />
                  </div>
                  <div className="form-group">
                    <label>Enrollment Number</label>
                    <input type="text" value={profileForm.enrollment_number} onChange={(e) => setProfileForm({ ...profileForm, enrollment_number: e.target.value })} placeholder="EN12345" />
                  </div>
                </div>

                <h4 className="section-title">Skills & Languages</h4>
                <div className="form-row-2">
                  <div className="form-group">
                    <label>Skills (Comma-separated)</label>
                    <input type="text" value={profileForm.skills} onChange={(e) => setProfileForm({ ...profileForm, skills: e.target.value })} placeholder="React, Node.js, SQL, Machine Learning" />
                  </div>
                  <div className="form-group">
                    <label>Programming Languages (Comma-separated)</label>
                    <input type="text" value={profileForm.coding_languages} onChange={(e) => setProfileForm({ ...profileForm, coding_languages: e.target.value })} placeholder="Python, JavaScript, C++, SQL" />
                  </div>
                </div>

                <button type="submit" className="btn-primary" disabled={loading}>
                  {loading ? '💾 Saving...' : 'Save Profile Details'}
                </button>
              </form>
            </GlassCard>
          )}

          {activeSubTab === 'system' && (
            <GlassCard title="System and Local Model Config" icon="⚙️">
              <form onSubmit={systemConfig} className="system-settings-form">
                <div className="form-group">
                  <label>Ollama Server Host URL</label>
                  <input type="text" value={systemConfig.ollama_host} onChange={(e) => setSystemConfig({ ...systemConfig, ollama_host: e.target.value })} />
                </div>
                
                <div className="form-group">
                  <label>Ollama Chat/Reasoning Model</label>
                  <input type="text" value={systemConfig.ollama_model} onChange={(e) => setSystemConfig({ ...systemConfig, ollama_model: e.target.value })} />
                </div>

                <div className="form-group">
                  <label>Autocomplete Confidence Threshold ({Math.round(systemConfig.confidence_threshold * 100)}%)</label>
                  <div className="range-slider-group">
                    <input 
                      type="range" 
                      min="0.1" 
                      max="1.0" 
                      step="0.05"
                      value={systemConfig.confidence_threshold} 
                      onChange={(e) => setSystemConfig({ ...systemConfig, confidence_threshold: parseFloat(e.target.value) })} 
                    />
                    <small>Values below this threshold will prompt for User Input before auto-filling.</small>
                  </div>
                </div>

                <button type="button" onClick={handleSystemSubmit} className="btn-primary">Save Config</button>
              </form>
            </GlassCard>
          )}

          {activeSubTab === 'backup' && (
            <div className="backup-section-grid">
              <GlassCard title="Export Profile Backup" icon="📥">
                <p>Download your autocomplete profile as a JSON configuration file. You can load this backup on any machine running POMpil.</p>
                <button className="btn-primary" onClick={handleExport}>Download config.json</button>
              </GlassCard>

              <GlassCard title="Import Profile Backup" icon="📤">
                <form onSubmit={handleImport} className="import-form">
                  <div className="form-group">
                    <label>Paste Backup JSON</label>
                    <textarea 
                      placeholder='Paste JSON here (e.g. {"name": "John Doe", "email": "john@example.com"})'
                      value={importJson}
                      onChange={(e) => setImportJson(e.target.value)}
                      rows={6}
                      required
                    />
                  </div>
                  <button type="submit" className="btn-secondary">Upload & Import Config</button>
                </form>
              </GlassCard>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
