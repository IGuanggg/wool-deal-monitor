import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

const TOKEN_STORAGE_KEY = "wool_monitor_access_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  }
}

export function clearStoredToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { "X-Access-Token": token } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(path, {
    ...options,
    headers,
  });

  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (response.status === 401 && path !== "/api/auth/login") {
    clearStoredToken();
    window.dispatchEvent(new CustomEvent("wool:unauthorized"));
    throw new Error(data.detail || data.message || "密码未验证或会话已过期");
  }

  if (!response.ok) {
    throw new Error(data.detail || data.message || `HTTP ${response.status}`);
  }
  return data;
}

/* ==================== 单密码认证 API ==================== */
export function useAuthCheck() {
  return useQuery({
    queryKey: ["auth-check"],
    queryFn: () => apiRequest("/api/auth/check").then((r) => r.data),
    retry: false,
  });
}

export function useLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (password) =>
      apiRequest("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ password }),
      }),
    onSuccess: (res) => {
      if (res.data?.token) {
        setStoredToken(res.data.token);
      }
      qc.invalidateQueries();
    },
  });
}

export function useChangePassword() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ current_password, new_password }) =>
      apiRequest("/api/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password, new_password }),
      }),
    onSuccess: (res) => {
      if (res.data?.token) {
        setStoredToken(res.data.token);
      }
      qc.invalidateQueries({ queryKey: ["auth-check"] });
    },
  });
}

/* ==================== 防数据丢失备份恢复 API ==================== */
export async function fetchExportBackupJson() {
  const res = await apiRequest("/api/backup/export-json");
  return res.data;
}

export function useImportBackupJson() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ bundle, mode }) =>
      apiRequest("/api/backup/import-json", {
        method: "POST",
        body: JSON.stringify({ bundle, mode }),
      }),
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });
}

export function useSnapshots() {
  return useQuery({
    queryKey: ["db-snapshots"],
    queryFn: () => apiRequest("/api/backup/snapshots").then((r) => r.data),
  });
}

export function useCreateSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiRequest("/api/backup/snapshots", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["db-snapshots"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useRestoreSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (filename) =>
      apiRequest(`/api/backup/snapshots/${encodeURIComponent(filename)}/restore`, {
        method: "POST",
      }),
    onSuccess: () => {
      qc.invalidateQueries();
    },
  });
}

export function getSnapshotDownloadUrl(filename) {
  const token = getStoredToken();
  return `/api/backup/snapshots/${encodeURIComponent(filename)}?access_token=${encodeURIComponent(token)}`;
}

/* ==================== 监控业务 API ==================== */
export function useSchemes(enabled = true) {
  return useQuery({
    queryKey: ["schemes"],
    queryFn: () => apiRequest("/api/schemes").then((r) => r.data),
    enabled,
    refetchInterval: 15000,
  });
}

export function usePresets() {
  return useQuery({
    queryKey: ["presets"],
    queryFn: () => apiRequest("/api/presets").then((r) => r.data),
  });
}

