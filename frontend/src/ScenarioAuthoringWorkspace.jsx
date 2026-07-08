import React, { useState, useEffect, useRef, useCallback } from 'react';
import CytoscapeComponent from 'react-cytoscapejs';
import cytoscape from 'cytoscape';

export default function ScenarioAuthoringWorkspace({ scenarioId = 'workspace_draft', onBack }) {
  const [elements, setElements] = useState([]);
  const [selectedNode, setSelectedNode] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);
  
  // Authoring states
  const [nodeTitle, setNodeTitle] = useState('');
  const [nodeType, setNodeType] = useState('clinical_state');
  const [nodeDesc, setNodeDesc] = useState('');
  const [mediaUrl, setMediaUrl] = useState('');
  
  const [validationMessages, setValidationMessages] = useState([]);
  
  // Connection states
  const [isConnecting, setIsConnecting] = useState(false);
  const [sourceNodeId, setSourceNodeId] = useState(null);
  
  // Preview Mode
  const [isPreviewMode, setIsPreviewMode] = useState(false);

  // Track loaded scenario status so we can block Save on non-drafts
  const [scenarioStatus, setScenarioStatus] = useState(null);
  const [activeDraftId, setActiveDraftId] = useState(scenarioId);

  const cyRef = useRef(null);
  const isConnectingRef = useRef(false);
  const sourceNodeIdRef = useRef(null);

  const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:5050";

  // Fetch scenario data on mount (or when scenarioId changes)
  useEffect(() => {
    setActiveDraftId(scenarioId);
    setScenarioStatus(null);
    const loadScenario = async () => {
      try {
        // /api/expert/scenarios/ works for any lifecycle status
        const res = await fetch(`${API_BASE_URL}/api/expert/scenarios/${scenarioId}`);
        if (!res.ok) throw new Error('Scenario not found');
        const data = await res.json();

        // The API returns { scenario: <full JSON>, summary: <meta> } or just the raw JSON
        const scenarioData = data.scenario || data;
        const summaryStatus = data.summary?.status || null;
        setScenarioStatus(summaryStatus);

        const cyEls = [];
        const startNodeId = scenarioData.start_node || 'start';

        if (scenarioData.nodes && Object.keys(scenarioData.nodes).length > 0) {
          let hasEndNodeReference = false;
          
          Object.entries(scenarioData.nodes).forEach(([nodeId, nodeData], idx) => {
            cyEls.push({
              data: {
                id: nodeId,
                label: nodeData.question || `Node ${nodeId}`,
                type: nodeId === startNodeId ? 'start' : (nodeData.type || 'clinical_state'),
                description: nodeData.clinical_state?.patient_status || '',
                mediaUrl: nodeData.clinical_state?.mediaUrl || ''
              },
              position: { x: 100 + (idx % 4) * 250, y: 100 + Math.floor(idx / 4) * 180 }
            });
            Object.entries(nodeData.options || {}).forEach(([optId, opt]) => {
              if (opt.next_node) {
                if (opt.next_node === 'END') hasEndNodeReference = true;
                cyEls.push({
                  data: {
                    id: `edge_${nodeId}_${opt.next_node}_${optId}`,
                    source: nodeId,
                    target: opt.next_node,
                    label: opt.text || 'Transition'
                  }
                });
              }
            });
          });

          // Synthesize an END node if edges point to it but it doesn't exist in the JSON
          if (hasEndNodeReference && !scenarioData.nodes['END']) {
            cyEls.push({
              data: {
                id: 'END',
                label: 'End of Simulation',
                type: 'outcome',
                description: 'Simulation terminates here.'
              },
              position: { x: 1000, y: 500 } // Distinct default position
            });
          }

          setElements(cyEls);
        } else {
          setElements([{ data: { id: 'start', label: 'Start Scenario', type: 'start' }, position: { x: 100, y: 100 } }]);
        }
      } catch (err) {
        console.error('Error loading scenario:', err);
        setElements([{ data: { id: 'start', label: 'Start Scenario', type: 'start' }, position: { x: 100, y: 100 } }]);
      }
    };
    loadScenario();
  }, [scenarioId]);

  const handleNodeClick = useCallback((event) => {
    const node = event.target;
    if (isConnectingRef.current && sourceNodeIdRef.current) {
      const targetId = node.id();
      if (sourceNodeIdRef.current !== targetId && cyRef.current) {
        cyRef.current.add({
          group: 'edges',
          data: { id: `edge_${sourceNodeIdRef.current}_${targetId}_${Date.now()}`, source: sourceNodeIdRef.current, target: targetId, label: 'Transition' }
        });
      }
      isConnectingRef.current = false;
      sourceNodeIdRef.current = null;
      setIsConnecting(false);
    } else {
      setSelectedNode({
        id: node.id(),
        label: node.data('label') || '',
        type: node.data('type') || 'clinical_state',
        description: node.data('description') || '',
        mediaUrl: node.data('mediaUrl') || ''
      });
      setNodeTitle(node.data('label') || '');
      setNodeType(node.data('type') || 'clinical_state');
      setNodeDesc(node.data('description') || '');
      setMediaUrl(node.data('mediaUrl') || '');
      setSelectedEdge(null);
    }
  }, []);

  const handleEdgeClick = useCallback((event) => {
    const edge = event.target;
    setSelectedEdge({ id: edge.id() });
    setSelectedNode(null);
  }, []);

  const bgTap = useCallback((e) => {
    if (e.target === cyRef.current) {
      setSelectedNode(null);
      setSelectedEdge(null);
      if (isConnectingRef.current) {
        isConnectingRef.current = false;
        sourceNodeIdRef.current = null;
        setIsConnecting(false);
      }
    }
  }, []);

  const addNode = () => {
    const newNodeId = `node_${Date.now()}`;
    const newNode = {
      group: 'nodes',
      data: { id: newNodeId, label: 'New Node', type: 'clinical_state' },
      position: { x: Math.random() * 400 + 100, y: Math.random() * 400 + 100 }
    };
    if (cyRef.current) cyRef.current.add(newNode);
    else setElements(prev => [...prev, newNode]);
  };

  const deleteSelected = () => {
    if (selectedNode && cyRef.current) {
      cyRef.current.getElementById(selectedNode.id).remove();
      setSelectedNode(null);
    } else if (selectedEdge && cyRef.current) {
      cyRef.current.getElementById(selectedEdge.id).remove();
      setSelectedEdge(null);
    }
  };

  const saveNodeData = () => {
    if (selectedNode && cyRef.current) {
      // Write directly to the Cytoscape node data so saveScenario
      // reads back the correct edited values from cyRef.current.nodes()
      const cyNode = cyRef.current.getElementById(selectedNode.id);
      if (cyNode.length > 0) {
        cyNode.data('label', nodeTitle);
        cyNode.data('type', nodeType);
        cyNode.data('description', nodeDesc);
        cyNode.data('mediaUrl', mediaUrl);
      }
      // Keep selectedNode in sync so the panel reflects the saved state
      setSelectedNode(prev => ({ ...prev, label: nodeTitle, type: nodeType, description: nodeDesc, mediaUrl }));
    }
  };

  const startConnection = () => {
    if (selectedNode) {
      sourceNodeIdRef.current = selectedNode.id;
      isConnectingRef.current = true;
      setIsConnecting(true); // purely for visual button state
    }
  };

  const saveScenario = async () => {
    // Block Save for non-draft scenarios — they must be cloned first
    if (scenarioStatus && scenarioStatus !== 'draft') {
      setValidationMessages([`⚠️ Cannot save: "${scenarioId}" is ${scenarioStatus}. Use "Clone to Draft" to create an editable copy.`]);
      return;
    }

    if (!cyRef.current) return;
    
    const nodes = {};
    let start_node = null;
    const cyNodes = cyRef.current.nodes();
    const cyEdges = cyRef.current.edges();

    cyNodes.forEach(node => {
      const id = node.id();
      const type = node.data('type');
      if (type === 'start') start_node = id;
      const mediaUrlVal = node.data('mediaUrl') || '';
      nodes[id] = {
        question: node.data('label') || `Node ${id}`,
        type: type,
        clinical_state: {
          patient_status: node.data('description') || '',
          mediaUrl: mediaUrlVal
        },
        evidence_assets: mediaUrlVal ? [{
          id: `media_${Date.now()}`,
          type: 'image',
          source: mediaUrlVal
        }] : [],
        options: {}
      };
    });

    cyEdges.forEach(edge => {
      const source = edge.data('source');
      const target = edge.data('target');
      const label = edge.data('label');
      if (nodes[source]) {
        const optId = `opt_${Math.random().toString(36).substr(2, 9)}`;
        nodes[source].options[optId] = {
          text: label || 'Transition',
          next_node: target,
          scoring: {
            diagnostic_accuracy: 0, patient_safety: 0, guideline_adherence: 0,
            resource_utilization: 0, time_to_intervention: 0, communication: 0
          },
          evidence_pathways: {}
        };
      }
    });

    if (!start_node && cyNodes.length > 0) start_node = cyNodes[0].id();

    console.log('[Save] PUT /api/expert/drafts/' + activeDraftId);
    console.log('[Save] Payload nodes:', Object.keys(nodes));

    try {
      const res = await fetch(`${API_BASE_URL}/api/expert/drafts/${activeDraftId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ nodes, start_node, actor: 'Medical Educator' })
      });
      const data = await res.json();
      console.log('[Save] Response', res.status, data);
      if (res.ok) {
        setValidationMessages(['✅ Scenario saved successfully to backend.']);
      } else {
        setValidationMessages([`Warning: Save failed - ${data.error}`]);
      }
    } catch (e) {
      console.error('[Save] fetch error:', e);
      setValidationMessages([`Warning: Save failed - ${e.message}`]);
    }
  };

  const handleSaveAs = async () => {
    const newId = window.prompt("Enter new Scenario ID (e.g. acs_stemi_002):");
    if (!newId) return;
    const newTitle = window.prompt("Enter new Scenario Title:", "Cloned Scenario");
    if (!newTitle) return;

    try {
      const res = await fetch(`${API_BASE_URL}/api/expert/scenarios/${activeDraftId}/clone`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ new_id: newId, new_title: newTitle, cloned_by: "Workspace Author" })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Failed to clone.");
      
      setValidationMessages([`✅ Cloned successfully to ${newId}. Context switched.`]);
      setActiveDraftId(newId);
      setScenarioStatus("draft");
    } catch (e) {
      setValidationMessages([`❌ Clone Error: ${e.message}`]);
    }
  };

  const runValidation = () => {
    const msgs = [];
    if (cyRef.current) {
      const nodes = cyRef.current.nodes();
      nodes.forEach(node => {
        if (node.id() !== 'start' && node.indegree() === 0) {
          msgs.push(`Warning: Node "${node.data('label')}" is unreachable (no incoming branches).`);
        }
        if (node.outdegree() === 0 && node.data('type') !== 'outcome') {
          msgs.push(`Warning: Node "${node.data('label')}" is a dead end but not marked as an Outcome.`);
        }
      });
      if (msgs.length === 0) {
        msgs.push("✅ Validation passed. No obvious structural issues.");
      }
    }
    setValidationMessages(msgs);
  };

  return (
    <div className="flex h-screen bg-[#0b0f1a] text-white">
      {/* LEFT SIDEBAR: Tools & Validation */}
      {!isPreviewMode && (
      <div className="w-64 shrink-0 bg-gray-900 border-r border-gray-700 flex flex-col">
        <div className="p-4 border-b border-gray-700 flex items-center gap-2">
          <button onClick={onBack} className="text-gray-400 hover:text-white">◀ Back</button>
          <h1 className="font-bold">Authoring</h1>
        </div>
        <div className="p-4 space-y-4">
          <h2 className="text-sm font-bold uppercase tracking-wider text-gray-500">Actions</h2>

          {/* Status banner for non-draft scenarios */}
          {scenarioStatus && scenarioStatus !== 'draft' && (
            <div className="bg-amber-900/40 border border-amber-500/40 rounded p-2 text-xs text-amber-300">
              <p className="font-bold mb-1">⚠️ Read-Only View</p>
              <p>Status: <span className="uppercase font-mono">{scenarioStatus}</span></p>
              <p className="mt-1 text-amber-400/80">Clone to Draft from the Catalog to edit.</p>
            </div>
          )}

          <button
            onClick={saveScenario}
            disabled={scenarioStatus && scenarioStatus !== 'draft'}
            className={`w-full py-2 rounded text-sm font-bold shadow mb-2 ${scenarioStatus && scenarioStatus !== 'draft' ? 'bg-gray-700 text-gray-500 cursor-not-allowed' : 'bg-amber-600 hover:bg-amber-500'}`}
          >
            💾 Save to Backend
          </button>
          <button
            onClick={handleSaveAs}
            className="w-full py-2 bg-indigo-700 hover:bg-indigo-600 rounded text-sm font-bold shadow mb-4"
          >
            📑 Save As...
          </button>
          <button onClick={addNode} className="w-full py-2 bg-blue-600 hover:bg-blue-500 rounded text-sm font-bold">
            + Create Node
          </button>
          <button onClick={startConnection} disabled={!selectedNode} className={`w-full py-2 rounded text-sm font-bold ${selectedNode ? 'bg-indigo-600 hover:bg-indigo-500' : 'bg-gray-700 text-gray-500'}`}>
            {isConnecting ? "Select Target..." : "↳ Create Branch"}
          </button>
          <button onClick={deleteSelected} disabled={!selectedNode && !selectedEdge} className={`w-full py-2 rounded text-sm font-bold ${selectedNode || selectedEdge ? 'bg-red-600 hover:bg-red-500' : 'bg-gray-700 text-gray-500'}`}>
            🗑 Delete Selected
          </button>
          
          <hr className="border-gray-700 my-4" />
          
          <h2 className="text-sm font-bold uppercase tracking-wider text-gray-500">Validation & Preview</h2>
          <button onClick={runValidation} className="w-full py-2 bg-emerald-600 hover:bg-emerald-500 rounded text-sm font-bold mb-2">
            ✓ Validate Scenario
          </button>
          <button onClick={() => setIsPreviewMode(true)} className="w-full py-2 bg-purple-600 hover:bg-purple-500 rounded text-sm font-bold">
            ▶ Enter Preview Mode
          </button>
          
          <div className="mt-2 text-xs space-y-2">
            {validationMessages.map((msg, i) => (
              <div key={i} className={`p-2 rounded ${msg.startsWith('Warning') ? 'bg-yellow-900/50 text-yellow-300' : 'bg-green-900/50 text-green-300'}`}>
                {msg}
              </div>
            ))}
          </div>
        </div>
      </div>
      )}

      {/* GRAPH CANVAS */}
      <div className="flex-1 relative">
        {isPreviewMode && (
          <div className="absolute top-4 right-4 z-10 flex gap-2">
            <div className="bg-purple-600 px-4 py-2 rounded-full font-bold shadow-lg animate-pulse">
              Preview Mode Active
            </div>
            <button onClick={() => setIsPreviewMode(false)} className="bg-gray-700 hover:bg-gray-600 px-4 py-2 rounded-full font-bold shadow-lg text-white">
              Exit Preview
            </button>
          </div>
        )}
        {isConnecting && !isPreviewMode && (
          <div className="absolute top-4 left-1/2 transform -translate-x-1/2 bg-blue-600 px-4 py-2 rounded-full font-bold shadow-lg z-10">
            Click on the target node to complete the branch...
            <button onClick={() => setIsConnecting(false)} className="ml-4 underline text-sm hover:text-gray-300">Cancel</button>
          </div>
        )}
        <CytoscapeComponent
          elements={elements}
          style={{ width: '100%', height: '100%' }}
          cy={(cy) => {
            cyRef.current = cy;
            // Explicitly unbind and rebind on every render cycle to ensure listeners
            // survive react-cytoscapejs internal patches and always capture fresh state.
            cy.removeListener('tap', 'node', handleNodeClick);
            cy.removeListener('tap', 'edge', handleEdgeClick);
            cy.removeListener('tap', bgTap);

            cy.on('tap', 'node', handleNodeClick);
            cy.on('tap', 'edge', handleEdgeClick);
            cy.on('tap', bgTap);
          }}
          stylesheet={[
            {
              selector: 'node',
              style: {
                label: 'data(label)',
                'background-color': '#4b5563',
                'color': '#fff',
                'text-valign': 'center',
                'text-halign': 'center',
                'font-size': '10px',
                'width': 120,
                'height': 40,
                'shape': 'round-rectangle',
                'border-width': 2,
                'border-color': '#1f2937'
              }
            },
            {
              selector: 'node[type = "start"]',
              style: { 'background-color': '#10b981' }
            },
            {
              selector: 'node[type = "decision"]',
              style: { 'shape': 'diamond', 'width': 80, 'height': 80, 'background-color': '#f59e0b', 'text-margin-y': 10 }
            },
            {
              selector: 'node[type = "outcome"]',
              style: { 'background-color': '#ef4444', 'shape': 'ellipse', 'width': 80, 'height': 80, 'border-color': '#fff' }
            },
            {
              selector: 'node:selected',
              style: { 'border-color': '#60a5fa', 'border-width': 4 }
            },
            {
              selector: 'edge',
              style: {
                'width': 2,
                'line-color': '#475569',
                'target-arrow-color': '#475569',
                'target-arrow-shape': 'triangle',
                'curve-style': 'bezier',
                'label': 'data(label)',
                'font-size': '10px',
                'color': '#94a3b8',
                'text-rotation': 'autorotate'
              }
            },
            {
              selector: 'edge:selected',
              style: {
                'line-color': '#60a5fa',
                'target-arrow-color': '#60a5fa',
                'width': 4
              }
            }
          ]}
        />
      </div>

      {/* RIGHT SIDEBAR: Editor */}
      {selectedNode && !isPreviewMode && (
        <div className="absolute right-0 top-0 h-full z-50 w-80 bg-gray-900 border-l border-gray-700 flex flex-col shadow-2xl">
          <div className="p-4 border-b border-gray-700">
            <h2 className="font-bold text-indigo-400">Edit Node</h2>
          </div>
          <div className="p-4 space-y-4 flex-1 overflow-y-auto">
            <div>
              <label className="block text-xs font-bold text-gray-400 mb-1">Title</label>
              <input 
                value={nodeTitle} 
                onChange={e => setNodeTitle(e.target.value)} 
                className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-400 mb-1">Type</label>
              <select 
                value={nodeType} 
                onChange={e => setNodeType(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white"
              >
                <option value="start">Start Scenario</option>
                <option value="clinical_state">Clinical State</option>
                <option value="decision">Decision Gate</option>
                <option value="outcome">Outcome</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-400 mb-1">Description / Narrative</label>
              <textarea 
                value={nodeDesc} 
                onChange={e => setNodeDesc(e.target.value)}
                rows={4}
                className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white resize-none"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-gray-400 mb-1">Evidence (Media URL)</label>
              <input 
                value={mediaUrl} 
                onChange={e => setMediaUrl(e.target.value)} 
                placeholder="e.g. /media/synthetic_stemi_12lead.jpg"
                className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white"
              />
              <p className="text-[10px] text-gray-500 mt-1">Assign images, ECGs, or ultrasound videos to this node.</p>
            </div>
            <button onClick={saveNodeData} className="w-full py-2 bg-indigo-600 hover:bg-indigo-500 rounded text-sm font-bold mt-4">
              Save Changes
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
