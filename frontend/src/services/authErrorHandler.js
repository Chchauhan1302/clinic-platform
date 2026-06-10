/**
 * Builds the 401 response handler used by the axios interceptor. Dependencies are
 * injected so the logic can be unit-tested without axios or a real browser.
 *
 *  getRefreshToken() -> string|null
 *  setAccessToken(token)
 *  logout()
 *  doRefresh(refreshToken) -> Promise<{ data: { access_token } }>
 *  retry(originalConfig)   -> Promise (re-issue the original request)
 */
export function makeAuthErrorHandler({ getRefreshToken, setAccessToken, logout, doRefresh, retry }) {
  let refreshing = null; // de-dupe concurrent refreshes

  return async (err) => {
    const original = err.config || {};
    const status = err.response?.status;
    const isRefreshCall = original?.url?.includes("/api/auth/refresh");

    if (status === 401 && !original._retried && !isRefreshCall) {
      const refreshToken = getRefreshToken();
      if (refreshToken) {
        try {
          original._retried = true;
          refreshing = refreshing || doRefresh(refreshToken);
          const r = await refreshing;
          refreshing = null;
          const newAccess = r.data.access_token;
          setAccessToken(newAccess);
          original.headers = original.headers || {};
          original.headers.Authorization = `Bearer ${newAccess}`;
          return retry(original);
        } catch (e) {
          refreshing = null;
          // fall through to logout
        }
      }
    }

    if (status === 401) logout();
    return Promise.reject(err);
  };
}
