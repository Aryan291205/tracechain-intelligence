import axios from 'axios';

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '/api/v1').replace(/\/+$/, '');

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 90000,
});

api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('tc_access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (r) => r,
  async (err) => {
    const orig = err.config;
    if (err.response?.status === 401 && !orig?._retry && !orig?.url?.includes('/auth/login')) {
      const refresh = sessionStorage.getItem('tc_refresh_token');
      if (refresh) {
        orig._retry = true;
        try {
          const { data } = await axios.post(`${API_BASE_URL}/auth/refresh`, { refresh_token: refresh });
          sessionStorage.setItem('tc_access_token', data.access_token);
          sessionStorage.setItem('tc_refresh_token', data.refresh_token);
          orig.headers.Authorization = `Bearer ${data.access_token}`;
          return api(orig);
        } catch {
          sessionStorage.removeItem('tc_access_token');
          sessionStorage.removeItem('tc_refresh_token');
        }
      }
    }
    return Promise.reject(err);
  }
);

export function formatError(err: any): string {
  return err?.response?.data?.detail || err?.message || 'Request failed.';
}

export async function downloadBlob(url: string, filename: string) {
  const resp = await api.get(url, { responseType: 'blob' });
  const blobUrl = window.URL.createObjectURL(new Blob([resp.data]));
  const a = document.createElement('a');
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(blobUrl);
}
