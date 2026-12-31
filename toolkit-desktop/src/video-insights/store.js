export function accountNamespace(origin, userId) {
  if (userId === undefined || userId === null || userId === "")
    throw Error("请先登录");
  return `${new URL(origin).origin}|${userId}`;
}

const reportScope = (row) => row.report_scope === "local" ? "local" : "account";
const reportKey = (row) => `${reportScope(row)}:${row.id}`;
const HISTORY_LIMIT = 30;
const HISTORY_PAGE_SIZE = 10;
function reportTimestamp(row) {
  const raw = String(row.created_at || '').trim();
  if (!raw) return 0;
  const value = Date.parse(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw) ? raw : `${raw}Z`);
  return Number.isFinite(value) ? value : 0;
}
function newestReports(rows) {
  return [...rows].sort((a,b) => reportTimestamp(b) - reportTimestamp(a)
    || String(b.id).localeCompare(String(a.id), 'en', {numeric:true})
    || reportScope(a).localeCompare(reportScope(b))).slice(0,HISTORY_LIMIT);
}

export function paginateReportHistory(rows, requestedPage = 1) {
  const recent = newestReports(rows);
  const pages = Math.max(1,Math.ceil(recent.length/HISTORY_PAGE_SIZE));
  const page = Math.min(pages,Math.max(1,Math.trunc(Number(requestedPage)) || 1));
  return {rows:recent.slice((page-1)*HISTORY_PAGE_SIZE,page*HISTORY_PAGE_SIZE),page,pages,total:recent.length};
}

export function attachReportScope(report, scope) {
  return { ...report, report_scope: scope === "local" ? "local" : "account" };
}

export function mergeReportHistory({ previous = [], cloudRows, localRows }) {
  const account = Array.isArray(cloudRows)
    ? cloudRows.map((row) => attachReportScope(row, "account"))
    : previous.filter((row) => reportScope(row) === "account");
  const local = Array.isArray(localRows)
    ? localRows.map((row) => attachReportScope(row, "local"))
    : previous.filter((row) => reportScope(row) === "local");
  return newestReports([...new Map([...account, ...local].map((row) => [reportKey(row), row])).values()]);
}

export function upsertReportHistory(rows, report) {
  const next = rows.filter((row) => reportKey(row) !== reportKey(report));
  next.push(report);
  return newestReports(next);
}

function assertSafe(value) {
  if (!value || typeof value !== "object") return;
  for (const [key, child] of Object.entries(value)) {
    if (
      /^(api_?key|authorization|token|secret|credential|password)$/i.test(key)
    )
      throw Error("Secret fields cannot be persisted");
    assertSafe(child);
  }
}
export function createJobStore(indexedDB = globalThis.indexedDB) {
  let dbPromise;
  function db() {
    if (!dbPromise)
      dbPromise = new Promise((resolve, reject) => {
        if (!indexedDB)
          return reject(Error("本机作业存储不可用，请检查客户端存储权限"));
        const req = indexedDB.open("tk_video_insights", 1);
        req.onupgradeneeded = () =>
          req.result.createObjectStore("jobs", {
            keyPath: ["namespace", "id"],
          });
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => {
          dbPromise = null;
          reject(req.error);
        };
        req.onblocked = () => reject(Error("请关闭其他客户端窗口后重试存储"));
      });
    return dbPromise;
  }
  async function transaction(mode, fn) {
    const conn = await db();
    return new Promise((resolve, reject) => {
      const tx = conn.transaction("jobs", mode);
      const req = fn(tx.objectStore("jobs"));
      tx.oncomplete = () => resolve(req.result);
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error || Error("存储事务已取消"));
    });
  }
  return {
    async saveJob(namespace, job) {
      assertSafe(job);
      if (job.namespace && job.namespace !== namespace)
        throw Error("Account scope mismatch");
      await transaction("readwrite", (s) =>
        s.put({ ...structuredClone(job), namespace }),
      );
    },
    loadJob: (namespace, id) =>
      transaction("readonly", (s) => s.get([namespace, id])),
    async listJobs(namespace) {
      const rows = await transaction("readonly", (s) =>
        s.getAll(IDBKeyRange.bound([namespace, ""], [namespace, "\uffff"])),
      );
      return rows.sort((a, b) => b.created_at.localeCompare(a.created_at));
    },
    deleteJob: (namespace, id) =>
      transaction("readwrite", (s) => s.delete([namespace, id])),
    async cleanup(namespace, now = Date.now()) {
      const rows = await this.listJobs(namespace);
      for (const row of rows)
        if (
          ["success", "partial_success", "failed"].includes(row.status) &&
          now - Date.parse(row.updated_at) > 30 * 86400000
        )
          await this.deleteJob(namespace, row.id);
    },
  };
}
