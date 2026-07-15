import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';
import SearchBar from '../components/SearchBar';
import FieldEditor from '../components/FieldEditor';

export default function Knowledge() {
  const [entries, setEntries] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [loading, setLoading] = useState(false);

  // New Entry Form State
  const [newQuestion, setNewQuestion] = useState('');
  const [newAnswer, setNewAnswer] = useState('');
  const [newCategory, setNewCategory] = useState('general');

  async function loadKnowledge() {
    setLoading(true);
    try {
      const data = await api.getKnowledge();
      setEntries(data);
    } catch (err) {
      console.error('Failed to load knowledge entries:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!searchQuery) {
      setIsSearching(false);
      loadKnowledge();
    }
  }, [searchQuery]);

  const handleSearch = async (val) => {
    setSearchQuery(val);
    if (!val.trim()) {
      setIsSearching(false);
      return;
    }
    setIsSearching(true);
    try {
      const results = await api.searchKnowledge(val.trim(), null, 8);
      setSearchResults(results);
    } catch (err) {
      console.error('Search failed:', err);
    }
  };

  const handleAddEntry = async (e) => {
    e.preventDefault();
    if (!newQuestion.trim() || !newAnswer.trim()) return;

    try {
      const created = await api.createKnowledge({
        question: newQuestion.trim(),
        answer: newAnswer.trim(),
        category: newCategory.trim(),
        source: 'user'
      });
      setEntries([created, ...entries]);
      setNewQuestion('');
      setNewAnswer('');
    } catch (err) {
      alert(`Failed to add entry: ${err.message}`);
    }
  };

  const handleUpdateEntry = async (id, updatedAnswer) => {
    try {
      await api.updateKnowledge(id, { answer: updatedAnswer });
      setEntries(entries.map(e => e.id === id ? { ...e, answer: updatedAnswer } : e));
    } catch (err) {
      alert(`Update failed: ${err.message}`);
    }
  };

  const handleDeleteEntry = async (id) => {
    if (!confirm('Are you sure you want to delete this knowledge entry?')) {
      return;
    }
    try {
      await api.deleteKnowledge(id);
      setEntries(entries.filter(e => e.id !== id));
    } catch (err) {
      alert(`Delete failed: ${err.message}`);
    }
  };

  return (
    <div className="page-container knowledge-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Local Knowledge Base</h1>
          <p className="page-subtitle">Learned form answers and custom templates. POMpil matches forms against these records semantically.</p>
        </div>
      </div>

      <div className="search-section">
        <SearchBar
          value={searchQuery}
          onChange={handleSearch}
          placeholder="Semantic search Q&A base (e.g. 'explain my python coding background')..."
        />
      </div>

      {isSearching ? (
        <div className="search-results-section">
          <h2>Semantic Matches</h2>
          <div className="knowledge-grid">
            {searchResults.length > 0 ? (
              searchResults.map(entry => (
                <div className="knowledge-card glass-panel" key={entry.id}>
                  <div className="knowledge-meta">
                    <span className="category-badge">{entry.category.toUpperCase()}</span>
                    <span className="source-badge">Source: {entry.source}</span>
                    <span className="confidence-badge">Match: {Math.round(entry.confidence * 100)}%</span>
                  </div>
                  <div className="knowledge-question"><strong>Q:</strong> {entry.question}</div>
                  <div className="knowledge-answer">
                    <strong>A:</strong>
                    <FieldEditor
                      value={entry.answer}
                      onSave={(val) => handleUpdateEntry(entry.id, val)}
                    />
                  </div>
                </div>
              ))
            ) : (
              <p>No matching knowledge entries found.</p>
            )}
          </div>
        </div>
      ) : (
        <div className="knowledge-content-grid">
          <div className="knowledge-list-column">
            <GlassCard title="Autocompletion Templates" icon="📚">
              {loading ? (
                <p>Loading base...</p>
              ) : entries.length > 0 ? (
                <div className="knowledge-scroll-container">
                  {entries.map(e => (
                    <div className="knowledge-row" key={e.id}>
                      <div className="knowledge-row-header">
                        <span className="knowledge-question-text">Q: {e.question}</span>
                        <div className="meta-group">
                          <span className="badge-category">{e.category}</span>
                          <span className="badge-source">{e.source}</span>
                          <span className="badge-uses">Used: {e.times_used}</span>
                          <button className="btn-delete" onClick={() => handleDeleteEntry(e.id)}>🗑️</button>
                        </div>
                      </div>
                      <div className="knowledge-row-body">
                        <span className="ans-label">A: </span>
                        <FieldEditor
                          value={e.answer}
                          onSave={(val) => handleUpdateEntry(e.id, val)}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="empty-state-text">Knowledge base is empty. Add entries or run an autocomplete session to learn.</p>
              )}
            </GlassCard>
          </div>

          <div className="knowledge-form-column">
            <GlassCard title="Add Custom Q&A" icon="➕">
              <form onSubmit={handleAddEntry} className="knowledge-form">
                <div className="form-group">
                  <label>Question Label</label>
                  <input
                    type="text"
                    placeholder="e.g. Tell us about your web development experience"
                    value={newQuestion}
                    onChange={(e) => setNewQuestion(e.target.value)}
                    required
                  />
                </div>
                
                <div className="form-group">
                  <label>Autofill Answer</label>
                  <textarea
                    placeholder="e.g. I have built multiple React and Next.js applications styled with CSS and backed by FastAPI microservices."
                    value={newAnswer}
                    onChange={(e) => setNewAnswer(e.target.value)}
                    required
                  />
                </div>

                <div className="form-group">
                  <label>Category</label>
                  <input
                    type="text"
                    placeholder="e.g. general, tech, experience"
                    value={newCategory}
                    onChange={(e) => setNewCategory(e.target.value)}
                  />
                </div>

                <button type="submit" className="btn-primary">Add Entry</button>
              </form>
            </GlassCard>
          </div>
        </div>
      )}
    </div>
  );
}
