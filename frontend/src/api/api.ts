import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

const api = axios.create({
  baseURL: "/api/",
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("access_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  },
);

type RetriableRequest = InternalAxiosRequestConfig & { _retry?: boolean };

// Requests where a 401 means "wrong credentials", not "access token expired".
const isAuthRequest = (url = "") =>
  /(^|\/)auth\/(login|register|token\/refresh)\/?$/.test(url);

const clearSessionAndGoToLogin = () => {
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  window.location.href = "/login";
};

export const handleResponseError = async (
  error: Pick<AxiosError, "config" | "response">,
) => {
  const originalRequest = error.config as RetriableRequest | undefined;

  // Network failures (server down, CORS, offline) have no response at all.
  // There is nothing to refresh, so pass the error on to the caller.
  if (!error.response || !originalRequest) return Promise.reject(error);

  const shouldTryRefresh =
    error.response.status === 401 &&
    !originalRequest._retry &&
    !isAuthRequest(originalRequest.url);
  if (!shouldTryRefresh) return Promise.reject(error);

  originalRequest._retry = true; // refresh at most once per request
  const refreshToken = localStorage.getItem("refresh_token");
  if (!refreshToken) {
    clearSessionAndGoToLogin();
    return Promise.reject(error);
  }

  try {
    const response = await axios.post("/api/auth/token/refresh/", {
      refresh: refreshToken,
    });
    localStorage.setItem("access_token", response.data.access);
    originalRequest.headers.Authorization = `Bearer ${response.data.access}`;
    return api(originalRequest);
  } catch (refreshError) {
    console.error("Token refresh failed", refreshError);
    clearSessionAndGoToLogin();
    return Promise.reject(error);
  }
};

api.interceptors.response.use((response) => response, handleResponseError);

export default api;
