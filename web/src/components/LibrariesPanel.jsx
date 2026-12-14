import { useEffect, useMemo, useState, useCallback } from 'react';
import { ChevronDown, ChevronRight, Beaker, Wrench, Layers, Search, RefreshCw } from 'lucide-react';
import useStore from '../store/useStore';
import { SimulationDemoManager } from '../utils/SimulationDemoManager';
import {
  FALLBACK_COMPONENTS,
  FALLBACK_PHYSICS_LABS,
  fetchLibrariesCatalog,
  filterLibraryItems,
  isDemoLoadLab,
} from '../services/librariesApi';

export default function LibrariesPanel() {
  const addShape3D = useStore((s) => s.addShape3D);
  const simulationPreset = useStore((s) => s.simulationPreset);

  const [physicsLabs, setPhysicsLabs] = useState(FALLBACK_PHYSICS_LABS);
  const [components, setComponents] = useState(FALLBACK_COMPONENTS);
  const [catalogSource, setCatalogSource] = useState('loading');
  const [query, setQuery] = useState('');
  const [expanded, setExpanded] = useState({
    labs: true,
    components: true,
  });

  const loadCatalog = useCallback(async (signal) => {
    setCatalogSource('loading');
    try {
      const res = await fetchLibrariesCatalog({ signal });
      setPhysicsLabs(res.physicsLabs);
      setComponents(res.components);
      setCatalogSource(res.source);
    } catch (err) {
      if (err?.name !== 'AbortError') {
        setCatalogSource('offline_fallback');
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadCatalog(controller.signal);
    return () => controller.abort();
  }, [loadCatalog]);

  const filteredLabs = useMemo(() => filterLibraryItems(physicsLabs, query), [physicsLabs, query]);
  const filteredComponents = useMemo(() => filterLibraryItems(components, query), [components, query]);

  const toggleSection = (section) => {
    setExpanded((prev) => ({ ...prev, [section]: !prev[section] }));
  };

  const handleLaunchLab = (lab) => {
    const store = useStore.getState();
    store.setActiveWorkspace(lab.workspace || 'simulate');
    if (isDemoLoadLab(lab)) {
      SimulationDemoManager.loadDemo(lab.id, store);
    } else {
      store.setSimulationPreset(lab.id);
    }
    store.setIsPlaying(true);
  };

  const handleInsertComponent = (comp) => {
    useStore.setState({ activeWorkspace: 'design', is3DView: true });
    // Drop catalogue id so addShape3D mints a unique instance id via withEntityIdentity.
    const { id: _catalogueId, ...template } = comp;
    addShape3D(template);
  };

  return (
    <div className="flex-1 overflow-hidden flex flex-col">
      {/* Search + catalog provenance bar */}
      <div className="px-2.5 py-2 border-b border-slate-200 dark:border-slate-800 space-y-1.5 shrink-0">
        <div className="relative flex items-center">
          <Search size={12} className="absolute left-2.5 text-slate-400 pointer-events-none" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter labs & components..."
            className="w-full pl-7 pr-2 py-1 text-[11px] rounded-md bg-slate-200/70 dark:bg-slate-900 border border-slate-300 dark:border-slate-700/80 text-slate-800 dark:text-slate-200 placeholder-slate-500 focus:outline-none focus:border-primary"
          />
        </div>
        <div className="flex items-center justify-between text-[10px] text-slate-500">
          <span className="flex items-center gap-1.5">
            <span
              className={`size-1.5 rounded-full ${
                catalogSource === 'backend'
                  ? 'bg-emerald-500'
                  : catalogSource === 'loading'
                    ? 'bg-sky-400 animate-pulse'
                    : 'bg-amber-500'
              }`}
            />
            {catalogSource === 'backend'
              ? 'Synced with /api/libraries'
              : catalogSource === 'loading'
                ? 'Loading catalog…'
                : 'Local fallback (backend offline)'}
          </span>
          <button
            type="button"
            onClick={() => loadCatalog()}
            className="p-0.5 text-slate-400 hover:text-slate-200 cursor-pointer"
            title="Refresh libraries from backend"
          >
            <RefreshCw size={11} className={catalogSource === 'loading' ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar">
        {/* Physics Labs section */}
        <div className="flex flex-col border-b border-slate-200 dark:border-slate-800">
          <div
            onClick={() => toggleSection('labs')}
            className="flex items-center justify-between px-1 py-1 bg-slate-200 dark:bg-slate-800/30 cursor-pointer group hover:bg-slate-300 dark:hover:bg-slate-800/50 border-b border-slate-200 dark:border-slate-800/50"
          >
            <div className="flex items-center gap-1">
              {expanded.labs ? (
                <ChevronDown size={14} className="text-slate-400" />
              ) : (
                <ChevronRight size={14} className="text-slate-400" />
              )}
              <span className="text-[11px] font-bold uppercase text-slate-500 flex items-center gap-1">
                <Wrench size={12} className="text-slate-400" />
                Physics Labs
              </span>
            </div>
            <span className="text-[10px] font-mono text-slate-500 pr-2">{filteredLabs.length}</span>
          </div>

          {expanded.labs && (
            <div className="p-2 space-y-1">
              {filteredLabs.length === 0 ? (
                <div className="text-[11px] text-slate-500 px-2 py-2">No matching physics labs.</div>
              ) : (
                filteredLabs.map((lab) => {
                  const isSelected = simulationPreset === lab.id;
                  return (
                    <button
                      key={lab.id}
                      type="button"
                      onClick={() => handleLaunchLab(lab)}
                      title={lab.description || lab.name}
                      className={`group w-full flex items-center gap-2 px-2.5 py-2 rounded-lg border transition-all cursor-pointer relative overflow-hidden text-left ${
                        isSelected
                          ? 'border-primary/40 bg-primary/10'
                          : 'border-transparent hover:border-primary/30 hover:bg-primary/5'
                      }`}
                      style={{ borderLeft: `3px solid ${lab.accent || '#38bdf8'}` }}
                    >
                      <Beaker
                        size={14}
                        className="shrink-0 transition-colors"
                        style={{ color: lab.accent || '#38bdf8' }}
                      />
                      <div className="min-w-0 flex-1">
                        <div className="text-[11px] font-medium text-slate-700 dark:text-slate-200 group-hover:text-primary transition-colors truncate">
                          {lab.name}
                        </div>
                        {lab.category && (
                          <div className="text-[9px] text-slate-500 truncate">{lab.category}</div>
                        )}
                      </div>
                      <span className="text-[9px] px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-500 dark:text-slate-400 uppercase font-mono shrink-0">
                        {lab.mode === '3d' ? '3D' : 'Lab'}
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          )}
        </div>

        {/* 3D Component Library section */}
        <div className="flex flex-col border-b border-slate-200 dark:border-slate-800">
          <div
            onClick={() => toggleSection('components')}
            className="flex items-center justify-between px-1 py-1 bg-slate-200 dark:bg-slate-800/30 cursor-pointer group hover:bg-slate-300 dark:hover:bg-slate-800/50 border-b border-slate-200 dark:border-slate-800/50"
          >
            <div className="flex items-center gap-1">
              {expanded.components ? (
                <ChevronDown size={14} className="text-slate-400" />
              ) : (
                <ChevronRight size={14} className="text-slate-400" />
              )}
              <span className="text-[11px] font-bold uppercase text-slate-500 flex items-center gap-1">
                <Layers size={12} className="text-slate-400" />
                Component Library
              </span>
            </div>
            <span className="text-[10px] font-mono text-slate-500 pr-2">{filteredComponents.length}</span>
          </div>

          {expanded.components && (
            <div className="p-2 space-y-1">
              {filteredComponents.length === 0 ? (
                <div className="text-[11px] text-slate-500 px-2 py-2">No matching components.</div>
              ) : (
                filteredComponents.map((comp) => (
                  <button
                    key={comp.id}
                    type="button"
                    onClick={() => handleInsertComponent(comp)}
                    title={comp.description || comp.name}
                    className="group w-full flex flex-col p-2.5 rounded-lg border border-transparent hover:border-primary/30 hover:bg-primary/5 transition-all cursor-pointer text-left"
                  >
                    <div className="flex items-center justify-between gap-2 w-full">
                      <span className="text-[11px] font-bold text-slate-700 dark:text-slate-200 group-hover:text-primary transition-colors flex items-center gap-2 truncate">
                        <Layers size={12} className="text-slate-400 group-hover:text-primary shrink-0" />
                        <span className="truncate">{comp.name}</span>
                      </span>
                      <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-slate-200 dark:bg-slate-800 text-slate-500 dark:text-slate-400 font-medium capitalize shrink-0">
                        {String(comp.material || 'generic').replace(/_/g, ' ')}
                      </span>
                    </div>
                    {comp.category && (
                      <span className="text-[9px] text-slate-500 mt-0.5 pl-5">{comp.category}</span>
                    )}
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
