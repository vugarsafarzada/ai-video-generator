const API_BASE = import.meta.env.VITE_API_BASE || '/api';

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, options);
  if (!response.ok) {
    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const message = payload?.error || `Request failed (${response.status})`;
    throw new Error(message);
  }

  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return response.json();
  }

  return response;
}

export function fetchHealth() {
  return request('/health');
}

export function fetchModels() {
  return request('/models');
}

export function generateVideo(formData) {
  return request('/generate', {
    method: 'POST',
    body: formData,
  });
}

export function fetchJobs({ limit = 20, offset = 0 } = {}) {
  return request(`/jobs?limit=${limit}&offset=${offset}`);
}

export function fetchJob(jobId) {
  return request(`/jobs/${jobId}`);
}

export function deleteJob(jobId) {
  return request(`/jobs/${jobId}`, {
    method: 'DELETE',
  });
}

export function rerunJob(jobId) {
  return request(`/jobs/${jobId}/rerun`, {
    method: 'POST',
  });
}

export function downloadUrl(jobId, forceDownload = false) {
  return `${API_BASE}/jobs/${jobId}/download${forceDownload ? '?download=1' : ''}`;
}
