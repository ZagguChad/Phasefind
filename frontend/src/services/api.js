/**
 * API Service for POMpil FastAPI Backend
 */

const BASE_URL = 'http://localhost:8000/api/v1';

async function request(endpoint, options = {}) {
  const url = `${BASE_URL}${endpoint}`;
  
  // Set default headers
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {})
  };

  const config = {
    ...options,
    headers
  };

  try {
    const response = await fetch(url, config);
    if (response.status === 204) {
      return null;
    }
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || response.statusText || 'API Error');
    }
    return data;
  } catch (error) {
    console.error(`API Request to ${endpoint} failed:`, error);
    throw error;
  }
}

export const api = {
  // ── Profile ──
  getProfile: () => request('/profile/'),
  setupProfile: (data) => request('/profile/setup', { method: 'POST', body: JSON.stringify(data) }),
  updateProfile: (data) => request('/profile/', { method: 'PUT', body: JSON.stringify(data) }),
  updateProfileField: (fieldName, value) => request('/profile/field', { method: 'PATCH', body: JSON.stringify({ field_name: fieldName, value }) }),
  exportProfile: () => request('/profile/export', { method: 'POST' }),
  importProfile: (data) => request('/profile/import', { method: 'POST', body: JSON.stringify({ data }) }),
  syncProfileToMemory: () => request('/profile/sync-memory', { method: 'POST' }),

  // ── Memory ──
  getMemories: (category) => request(`/memory/${category ? `?category=${category}` : ''}`),
  createMemory: (data) => request('/memory/', { method: 'POST', body: JSON.stringify(data) }),
  getMemory: (id) => request(`/memory/${id}`),
  updateMemory: (id, data) => request(`/memory/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteMemory: (id) => request(`/memory/${id}`, { method: 'DELETE' }),
  searchMemories: (query, category, nResults = 5) => request('/memory/search', { method: 'POST', body: JSON.stringify({ query, category, n_results: nResults }) }),
  bulkStoreMemories: (items) => request('/memory/bulk', { method: 'POST', body: JSON.stringify({ items }) }),

  // ── Knowledge Base ──
  getKnowledge: (category) => request(`/knowledge/${category ? `?category=${category}` : ''}`),
  createKnowledge: (data) => request('/knowledge/', { method: 'POST', body: JSON.stringify(data) }),
  updateKnowledge: (id, data) => request(`/knowledge/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteKnowledge: (id) => request(`/knowledge/${id}`, { method: 'DELETE' }),
  searchKnowledge: (query, category, nResults = 5) => request('/knowledge/search', { method: 'POST', body: JSON.stringify({ query, category, n_results: nResults }) }),
  getTemplates: (category, minUses = 2) => request(`/knowledge/templates?min_uses=${minUses}${category ? `&category=${category}` : ''}`),
  learnFromForm: (question, answer, category = 'form') => request('/knowledge/learn', { method: 'POST', body: JSON.stringify({ question, answer, category }) }),

  // ── Browser Control ──
  launchBrowser: () => request('/browser/launch', { method: 'POST' }),
  closeBrowser: () => request('/browser/close', { method: 'POST' }),
  navigateBrowser: (url) => request('/browser/navigate', { method: 'POST', body: JSON.stringify({ url }) }),
  getBrowserStatus: () => request('/browser/status'),
  takeScreenshot: (fullPage = false) => request(`/browser/screenshot?full_page=${fullPage}`, { method: 'POST' }),
  detectFormFields: () => request('/browser/detect-form', { method: 'POST' }),
  fillField: (action) => request('/browser/fill', { method: 'POST', body: JSON.stringify(action) }),
  fillAllFields: (actions) => request('/browser/fill-all', { method: 'POST', body: JSON.stringify({ actions }) }),
  clickButton: (text) => request('/browser/click', { method: 'POST', body: JSON.stringify({ text }) }),

  // ── Planner ──
  createPlan: (url) => request('/planner/plan', { method: 'POST', body: JSON.stringify({ url }) }),
  executePlan: (planId, overrides = {}) => request('/planner/execute', { method: 'POST', body: JSON.stringify({ plan_id: planId, overrides }) }),
  provideUserInput: (sessionId, fieldId, answer) => request('/planner/user-input', { method: 'POST', body: JSON.stringify({ session_id: sessionId, field_id: fieldId, answer }) }),
  getSessionStatus: (id) => request(`/planner/session/${id}`),
  listSessions: () => request('/planner/sessions'),
  cancelSession: (sessionId) => request('/planner/cancel', { method: 'POST', body: JSON.stringify({ session_id: sessionId }) }),

  // ── Safety Reviews ──
  getReview: (id) => request(`/safety/review/${id}`),
  listReviews: () => request('/safety/reviews'),
  approveReview: (reviewId) => request('/safety/approve', { method: 'POST', body: JSON.stringify({ review_id: reviewId }) }),
  rejectReview: (reviewId, reason = '') => request('/safety/reject', { method: 'POST', body: JSON.stringify({ review_id: reviewId, reason }) }),
  modifyReview: (reviewId, changes) => request('/safety/modify', { method: 'POST', body: JSON.stringify({ review_id: reviewId, changes }) }),

  // ── File Management ──
  getFiles: (fileType, tags) => request(`/files/${fileType || tags ? `?${fileType ? `file_type=${fileType}` : ''}${tags ? `&tags=${tags}` : ''}` : ''}`),
  getFile: (id) => request(`/files/${id}`),
  updateFile: (id, data) => request(`/files/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteFile: (id) => request(`/files/${id}`, { method: 'DELETE' }),
  registerFile: (data) => request('/files/register', { method: 'POST', body: JSON.stringify(data) }),
  selectResumeForContext: (context) => request('/files/select-resume', { method: 'POST', body: JSON.stringify({ context }) }),
  selectFileForField: (fieldLabel) => request('/files/select-for-field', { method: 'POST', body: JSON.stringify({ field_label: fieldLabel }) }),
  scanDirectory: (directory) => request('/files/scan', { method: 'POST', body: JSON.stringify({ directory }) }),
  
  // Custom file upload wrapper (handles multipart/form-data)
  uploadFile: async (file, fileType, tags = '', description = '') => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('file_type', fileType);
    formData.append('tags', tags);
    formData.append('description', description);
    
    try {
      const response = await fetch(`${BASE_URL}/files/upload`, {
        method: 'POST',
        body: formData
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Upload Error');
      }
      return data;
    } catch (error) {
      console.error('File upload failed:', error);
      throw error;
    }
  }
};
