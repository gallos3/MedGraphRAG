/**
 * ScenarioCatalog.jsx
 * -------------------
 * Phase 1 Expert Scenario Catalog UI.
 * Provides: List, Search, Filter by Status, Scenario Details,
 *           Clone Workflow, Delete Draft, Archive.
 *
 * Connects to:
 *   GET    /api/expert/scenarios
 *   GET    /api/expert/scenarios/:id
 *   POST   /api/expert/scenarios/:id/clone
 *   PATCH  /api/expert/scenarios/:id/status
 *   DELETE /api/expert/scenarios/:id
 */
import { useState, useEffect, useCallback } from "react";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:5050";

// ─── Status colours ────────────────────────────────────────────────────────────
const STATUS_META = {
  draft:        { label: "Draft",        color: "bg-amber-500/20 text-amber-300 border border-amber-500/40" },
  under_review: { label: "Under Review", color: "bg-blue-500/20 text-blue-300 border border-blue-500/40" },
  approved:     { label: "Approved",     color: "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40" },
  published:    { label: "Published",    color: "bg-green-500/20 text-green-300 border border-green-500/40" },
  archived:     { label: "Archived",     color: "bg-gray-500/20 text-gray-400 border border-gray-500/40" },
};

const STATUS_TABS = ["all", "draft", "under_review", "approved", "published", "archived"];

// ─── Allowed lifecycle transitions (mirrors backend) ────────────────────────────
const NEXT_ACTIONS = {
  draft:        [{ status: "under_review", label: "Submit for Review" }],
  under_review: [{ status: "approved",     label: "Approve" },
                 { status: "draft",        label: "Return to Draft" }],
  approved:     [{ status: "published",    label: "Publish" },
                 { status: "draft",        label: "Return to Draft" }],
  published:    [{ status: "archived",     label: "Archive" }],
  archived:     [{ status: "draft",        label: "Restore to Draft" }],
};

// ─── Helper ────────────────────────────────────────────────────────────────────
function StatusBadge({ status }) {
  const m = STATUS_META[status] || { label: status, color: "bg-gray-700 text-gray-400" };
  return (
    <span className={`text-[10px] font-bold uppercase tracking-widest px-2 py-0.5 rounded-full ${m.color}`}>
      {m.label}
    </span>
  );
}

function hashShort(hash) {
  if (!hash || hash === "N/A") return "—";
  return hash.slice(0, 8) + "…";
}

