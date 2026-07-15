import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';
import SearchBar from '../components/SearchBar';
import FieldEditor from '../components/FieldEditor';

const CATEGORIES = [
  { key: 'personal', label: '👤 Personal' },
  { key: 'professional', label: '💼 Professional' },
  { key: 'education', label: '🎓 Education' },
  { key: 'experience', label: '🛠️ Experience' },
  { key: 'documents', label: '📁 Documents' },
  { key: 'social', label: '🌐 Social' },
  { key: 'preferences', label: '⚙️ Preferences' }
];

export default function Memory() {
  const [activeTab, setActiveTab] = useState('personal');
  const [memories, setMemories] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [loading, setLoading] = useState(false);

  // New Memory Form
  const [newKey, setNewKey] = useState('');
  const [newValue, setNewValue] = useState('');
  const [syncing, setSyncing] = useState(false);

  async function loadMemories() {
    setLoading(true);
    try {
      const data = await api.getMemories(activeTab);
      setMemories(data);
    } catch (err) {
      console.error('Failed to load memories:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!searchQuery) {
      setIsSearching(false);
      loadMemories();
    }
  }, [activeTab, searchQuery]);

  // Handle semantic search
  const handleSearch = async (val) => {
    setSearchQuery(val);
    if (!val.trim()) {
      setIsSearching(false);
      return;
    }
    setIsSearching(true);
    try {
      const results = await api.searchMemories(val.trim(), null, 8);
      setSearchResults(results);
    } catch (err) {
      console.error('Search failed:', err);
    }
  };

  const handleAddMemory = async (e) => {
    e.preventDefault();
    if (!newKey.trim() || !newValue.trim()) return;

    try {
      const created = await api.createMemory({
        key: newKey.trim(),
        value: newValue.trim(),
        category: activeTab
      });
      setMemories([created, ...memories]);
      setNewKey('');
      setNewValue('');
    } catch (err) {
      alert(`Failed to save memory: ${err.message}`);
    }
  };

  const handleUpdateMemory = async (id, updatedValue) => {
    try {
      await api.updateMemory(id, { value: updatedValue });
      // Update local state
      setMemories(memories.map(m => m.id === id ? { ...m, value: updatedValue } : m));
    } catch (err) {
      alert(`Update failed: ${err.message}`);
    }
  };

  const handleDeleteMemory = async (id) => {
    if (!confirm('Are you sure you want to delete this memory? It will be removed from semantic vector database.')) {
      return;
    }
    try {
      await api.deleteMemory(id);
      setMemories(memories.filter(m => m.id !== id));
    } catch (err) {
      alert(`Delete failed: ${err.message}`);
    }
  };

  const handleSyncProfile = async () => {
    setSyncing(true);
    try {
      const res = await api.syncProfileToMemory();
      alert(`Successfully synced profile to vector memory! Synced ${res.synced_fields} fields.`);
      loadMemories();
    } catch (err) {
      alert(`Sync failed: ${err.message}`);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="page-container memory-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Long-Term Memory Engine</h1>
          <p className="page-subtitle">Semantic memory store used to autocomplete text and answer complex questions.</p>
        </div>
        <button 
          className="btn-secondary" 
          onClick={handleSyncProfile}
          disabled={syncing}
        >
          {syncing ? '🔄 Syncing...' : '🔄 Sync User Profile'}
        </button>
      </div>

      <div className="search-section">
        <SearchBar 
          value={searchQuery}
          onChange={handleSearch}
          placeholder="Semantic search memories (e.g. 'tell me about my python skills')..."
        />
      </div>

      {isSearching ? (
        <div className="search-results-section">
          <h2>Semantic Matches</h2>
          <div className="memory-list">
            {searchResults.length > 0 ? (
              searchResults.map(result => (
                <div className="memory-item-card glass-panel" key={result.id}>
                  <div className="memory-meta">
                    <span className="memory-key">{result.key}</span>
                    <span className="memory-badge">{result.category.toUpperCase()}</span>
                    <span className="confidence-badge">Match: {Math.round(result.confidence * 100)}%</span>
                  </div>
                  <div className="memory-value">
                    <FieldEditor 
                      value={result.value}
                      onSave={(val) => handleUpdateMemory(result.id, val)}
                    />
                  </div>
                </div>
              ))
            ) : (
              <p>No semantic matches found.</p>
            )}
          </div>
        </div>
      ) : (
        <div className="memory-tabbed-layout">
          <div className="memory-tabs">
            {CATEGORIES.map(tab => (
              <button
                key={tab.key}
                className={`tab-btn ${activeTab === tab.key ? 'active' : ''}`}
                onClick={() => setActiveTab(tab.key)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="memory-content-grid">
            <div className="memory-list-column">
              <GlassCard title={`${CATEGORIES.find(c => c.key === activeTab)?.label} Memories`} icon="🧠">
                {loading ? (
                  <p>Loading memories...</p>
                ) : memories.length > 0 ? (
                  <div className="memories-scroll-container">
                    {memories.map(m => (
                      <div className="memory-row" key={m.id}>
                        <div className="memory-row-header">
                          <span className="memory-row-key">{m.key}</span>
                          <button className="btn-delete" onClick={() => handleDeleteMemory(m.id)}>🗑️</button>
                        </div>
                        <div className="memory-row-body">
                          <FieldEditor 
                            value={m.value}
                            onSave={(val) => handleUpdateMemory(m.id, val)}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="empty-state-text">No memories saved in this category yet.</p>
                )}
              </GlassCard>
            </div>

            <div className="memory-form-column">
              <GlassCard title="Add New Memory" icon="➕">
                <form onSubmit={handleAddMemory} className="memory-form">
                  <div className="form-group">
                    <label>Label / Key</label>
                    <input 
                      type="text" 
                      placeholder="e.g. Years of Python experience" 
                      value={newKey}
                      onChange={(e) => setNewKey(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label>Memory Value</label>
                    <textarea 
                      placeholder="e.g. I have 4 years of experience writing Python code for data processing and backend microservices."
                      value={newValue}
                      onChange={(e) => setNewValue(e.target.value)}
                      required
                    />
                  </div>
                  <button type="submit" className="btn-primary">Save Memory</button>
                </form>
              </GlassCard>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