export function useImportPresets() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/presets/import", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["schemes"] });
      qc.invalidateQueries({ queryKey: ["presets"] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useMonitorStatus(enabled = true) {
  return useQuery({
    queryKey: ["monitor-status"],
    queryFn: () => apiRequest("/api/monitor/status").then((r) => r.data),
    enabled,
    refetchInterval: 15000,
  });
}

export function useSystemInfo(enabled = true) {
  return useQuery({
    queryKey: ["system-info"],
    queryFn: () => apiRequest("/api/system/info").then((r) => r.data),
    enabled,
    refetchInterval: 15000,
  });
}

export function useSchemeDetail(schemeId, enabled = true) {
  return useQuery({
    queryKey: ["scheme-detail", schemeId],
    queryFn: () => apiRequest(`/api/schemes/${schemeId}`).then((r) => r.data),
    enabled: Boolean(enabled && schemeId),
    refetchInterval: 15000,
  });
}

export function useGlobalSettings(enabled = true) {
  return useQuery({
    queryKey: ["global-settings"],
    queryFn: () => apiRequest("/api/global-settings").then((r) => r.data),
    enabled,
  });
}

export function useCreateScheme() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/schemes", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["schemes"] });
      qc.invalidateQueries({ queryKey: ["presets"] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useUpdateScheme() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...payload }) =>
      apiRequest(`/api/schemes/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
    onSuccess: (_data, variables) => {
      qc.invalidateQueries({ queryKey: ["schemes"] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
      qc.invalidateQueries({ queryKey: ["scheme-detail", variables.id] });
    },
  });
}

export function useDeleteScheme() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id) => apiRequest(`/api/schemes/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["schemes"] });
      qc.invalidateQueries({ queryKey: ["presets"] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useScanSchemeNow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id) => apiRequest(`/api/schemes/${id}/scan-now`, { method: "POST" }),
    onSuccess: (_data, id) => {
      qc.invalidateQueries({ queryKey: ["scheme-detail", id] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
    },
  });
}

export function useAddKeyword(schemeId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload) =>
      apiRequest(`/api/schemes/${schemeId}/keywords`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["scheme-detail", schemeId] });
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useUpdateKeyword(schemeId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...payload }) =>
      apiRequest(`/api/keywords/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["scheme-detail", schemeId] });
    },
  });
}

export function useDeleteKeyword(schemeId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id) => apiRequest(`/api/keywords/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["scheme-detail", schemeId] });
      qc.invalidateQueries({ queryKey: ["system-info"] });
    },
  });
}

export function useRestartScheme() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id) => apiRequest(`/api/schemes/${id}/restart`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["monitor-status"] });
    },
  });
}

export function useTestWebhook() {
  return useMutation({
    mutationFn: ({ webhook_url, secret }) =>
      apiRequest("/api/test-webhook", {
        method: "POST",
        body: JSON.stringify({ webhook_url, secret: secret || "" }),
      }),
  });
}

export function useTestBark() {
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/test-bark", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}

export function useTestWxPusher() {
  return useMutation({
    mutationFn: ({ app_token, uid }) =>
      apiRequest("/api/test-wxpusher", {
        method: "POST",
        body: JSON.stringify({ app_token, uid }),
      }),
  });
}

export function useTestPushPlus() {
  return useMutation({
    mutationFn: ({ token }) =>
      apiRequest("/api/test-pushplus", {
        method: "POST",
        body: JSON.stringify({ token }),
      }),
  });
}

export function useTestWechatMP() {
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/test-wechat-mp", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}

export function useTestFeishu() {
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/test-feishu", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}

export function useTestWxMini() {
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/test-wx-mini", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}

export function useTestCustomWebhook() {
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/test-custom-webhook", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });
}

export function useUpdateSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload) =>
      apiRequest("/api/global-settings", {
        method: "PUT",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["global-settings"] });
    },
  });
}

/* ==================== 自购返利转链 & 手动洗链 API ==================== */
export function useCheckRebateConfig() {
  return useMutation({
    mutationFn: ({ override_config, test_jd_url = "", test_tb_target = "" }) =>
      apiRequest("/api/rebate/check", {
        method: "POST",
        body: JSON.stringify({ override_config, test_jd_url, test_tb_target }),
      }),
  });
}

export function useConvertRebate() {
  return useMutation({
    mutationFn: ({ text, override_config }) =>
      apiRequest("/api/rebate/convert", {
        method: "POST",
        body: JSON.stringify({ text, override_config }),
      }),
  });
}

export function useConvertProductRebate(schemeId) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (productId) =>
      apiRequest(`/api/products/${productId}/convert-rebate`, {
        method: "POST",
      }),
    onSuccess: () => {
      if (schemeId) {
        qc.invalidateQueries({ queryKey: ["scheme-detail", schemeId] });
      }
    },
  });
}
