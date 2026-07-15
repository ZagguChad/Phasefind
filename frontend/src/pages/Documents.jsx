import React, { useState, useEffect, useRef } from 'react';
import { api } from '../services/api';
import GlassCard from '../components/GlassCard';

const FILE_TYPES = [
  { value: 'resume', label: '📄 Resume' },
  { value: 'transcript', label: '📊 Transcript' },
  { value: 'photo', label: '🖼️ Passport Photo' },
  { value: 'cover_letter', label: '✉️ Cover Letter' },
  { value: 'certificate', label: '🏅 Certificate' },
  { value: 'id_card', label: '🪪 ID Card' },
  { value: 'other', label: '📁 Other Document' }
];

export default function Documents() {
  const [files, setFiles] = useState([]);
  const [loading, setLoading] = useState(false);
  const fileInputRef = useRef(null);

  // Upload Form State
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadType, setUploadType] = useState('resume');
  const [uploadTags, setUploadTags] = useState('');
  const [uploadDesc, setUploadDesc] = useState('');
  const [uploading, setUploading] = useState(false);

  // Directory Scan State
  const [scanDir, setScanDir] = useState('');
  const [scanning, setScanning] = useState(false);

  async function loadFiles() {
    setLoading(true);
    try {
      const data = await api.getFiles();
      setFiles(data);
    } catch (err) {
      console.error('Failed to load registered files:', err);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadFiles();
  }, []);

  const handleFileChange = (e) => {
    if (e.target.files.length > 0) {
      setSelectedFile(e.target.files[0]);
    }
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!selectedFile) return;

    setUploading(true);
    try {
      await api.uploadFile(selectedFile, uploadType, uploadTags, uploadDesc);
      setSelectedFile(null);
      setUploadTags('');
      setUploadDesc('');
      if (fileInputRef.current) fileInputRef.current.value = '';
      alert('File uploaded and registered successfully!');
      loadFiles();
    } catch (err) {
      alert(`Upload failed: ${err.message}`);
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteFile = async (id) => {
    if (!confirm('Are you sure you want to remove this file from the registry? (This won\'t delete the physical file from disk)')) {
      return;
    }
    try {
      await api.deleteFile(id);
      setFiles(files.filter(f => f.id !== id));
    } catch (err) {
      alert(`Failed to delete: ${err.message}`);
    }
  };

  const handleDirectoryScan = async (e) => {
    e.preventDefault();
    if (!scanDir.trim()) return;

    setScanning(true);
    try {
      const res = await api.scanDirectory(scanDir.trim());
      alert(`Scan completed successfully! Auto-registered ${res.length} files.`);
      setScanDir('');
      loadFiles();
    } catch (err) {
      alert(`Scan failed: ${err.message}`);
    } finally {
      setScanning(false);
    }
  };

  return (
    <div className="page-container documents-page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Document Registry & File Manager</h1>
          <p className="page-subtitle">Manage resumes, transcripts, and certificates. POMpil automatically selects the best matching files for uploads.</p>
        </div>
      </div>

      <div className="documents-layout-grid">
        <div className="documents-main-column">
          <GlassCard title="Registered Files" icon="📁">
            {loading ? (
              <p>Loading registry...</p>
            ) : files.length > 0 ? (
              <div className="files-table-wrapper">
                <table className="files-table">
                  <thead>
                    <tr>
                      <th>Filename</th>
                      <th>Type</th>
                      <th>Tags</th>
                      <th>Usage</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {files.map(f => (
                      <tr key={f.id}>
                        <td>
                          <div className="file-name-cell" title={f.path}>
                            <span className="file-icon">
                              {f.file_type === 'resume' ? '📄' : f.file_type === 'transcript' ? '📊' : f.file_type === 'photo' ? '🖼️' : '📁'}
                            </span>
                            <div className="file-details">
                              <div className="file-title">{f.filename}</div>
                              <div className="file-path">{f.path}</div>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className="file-type-badge">{f.file_type.toUpperCase()}</span>
                        </td>
                        <td>
                          <div className="file-tags-list">
                            {f.tags.map((t, idx) => (
                              <span key={idx} className="file-tag">{t}</span>
                            )) || <span className="empty-tag">-</span>}
                          </div>
                        </td>
                        <td>{f.times_used} times</td>
                        <td>
                          <button className="btn-delete" onClick={() => handleDeleteFile(f.id)}>🗑️</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="empty-state-text">No files registered yet. Upload below or scan a directory.</p>
            )}
          </GlassCard>
        </div>

        <div className="documents-form-column">
          <GlassCard title="Upload New Document" icon="📤">
            <form onSubmit={handleUploadSubmit} className="upload-form">
              <div className="form-group">
                <label>Choose File</label>
                <input 
                  type="file" 
                  ref={fileInputRef}
                  onChange={handleFileChange}
                  required
                />
              </div>

              <div className="form-group">
                <label>Document Category</label>
                <select 
                  value={uploadType} 
                  onChange={(e) => setUploadType(e.target.value)}
                  className="form-select"
                >
                  {FILE_TYPES.map(t => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label>Tags (Comma-separated)</label>
                <input 
                  type="text" 
                  placeholder="e.g. ml, internship, software" 
                  value={uploadTags}
                  onChange={(e) => setUploadTags(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label>Description</label>
                <textarea 
                  placeholder="Describe this file (e.g. Resume tailored for Machine Learning internship positions)" 
                  value={uploadDesc}
                  onChange={(e) => setUploadDesc(e.target.value)}
                />
              </div>

              <button type="submit" className="btn-primary" disabled={uploading}>
                {uploading ? '📤 Uploading...' : 'Upload & Register'}
              </button>
            </form>
          </GlassCard>

          <GlassCard title="Auto-Scan Directory" icon="🔍" className="directory-scan-card">
            <form onSubmit={handleDirectoryScan} className="scan-form">
              <div className="form-group">
                <label>Absolute Directory Path</label>
                <input 
                  type="text" 
                  placeholder="e.g. C:\Users\name\Documents\Resumes" 
                  value={scanDir}
                  onChange={(e) => setScanDir(e.target.value)}
                  required
                />
              </div>
              <button type="submit" className="btn-secondary" disabled={scanning}>
                {scanning ? '🔍 Scanning...' : 'Scan Directory'}
              </button>
            </form>
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