// ─── Create Draft Modal ────────────────────────────────────────────────────────
function CreateDraftModal({ onClose, onSuccess }) {
  const [newId, setNewId] = useState("");
  const [newTitle, setNewTitle] = useState("Untitled Scenario");
  const [actor, setActor] = useState("Expert User");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleCreate = async () => {
    if (!newId.trim()) { setError("Scenario ID is required."); return; }
    setLoading(true); setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/expert/drafts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario_id: newId.trim(), title: newTitle.trim(), actor: actor.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Creation failed.");
      onSuccess(data.scenario);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-md p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-white font-bold text-lg">Create Blank Scenario</h3>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors text-xl">✕</button>
        </div>
        <div className="space-y-3">
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">New Scenario ID</label>
            <input
              value={newId}
              onChange={e => setNewId(e.target.value.replace(/[^a-zA-Z0-9_-]/g, ''))}
              placeholder="e.g. acs_nstemi_002"
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">Title</label>
            <input
              value={newTitle}
              onChange={e => setNewTitle(e.target.value)}
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">Author</label>
            <input
              value={actor}
              onChange={e => setActor(e.target.value)}
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
        </div>

        {error && (
          <div className="bg-red-900/40 border border-red-500/40 text-red-300 text-sm rounded-lg px-3 py-2">{error}</div>
        )}
        
        <div className="flex gap-3 pt-1">
          <button onClick={onClose} className="flex-1 px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm font-medium transition-colors">Cancel</button>
          <button
            onClick={handleCreate}
            disabled={loading}
            className="flex-1 px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-lg text-sm font-bold transition-colors"
          >
            {loading ? "Creating…" : "Create Blank Draft"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Clone Modal ───────────────────────────────────────────────────────────────
function CloneModal({ scenario, onClose, onSuccess }) {
  const [newId, setNewId]     = useState("");
  const [newTitle, setNewTitle] = useState(`${scenario.title} (Clone)`);
  const [clonedBy, setClonedBy] = useState("Expert User");
  const [loading, setLoading] = useState(false);
  const [error, setError]     = useState(null);

  const handleClone = async () => {
    if (!newId.trim()) { setError("Scenario ID is required."); return; }
    setLoading(true); setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/expert/scenarios/${scenario.id}/clone`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ new_id: newId.trim(), new_title: newTitle.trim(), cloned_by: clonedBy.trim() }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Clone failed.");
      onSuccess(data.scenario);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-md p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-white font-bold text-lg">Clone Scenario</h3>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors text-xl">✕</button>
        </div>
        <p className="text-gray-400 text-sm">Cloning: <span className="text-white font-medium">{scenario.title}</span></p>
        
        <div className="space-y-3">
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">New Scenario ID</label>
            <input
              value={newId}
              onChange={e => setNewId(e.target.value.replace(/[^a-zA-Z0-9_-]/g, ''))}
              placeholder="e.g. acs_nstemi_002"
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">New Title</label>
            <input
              value={newTitle}
              onChange={e => setNewTitle(e.target.value)}
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
          <div>
            <label className="block text-gray-400 text-xs font-semibold uppercase tracking-wider mb-1">Created By</label>
            <input
              value={clonedBy}
              onChange={e => setClonedBy(e.target.value)}
              className="w-full bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-white text-sm focus:outline-none focus:border-blue-500 transition-colors"
            />
          </div>
        </div>

        {error && (
          <div className="bg-red-900/40 border border-red-500/40 text-red-300 text-sm rounded-lg px-3 py-2">{error}</div>
        )}
        
        <div className="flex gap-3 pt-1">
          <button onClick={onClose} className="flex-1 px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm font-medium transition-colors">Cancel</button>
          <button
            onClick={handleClone}
            disabled={loading}
            className="flex-1 px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-lg text-sm font-bold transition-colors"
          >
            {loading ? "Cloning…" : "Clone Scenario"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ─── Scenario Details Panel ─────────────────────────────────────────────────────
function ScenarioDetailsPanel({ scenarioId, onClose, onRefresh, onOpenInEditor }) {
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [error, setError] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [cloneOpen, setCloneOpen] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/expert/scenarios/${scenarioId}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error);
      setDetail(data);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [scenarioId]);

  useEffect(() => { load(); }, [load]);

  const handleStatusChange = async (newStatus) => {
    setActionLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/expert/scenarios/${scenarioId}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus, actor: "Expert User", reason: `Moved to ${newStatus}` }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error);
      onRefresh();
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setActionLoading(false);
    }
  };

  const handleDelete = async () => {
    setActionLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/expert/scenarios/${scenarioId}`, { method: "DELETE" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error);
      onRefresh();
      onClose();
    } catch (e) {
      setError(e.message);
    } finally {
      setActionLoading(false);
    }
  };

  const s = detail?.summary;
  const nextActions = NEXT_ACTIONS[s?.status] || [];

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/60 backdrop-blur-sm" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col">
        {/* Header */}
        <div className="flex items-start justify-between p-6 border-b border-gray-700">
          <div>
            {loading ? (
              <div className="h-6 w-48 bg-gray-700 rounded animate-pulse mb-2" />
            ) : (
              <h2 className="text-white font-bold text-xl mb-1">{s?.title}</h2>
            )}
            <div className="flex items-center gap-3 flex-wrap">
              {s && <StatusBadge status={s.status} />}
              {s && <span className="text-gray-500 text-xs">v{s.version}</span>}
              {s && <span className="text-gray-600 text-xs font-mono">{hashShort(s.governance_hash)}</span>}
            </div>
          </div>
          <button onClick={onClose} className="text-gray-500 hover:text-white transition-colors text-xl mt-1">✕</button>
        </div>

        {/* Body */}
        <div className="overflow-y-auto flex-1 p-6 space-y-5">
          {loading && <div className="flex justify-center py-8"><div className="w-6 h-6 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" /></div>}
          {error && <div className="bg-red-900/40 border border-red-500/40 text-red-300 text-sm rounded-lg px-3 py-2">{error}</div>}

          {s && !loading && (
            <>
              {/* Metrics grid */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {[
                  { label: "Nodes",    value: s.node_count },
                  { label: "Branches", value: s.branch_count },
                  { label: "Version",  value: `v${s.version}` },
                  { label: "Reviewer", value: s.reviewer },
                ].map(({ label, value }) => (
                  <div key={label} className="bg-gray-800 rounded-xl p-3 text-center">
                    <div className="text-2xl font-bold text-white">{value}</div>
                    <div className="text-gray-500 text-xs uppercase tracking-wider mt-0.5">{label}</div>
                  </div>
                ))}
              </div>

              {/* Audit */}
              <div className="bg-gray-800 rounded-xl p-4 space-y-2">
                <h4 className="text-gray-400 text-xs font-bold uppercase tracking-widest mb-2">Audit Trail</h4>
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div><span className="text-gray-500">Created by:</span> <span className="text-gray-200">{s.created_by}</span></div>
                  <div><span className="text-gray-500">Created at:</span> <span className="text-gray-200">{s.created_at}</span></div>
                  <div><span className="text-gray-500">Published by:</span> <span className="text-gray-200">{s.published_by}</span></div>
                  <div><span className="text-gray-500">Published at:</span> <span className="text-gray-200">{s.published_at}</span></div>
                  <div className="col-span-2"><span className="text-gray-500">Last modified:</span> <span className="text-gray-200">{s.last_modified}</span></div>
                </div>
              </div>

              {/* Governance hash */}
              {s.governance_hash !== "N/A" && (
                <div className="bg-gray-800 rounded-xl p-4">
                  <h4 className="text-gray-400 text-xs font-bold uppercase tracking-widest mb-2">Governance Hash (SHA-256)</h4>
                  <code className="text-green-400 text-xs break-all font-mono">{s.governance_hash}</code>
                </div>
              )}
            </>
          )}
        </div>

        {/* Actions Footer */}
        {s && (
          <div className="p-5 border-t border-gray-700 flex flex-wrap items-center gap-2">
            {/* Lifecycle transitions */}
            {nextActions.map(action => (
              <button
                key={action.status}
                disabled={actionLoading}
                onClick={() => handleStatusChange(action.status)}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-lg text-sm font-semibold transition-colors"
              >
                {action.label}
              </button>
            ))}

            {/* Open in Editor */}
            <button
              onClick={() => { onClose(); onOpenInEditor(scenarioId); }}
              className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-sm font-semibold transition-colors"
            >
              ✏️ Open in Editor
            </button>

            {/* Clone */}
            <button
              onClick={() => setCloneOpen(true)}
              className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg text-sm font-medium transition-colors"
            >
              Clone
            </button>

            {/* Delete draft only */}
            {s.status === "draft" && (
              confirmDelete ? (
                <div className="flex items-center gap-2 ml-auto">
                  <span className="text-red-400 text-sm">Are you sure?</span>
                  <button onClick={handleDelete} disabled={actionLoading} className="px-3 py-1.5 bg-red-600 hover:bg-red-500 text-white rounded-lg text-sm font-bold">Delete</button>
                  <button onClick={() => setConfirmDelete(false)} className="px-3 py-1.5 bg-gray-700 text-white rounded-lg text-sm">Cancel</button>
                </div>
              ) : (
                <button onClick={() => setConfirmDelete(true)} className="ml-auto px-4 py-2 bg-red-900/40 hover:bg-red-900/60 text-red-400 border border-red-500/30 rounded-lg text-sm font-medium transition-colors">
                  Delete Draft
                </button>
              )
            )}
          </div>
        )}
      </div>

      {cloneOpen && s && (
        <CloneModal
          scenario={s}
          onClose={() => setCloneOpen(false)}
          onSuccess={(newScenario) => { setCloneOpen(false); onRefresh(); }}
        />
      )}
    </div>
  );
}

// ─── Main Catalog View ─────────────────────────────────────────────────────────
export default function ScenarioCatalog({ onBack, onOpenInEditor }) {
  const [scenarios, setScenarios] = useState([]);
  const [loading, setLoading]   = useState(true);
  const [error, setError]       = useState(null);
  const [activeTab, setActiveTab] = useState("all");
  const [search, setSearch]     = useState("");
  const [showCloneModal, setShowCloneModal] = useState(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedId, setSelectedId] = useState(null);

  const fetchScenarios = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const params = new URLSearchParams();
      if (activeTab !== "all") params.set("status", activeTab);
      if (search.trim())       params.set("search", search.trim());
      const res = await fetch(`${API_BASE}/api/expert/scenarios?${params}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to load catalog.");
      setScenarios(data.scenarios || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [activeTab, search]);

  useEffect(() => { fetchScenarios(); }, [fetchScenarios]);

  return (
    <div className="min-h-screen bg-gray-950 text-white flex flex-col" style={{ fontFamily: "'Inter', 'Segoe UI', sans-serif" }}>
      {/* Top Bar */}
      <header className="bg-gray-900 border-b border-gray-800 px-6 py-4 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <button
            onClick={onBack}
            className="flex items-center gap-2 text-gray-400 hover:text-white transition-colors text-sm font-medium"
          >
            <span className="text-lg">←</span> Simulation
          </button>
          <div className="w-px h-5 bg-gray-700" />
          <div>
            <h1 className="text-white font-bold text-lg leading-tight">Scenario Catalog</h1>
            <p className="text-gray-500 text-xs">Expert Scenario Management Platform</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-gray-500 text-xs">{scenarios.length} scenario{scenarios.length !== 1 ? 's' : ''}</span>
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-bold transition-colors"
          >
            + Create Blank Scenario
          </button>
          <button
            onClick={fetchScenarios}
            className="px-3 py-1.5 bg-gray-800 hover:bg-gray-700 text-gray-300 hover:text-white rounded-lg text-sm transition-colors"
          >
            ↻ Refresh
          </button>
        </div>
      </header>

      {/* Filters */}
      <div className="bg-gray-900/60 border-b border-gray-800 px-6 py-3 flex items-center gap-4 flex-wrap">
        {/* Search */}
        <div className="relative flex-1 min-w-[200px] max-w-xs">
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search by title…"
            className="w-full bg-gray-800 border border-gray-700 rounded-lg pl-9 pr-3 py-1.5 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 transition-colors"
          />
          <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-500 text-sm">🔍</span>
        </div>

        {/* Status tabs */}
        <div className="flex items-center gap-1 flex-wrap">
          {STATUS_TABS.map(tab => (
            <button
              key={tab}
              onClick={() => setActiveTab(tab)}
              className={`px-3 py-1 rounded-lg text-xs font-semibold uppercase tracking-wider transition-colors ${
                activeTab === tab
                  ? "bg-blue-600 text-white"
                  : "bg-gray-800 text-gray-400 hover:text-white hover:bg-gray-700"
              }`}
            >
              {tab === "all" ? "All" : STATUS_META[tab]?.label || tab}
            </button>
          ))}
        </div>
      </div>

      {/* Catalog Table */}
      <div className="flex-1 overflow-auto px-6 py-5">
        {error && (
          <div className="bg-red-900/30 border border-red-500/30 text-red-300 rounded-xl p-4 mb-4">{error}</div>
        )}

        {loading ? (
          <div className="flex justify-center items-center py-24">
            <div className="text-center space-y-3">
              <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto" />
              <p className="text-gray-500 text-sm">Loading catalog…</p>
            </div>
          </div>
        ) : scenarios.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-24 text-center">
            <div className="text-6xl mb-4">📋</div>
            <h3 className="text-gray-400 font-semibold text-lg mb-1">No scenarios found</h3>
            <p className="text-gray-600 text-sm">Try adjusting the filters or search term.</p>
          </div>
        ) : (
          <div className="bg-gray-900 border border-gray-800 rounded-2xl overflow-hidden">
            {/* Table head */}
            <div className="grid grid-cols-[2fr_1fr_0.7fr_0.8fr_1fr_0.5fr_0.5fr_auto] gap-2 px-4 py-2.5 bg-gray-800/50 border-b border-gray-700 text-[10px] font-bold uppercase tracking-widest text-gray-500">
              <span>Title</span>
              <span>Status</span>
              <span>Version</span>
              <span>Nodes</span>
              <span>Hash</span>
              <span>Reviewer</span>
              <span>Modified</span>
              <span></span>
            </div>

            {/* Rows */}
            {scenarios.map((s, i) => (
              <div
                key={`${s.id}-${s.status}-${i}`}
                className={`grid grid-cols-[2fr_1fr_0.7fr_0.8fr_1fr_0.5fr_0.5fr_auto] gap-2 items-center px-4 py-3.5 border-b border-gray-800 last:border-b-0 hover:bg-gray-800/40 transition-colors cursor-pointer`}
                onClick={() => setSelectedId(s.id)}
              >
                <div className="min-w-0">
                  <p className="text-white font-medium text-sm truncate">{s.title}</p>
                  <p className="text-gray-600 text-xs font-mono truncate">{s.id}</p>
                </div>
                <div><StatusBadge status={s.status} /></div>
                <div className="text-gray-300 text-sm">v{s.version}</div>
                <div className="text-gray-300 text-sm">{s.node_count} / {s.branch_count}</div>
                <div className="text-green-500 text-xs font-mono truncate">{hashShort(s.governance_hash)}</div>
                <div className="text-gray-400 text-xs truncate">{s.reviewer}</div>
                <div className="text-gray-500 text-xs truncate">{s.last_modified?.split("T")[0] || "—"}</div>
                <div>
                  <button
                    onClick={e => { e.stopPropagation(); setSelectedId(s.id); }}
                    className="px-2.5 py-1 bg-gray-700 hover:bg-gray-600 text-gray-300 rounded-lg text-xs font-medium transition-colors whitespace-nowrap"
                  >
                    Open →
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {showCreateModal && (
        <CreateDraftModal
          onClose={() => setShowCreateModal(false)}
          onSuccess={(s) => {
            setShowCreateModal(false);
            onOpenInEditor(s.id);
          }}
        />
      )}

      {/* Clone Modal */}
      {showCloneModal && (
        <CloneModal
          scenario={showCloneModal}
          onClose={() => setShowCloneModal(null)}
          onSuccess={(s) => {
            setShowCloneModal(null);
            fetchScenarios();
            onOpenInEditor(s.id);
          }}
        />
      )}

      {/* Details Drawer */}
      {selectedId && (
        <ScenarioDetailsPanel
          scenarioId={selectedId}
          onClose={() => setSelectedId(null)}
          onRefresh={() => { setSelectedId(null); fetchScenarios(); }}
          onOpenInEditor={onOpenInEditor}
        />
      )}
    </div>
  );
}
