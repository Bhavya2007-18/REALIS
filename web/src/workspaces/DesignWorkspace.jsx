import { useState, useRef, useEffect } from 'react'
import { MousePointer2, Move, RefreshCw, Square, Circle, Ruler, PencilRuler, Video, Grid, Plus, Minus, SkipBack, Play, SkipForward, Cpu, Infinity as InfinityIcon, Box, Layers, FlipHorizontal, Ruler as DimIcon, Hexagon, CircleDashed, Globe, Cylinder, Cone, Maximize, Activity, Copy, Trash2, Scaling, PenTool, Download } from 'lucide-react'
import { SimulationDemoManager, PRESET_CATALOG } from '../utils/SimulationDemoManager';
import useStore from '../store/useStore'
import Viewport3D from '../components/Viewport3D'
import CommandLine from '../components/CommandLine'
import SceneFileActions from '../components/SceneFileActions'
import { normalizeDraftToSimObject } from '../utils/draftEntityAdapter'
import { newEntityId, withEntityIdentity } from '../scene/entity'
import { exportScene } from '../services/exportManager'
import { buildExtrude2DPayload } from '../scene/extract2DProfileForCad'
import { createCrankSliderAssembly } from '../scene/crankSliderAssembly'

const CAD_API_BASE = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL || 'http://localhost:8000';

export default function DesignWorkspace() {
    const activeTool = useStore((s) => s.activeTool)
    const setActiveTool = useStore((s) => s.setActiveTool)
    const active3DTool = useStore((s) => s.active3DTool)
    const setActive3DTool = useStore((s) => s.setActive3DTool)
    const shapes3D = useStore((s) => s.shapes3D)

    
    const [snappingEnabled, setSnappingEnabled] = useState(true)
    const SNAP_THRESHOLD = 15;
    const [exportMenuOpen, setExportMenuOpen] = useState(false)
    const [exporting, setExporting] = useState(false)
    const [cadStatusMsg, setCadStatusMsg] = useState(null)
    const [isExtrudingCad, setIsExtrudingCad] = useState(false)
    const setCadExtrudeResult = useStore((s) => s.setCadExtrudeResult)

    
    const objects = useStore((s) => s.objects)
    const setObjects = useStore((s) => s.setObjects)
    const selectedIds = useStore((s) => s.selectedIds)
    const selectEntities = useStore((s) => s.selectEntities)
    const layers = useStore(s => s.layers)
    const activeLayerId = useStore(s => s.activeLayerId)
    const duplicateObjects = useStore(s => s.duplicateObjects)
    const deleteObjects = useStore(s => s.deleteObjects)
    const mirrorObjects = useStore(s => s.mirrorObjects)
    const beginHistoryGesture = useStore(s => s.beginHistoryGesture)
    const endHistoryGesture = useStore(s => s.endHistoryGesture)
    const [isDrawing, setIsDrawing] = useState(false)
    const [currentAction, setCurrentAction] = useState(null)
    const [isSimulating, setIsSimulating] = useState(false)

    /**
     * Click-to-select on the canvas. Every shape renderer below calls this, and
     * it delegates to the store's single selection path so the canvas, the 3D
     * viewport and the hierarchy always agree — including on `activeFileId`, the
     * primary selection the properties panel reads. Six shape renderers each
     * carried their own copy of this before, which is exactly how one of them
     * came to forget to update the primary.
     */
    const pickObject = (id, e) => {
        if (activeTool !== 'select') return
        const isMulti = e.shiftKey || e.ctrlKey || e.metaKey
        selectEntities([id], { additive: isMulti, toggle: isMulti })
    }

    
    const simulationFrames = useStore(s => s.simulationFrames)
    const setSimulationFrames = useStore(s => s.setSimulationFrames)
    const isPlaying = useStore(s => s.isPlaying)
    const togglePlayback = useStore(s => s.togglePlayback)
    const resetPlayback = useStore(s => s.resetPlayback)
    const currentFrameIndex = useStore(s => s.currentFrameIndex)
    const setCurrentFrameIndex = useStore(s => s.setCurrentFrameIndex)
    const setSimTime = useStore(s => s.setSimTime)
    const simulationSettings = useStore(s => s.simulationSettings)

    
    const svgRef = useRef(null)

    const [zoomLevel, setZoomLevel] = useState(1.0)
    const showGrid = useStore(s => s.showGrid)
    const toggleGrid = useStore(s => s.toggleGrid)
    const [viewMode, setViewMode] = useState('top') 
    const is3DMode = useStore(s => s.is3DView)
    const setIs3DView = useStore(s => s.setIs3DView)
    const [isSplitView, setIsSplitView] = useState(false)
    const [pan, setPan] = useState({ x: 0, y: 0 })
    const panRef = useRef({ x: 0, y: 0, startX: 0, startY: 0, panning: false })
    const [snapPoint, setSnapPoint] = useState(null)
    const [cursorPos, setCursorPos] = useState({ x: 0, y: 0 })

    const handleExtrude2DToCad = async () => {
        const primaryObj = objects.find((o) => selectedIds.includes(o.id)) ||
            objects.find((o) => ['rect', 'circle', 'polygon'].includes(o.type));
        const built = buildExtrude2DPayload(primaryObj, objects, { thicknessMm: 12 });
        if (!built.ok) {
            setCadStatusMsg({ ok: false, text: built.error });
            return;
        }
        setIsExtrudingCad(true);
        setCadStatusMsg({ ok: true, text: 'Extruding 2D profile with build123d (subtracting interior bores)…' });
        try {
            const res = await fetch(`${CAD_API_BASE}/api/cad/extrude_2d`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(built.payload),
            });
            if (!res.ok) {
                const err = await res.json().catch(() => ({}));
                throw new Error(err.detail || `CAD extrusion failed (HTTP ${res.status})`);
            }
            const artifact = await res.json();
            setCadExtrudeResult(artifact);
            const boreCount = Object.keys(artifact.named_faces || {}).length;
            setCadStatusMsg({
                ok: true,
                text: `B-Rep solid ready: ${(artifact.volume_m3 * 1e6).toFixed(1)} cm³, ${boreCount} tagged bore(s)`,
            });
            setIs3DView(true);
        } catch (err) {
            setCadStatusMsg({ ok: false, text: err.message });
        } finally {
            setIsExtrudingCad(false);
        }
    };

    const handleQuickLoadCrankSlider = () => {
        const asm = createCrankSliderAssembly();
        useStore.setState({
            objects: [],
            shapes3D: asm.shapes3D,
            constraints: asm.constraints,
            boundaryConditions: asm.boundaryConditions,
            simulationSettings: { ...useStore.getState().simulationSettings, ...asm.simulationSettings },
            simulationPreset: 'crank_slider_v1',
            cadExtrudeResult: null,
            femResult: null,
            femConvergence: null,
            lastProvenance: {},
            is3DView: true,
        });
        setCadStatusMsg({ ok: true, text: 'Loaded canonical 4-body / 4-joint Crank–Slider v1 assembly.' });
    };

    const handleZoomIn = () => setZoomLevel(prev => Math.min(prev + 0.2, 4.0))
    const handleZoomOut = () => setZoomLevel(prev => Math.max(prev - 0.2, 0.25))

    

    const rotateView = () => {
        const modes = ['top', 'front', 'side']
        const nextIndex = (modes.indexOf(viewMode) + 1) % modes.length
        setViewMode(modes[nextIndex])
    }

    const getRotation = () => {
        switch (viewMode) {
            case 'top': return { rotateX: 0, rotateY: 0, rotateZ: 0 }
            case 'front': return { rotateX: 0, rotateY: 0, rotateZ: 0 }
            case 'side': return { rotateX: 0, rotateY: 0, rotateZ: 0 }
            default: return { rotateX: 0, rotateY: 0, rotateZ: 0 }
        }
    }

    const typedCoordinates = useStore((s) => s.typedCoordinates)
    const setTypedCoordinates = useStore((s) => s.setTypedCoordinates)

    
    useEffect(() => {
        if (typedCoordinates && !is3DMode) {
            if (!isDrawing) {
                
                handlePointerDown({
                    preventDefault: () => { }, target: { tagName: 'svg' },
                    clientX: 0, clientY: 0, 
                    _typedOverride: typedCoordinates
                });
            } else {
                
                handlePointerMove({
                    preventDefault: () => { },
                    clientX: 0, clientY: 0,
                    _typedOverride: typedCoordinates
                });

                
                if (currentAction?.type !== 'create_polyline') {
                    handlePointerUp();
                } else {
                    
                    handlePointerDown({
                        preventDefault: () => { }, target: { tagName: 'svg' },
                        clientX: 0, clientY: 0,
                        _typedOverride: typedCoordinates
                    });
                }
            }
            setTypedCoordinates(null);
        }
    }, [typedCoordinates, isDrawing, is3DMode]);

    
    useEffect(() => {
        let animationFrame;
        if (isPlaying && simulationFrames.length > 0) {
            const numFrames = simulationFrames.length;

            const animate = () => {
                setCurrentFrameIndex((prevIndex) => {
                    const nextIndex = prevIndex + 1;
                    if (nextIndex >= numFrames) {
                        togglePlayback(); 
                        return prevIndex;
                    }
                    setSimTime(simulationFrames[nextIndex].time);
                    return nextIndex;
                });
                
                
                animationFrame = requestAnimationFrame(animate);
            };
            animationFrame = requestAnimationFrame(animate);
        }
        return () => cancelAnimationFrame(animationFrame);
    }, [isPlaying, simulationFrames, togglePlayback, setCurrentFrameIndex, setSimTime]);

    
    const getRenderObjects = () => {
        if (!simulationFrames || simulationFrames.length === 0 || currentFrameIndex === 0) {
            return objects;
        }

        const frame = simulationFrames[currentFrameIndex];
        return objects.map(obj => {
            const simState = frame.states.find(s => s.id === obj.id);
            if (simState) {
                
                
                
                return {
                    ...obj,
                    x: simState.position.x,
                    y: simState.position.z,
                    cx: simState.position.x, 
                    cy: simState.position.z, 
                    y_override: simState.position.y,
                    rotation: simState.rotation.z 
                };
            }
            return obj;
        });
    };

    
    const visibleLayerIds = new Set(layers.filter(l => l.visible).map(l => l.id))
    const allObjects = isPlaying || (simulationFrames.length > 0 && currentFrameIndex > 0)
        ? getRenderObjects()
        : objects
    // Rendering derives visibility from layer visibility AND the per-object
    // `visible` flag (default true). Selection/transform still target hidden ids.
    const renderedObjects = allObjects.filter(o => (!o.layerId || visibleLayerIds.has(o.layerId)) && o.visible !== false)


    
    const getRelativeCoordinates = (e) => {
        if (e._typedOverride) return e._typedOverride;

        if (!svgRef.current) return { x: 0, y: 0 }
        const svg = svgRef.current

        
        const pt = svg.createSVGPoint()
        pt.x = e.clientX
        pt.y = e.clientY

        const cursorPt = pt.matrixTransform(svg.getScreenCTM().inverse())

        return {
            x: cursorPt.x,
            y: cursorPt.y
        }
    }

    const findSnapPoint = (px, py, excludeId = null) => {
        if (!snappingEnabled) return { x: px, y: py, snapped: false };
        let closestDist = SNAP_THRESHOLD;
        let snapPoint = { x: px, y: py, snapped: false };

        const getClosestPointOnSegment = (p, p1, p2) => {
            const l2 = (p1.x - p2.x) ** 2 + (p1.y - p2.y) ** 2;
            if (l2 === 0) return { ...p1, dist: Math.sqrt((p.x - p1.x) ** 2 + (p.y - p1.y) ** 2) };
            let t = ((p.x - p1.x) * (p2.x - p1.x) + (p.y - p1.y) * (p2.y - p1.y)) / l2;
            t = Math.max(0, Math.min(1, t));
            const proj = { x: p1.x + t * (p2.x - p1.x), y: p1.y + t * (p2.y - p1.y) };
            return { ...proj, dist: Math.sqrt((p.x - proj.x) ** 2 + (p.y - proj.y) ** 2) };
        };

        const getLineIntersection = (p0, p1, p2, p3) => {
            const s1_x = p1.x - p0.x, s1_y = p1.y - p0.y;
            const s2_x = p3.x - p2.x, s2_y = p3.y - p2.y;
            const denom = -s2_x * s1_y + s1_x * s2_y;
            if (denom === 0) return null; 
            const s = (-s1_y * (p0.x - p2.x) + s1_x * (p0.y - p2.y)) / denom;
            const t = (s2_x * (p0.y - p2.y) - s2_y * (p0.x - p2.x)) / denom;
            if (s >= 0 && s <= 1 && t >= 0 && t <= 1) {
                return { x: p0.x + (t * s1_x), y: p0.y + (t * s1_y) };
            }
            return null;
        };

        
        if (showGrid) {
            const gridSize = 50; 
            const gridX = Math.round(px / gridSize) * gridSize;
            const gridY = Math.round(py / gridSize) * gridSize;
            if (Math.abs(px - gridX) < closestDist && Math.abs(py - gridY) < closestDist) {
                closestDist = Math.max(Math.abs(px - gridX), Math.abs(py - gridY));
                snapPoint = { x: gridX, y: gridY, snapped: true, type: 'grid' };
            }
        }

        
        objects.forEach(obj => {
            if (obj.id === excludeId) return;

            
            if (obj.layerId) {
                const layer = layers.find(l => l.id === obj.layerId);
                if (layer && !layer.visible) return;
            }

            const pts = [];
            if (obj.type === 'rect') {
                pts.push({ x: obj.x, y: obj.y, type: 'endpoint' }); 
                pts.push({ x: obj.x + obj.width, y: obj.y, type: 'endpoint' }); 
                pts.push({ x: obj.x, y: obj.y + obj.height, type: 'endpoint' }); 
                pts.push({ x: obj.x + obj.width, y: obj.y + obj.height, type: 'endpoint' }); 
                pts.push({ x: obj.x + obj.width / 2, y: obj.y + obj.height / 2, type: 'center' }); 
                
                pts.push({ x: obj.x + obj.width / 2, y: obj.y, type: 'midpoint' }); 
                pts.push({ x: obj.x + obj.width / 2, y: obj.y + obj.height, type: 'midpoint' }); 
                pts.push({ x: obj.x, y: obj.y + obj.height / 2, type: 'midpoint' }); 
                pts.push({ x: obj.x + obj.width, y: obj.y + obj.height / 2, type: 'midpoint' }); 
            } else if (obj.type === 'circle') {
                pts.push({ x: obj.cx, y: obj.cy, type: 'center' }); 
            } else if (obj.type === 'path' && obj.points) {
                
                obj.points.forEach((p) => {
                    pts.push({ x: p.x, y: p.y, type: 'endpoint' });
                });
                
                for (let i = 0; i < obj.points.length - 1; i++) {
                    pts.push({
                        x: (obj.points[i].x + obj.points[i + 1].x) / 2,
                        y: (obj.points[i].y + obj.points[i + 1].y) / 2,
                        type: 'midpoint'
                    });
                }
            } else if (obj.type === 'ruler' || obj.type === 'dimension') {
                pts.push({ x: obj.x1, y: obj.y1, type: 'endpoint' });
                pts.push({ x: obj.x2, y: obj.y2, type: 'endpoint' });
                pts.push({ x: (obj.x1 + obj.x2) / 2, y: (obj.y1 + obj.y2) / 2, type: 'midpoint' });
                const nearest = getClosestPointOnSegment({ x: px, y: py }, { x: obj.x1, y: obj.y1 }, { x: obj.x2, y: obj.y2 });
                if (nearest.dist < closestDist) pts.push({ x: nearest.x, y: nearest.y, type: 'nearest' });
            } else if (obj.type === 'polygon') {
                pts.push({ x: obj.cx, y: obj.cy, type: 'center' });
                const polyPts = [];
                for (let i = 0; i < obj.sides; i++) {
                    const angle = (Math.PI * 2 * i) / obj.sides - Math.PI / 2 + (obj.rotation || 0) * Math.PI / 180;
                    polyPts.push({ x: obj.cx + obj.r * Math.cos(angle), y: obj.cy + obj.r * Math.sin(angle) });
                }
                polyPts.forEach(p => pts.push({ ...p, type: 'endpoint' }));
                for (let i = 0; i < polyPts.length; i++) {
                    const nextP = polyPts[(i + 1) % polyPts.length];
                    pts.push({ x: (polyPts[i].x + nextP.x) / 2, y: (polyPts[i].y + nextP.y) / 2, type: 'midpoint' });
                }
            } else if (obj.type === 'arc') {
                pts.push({ x: obj.cx, y: obj.cy, type: 'center' });
                const startRad = (obj.startAngle - 90 + (obj.rotation || 0)) * Math.PI / 180;
                const endRad = (obj.endAngle - 90 + (obj.rotation || 0)) * Math.PI / 180;
                pts.push({ x: obj.cx + obj.r * Math.cos(startRad), y: obj.cy + obj.r * Math.sin(startRad), type: 'endpoint' });
                pts.push({ x: obj.cx + obj.r * Math.cos(endRad), y: obj.cy + obj.r * Math.sin(endRad), type: 'endpoint' });
                const midRad = (startRad + endRad) / 2;
                pts.push({ x: obj.cx + obj.r * Math.cos(midRad), y: obj.cy + obj.r * Math.sin(midRad), type: 'midpoint' });
            }

            pts.forEach(p => {
                const d = Math.sqrt((px - p.x) ** 2 + (py - p.y) ** 2);
                if (d < closestDist) {
                    closestDist = d;
                    snapPoint = { x: p.x, y: p.y, snapped: true, type: p.type || 'endpoint' };
                }
            });

            
            if (obj.type === 'rect') {
                const corners = [
                    { x: obj.x, y: obj.y }, { x: obj.x + obj.width, y: obj.y },
                    { x: obj.x + obj.width, y: obj.y + obj.height }, { x: obj.x, y: obj.y + obj.height }
                ];
                for (let i = 0; i < 4; i++) {
                    const nearest = getClosestPointOnSegment({ x: px, y: py }, corners[i], corners[(i + 1) % 4]);
                    if (nearest.dist < closestDist) {
                        closestDist = nearest.dist;
                        snapPoint = { x: nearest.x, y: nearest.y, snapped: true, type: 'nearest' };
                    }
                }
            } else if (obj.type === 'path' && obj.points) {
                for (let i = 0; i < obj.points.length - 1; i++) {
                    const nearest = getClosestPointOnSegment({ x: px, y: py }, obj.points[i], obj.points[i + 1]);
                    if (nearest.dist < closestDist) {
                        closestDist = nearest.dist;
                        snapPoint = { x: nearest.x, y: nearest.y, snapped: true, type: 'nearest' };
                    }
                }
            }
        });

        // 3. Line-Line Intersections with AABB Spatial Pre-Filtering around cursor (px, py)
        const SNAP_BOUNDS = 40;
        const nearMinX = px - SNAP_BOUNDS;
        const nearMaxX = px + SNAP_BOUNDS;
        const nearMinY = py - SNAP_BOUNDS;
        const nearMaxY = py + SNAP_BOUNDS;

        const candidateSegments = [];
        objects.forEach(obj => {
            if (obj.id === excludeId) return;

            const addSegIfNear = (p1, p2) => {
                const segMinX = Math.min(p1.x, p2.x);
                const segMaxX = Math.max(p1.x, p2.x);
                const segMinY = Math.min(p1.y, p2.y);
                const segMaxY = Math.max(p1.y, p2.y);

                if (segMaxX >= nearMinX && segMinX <= nearMaxX && segMaxY >= nearMinY && segMinY <= nearMaxY) {
                    candidateSegments.push([p1, p2]);
                }
            };

            if (obj.type === 'ruler' || obj.type === 'dimension') {
                addSegIfNear({ x: obj.x1, y: obj.y1 }, { x: obj.x2, y: obj.y2 });
            } else if (obj.type === 'rect') {
                const w = obj.width, h = obj.height;
                if (!obj.rotation) {
                    const c1 = { x: obj.x, y: obj.y };
                    const c2 = { x: obj.x + w, y: obj.y };
                    const c3 = { x: obj.x + w, y: obj.y + h };
                    const c4 = { x: obj.x, y: obj.y + h };
                    addSegIfNear(c1, c2);
                    addSegIfNear(c2, c3);
                    addSegIfNear(c3, c4);
                    addSegIfNear(c4, c1);
                }
            } else if (obj.type === 'path' && obj.points) {
                for (let i = 0; i < obj.points.length - 1; i++) {
                    addSegIfNear(obj.points[i], obj.points[i + 1]);
                }
            } else if (obj.type === 'polygon') {
                const polyPts = [];
                for (let i = 0; i < obj.sides; i++) {
                    const angle = (Math.PI * 2 * i) / obj.sides - Math.PI / 2 + (obj.rotation || 0) * Math.PI / 180;
                    polyPts.push({ x: obj.cx + obj.r * Math.cos(angle), y: obj.cy + obj.r * Math.sin(angle) });
                }
                for (let i = 0; i < polyPts.length; i++) {
                    addSegIfNear(polyPts[i], polyPts[(i + 1) % polyPts.length]);
                }
            }
        });

        for (let i = 0; i < candidateSegments.length; i++) {
            for (let j = i + 1; j < candidateSegments.length; j++) {
                const isect = getLineIntersection(candidateSegments[i][0], candidateSegments[i][1], candidateSegments[j][0], candidateSegments[j][1]);
                if (isect) {
                    const d = Math.sqrt((px - isect.x) ** 2 + (py - isect.y) ** 2);
                    if (d < closestDist) {
                        closestDist = d;
                        snapPoint = { x: isect.x, y: isect.y, snapped: true, type: 'intersection' };
                    }
                }
            }
        }

        return snapPoint;
    }

    const handlePointerDown = (e) => {
        e.preventDefault() 

        
        if (!is3DMode && ((e.button === 1) || (e.shiftKey && activeTool === 'select'))) {
            panRef.current = { ...panRef.current, startX: e.clientX, startY: e.clientY, panning: true }
            return
        }

        let { x, y } = getRelativeCoordinates(e)

        
        const snap = findSnapPoint(x, y);
        x = snap.x;
        y = snap.y;

        setIsDrawing(true)

        if (activeTool === 'select') {
            
            const isSvgElement = e.target.tagName === 'svg';
            if (!isSvgElement) {
                
                
                return;
            }

            
            // Clicking empty canvas clears the whole selection, including the 3D
            // bodies and the primary — leaving those set would keep the
            // properties panel showing a body the user just clicked away from.
            if (!e.shiftKey) useStore.getState().deselectAll()
            setCurrentAction({ type: 'select_window', startX: x, startY: y, currentX: x, currentY: y })

            return
        }

        if (activeTool === 'move' && selectedIds.length > 0) {
            beginHistoryGesture()
            setCurrentAction({ type: 'move', startX: x, startY: y, originalObjects: [...objects] })
            return
        }

        if (activeTool === 'scale' && selectedIds.length > 0) {
            beginHistoryGesture()
            
            const objToScale = objects.find(o => o.id === selectedIds[0])
            if (objToScale) {
                let cx = 0, cy = 0;
                if (objToScale.type === 'rect') { cx = objToScale.x + objToScale.width / 2; cy = objToScale.y + objToScale.height / 2; }
                else if (objToScale.type === 'circle' || objToScale.type === 'polygon' || objToScale.type === 'arc') { cx = objToScale.cx; cy = objToScale.cy; }
                else if (objToScale.type === 'ruler') { cx = (objToScale.x1 + objToScale.x2) / 2; cy = (objToScale.y1 + objToScale.y2) / 2; }
                else { cx = x; cy = y; }

                const initialDist = Math.max(1, Math.sqrt((x - cx) ** 2 + (y - cy) ** 2))
                setCurrentAction({ type: 'scale', cx, cy, startX: x, startY: y, initialDist, originalObjects: [...objects] })
            }
            return
        }

        if (activeTool === 'rotate' && selectedIds.length > 0) {
            beginHistoryGesture()
            
            const objToRotate = objects.find(o => o.id === selectedIds[0])
            if (objToRotate) {
                let cx = 0, cy = 0;
                if (objToRotate.type === 'rect') { cx = objToRotate.x + objToRotate.width / 2; cy = objToRotate.y + objToRotate.height / 2; }
                else if (objToRotate.type === 'ruler') { cx = (objToRotate.x1 + objToRotate.x2) / 2; cy = (objToRotate.y1 + objToRotate.y2) / 2; }
                else { cx = x; cy = y; } 

                const startAngle = Math.atan2(y - cy, x - cx) * 180 / Math.PI
                setCurrentAction({ type: 'rotate', cx, cy, startAngle, startRotation: objToRotate.rotation || 0, id: objToRotate.id })
            }
            return
        }

        const defaultPhysics = { mass: 1.0, restitution: 0.5, friction: 0.3, isStatic: false };

        if (activeTool === 'rect') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'rect', x, y, width: 0, height: 0, stroke: '#3b82f6', fill: 'rgba(59, 130, 246, 0.2)', strokeWidth: 2, rotation: 0, layerId: activeLayerId, ...defaultPhysics }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_rect', id: newObj.id, startX: x, startY: y })
            return
        }

        if (activeTool === 'circle') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'circle', cx: x, cy: y, r: 0, stroke: '#8b5cf6', fill: 'rgba(139, 92, 246, 0.2)', strokeWidth: 2, rotation: 0, layerId: activeLayerId, ...defaultPhysics }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_circle', id: newObj.id, startX: x, startY: y })
            return
        }

        if (activeTool === 'polygon') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'polygon', sides: 6, cx: x, cy: y, r: 0, stroke: '#ec4899', fill: 'rgba(236, 72, 153, 0.2)', strokeWidth: 2, rotation: 0, layerId: activeLayerId, ...defaultPhysics }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_polygon', id: newObj.id, startX: x, startY: y })
            return
        }

        if (activeTool === 'arc') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'arc', cx: x, cy: y, r: 0, startAngle: 0, endAngle: 90, stroke: '#14b8a6', fill: 'none', strokeWidth: 2, rotation: 0, layerId: activeLayerId, ...defaultPhysics }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_arc', id: newObj.id, startX: x, startY: y })
            return
        }
        
        if (activeTool === 'bezier') {
            beginHistoryGesture()
            const newObj = {
                id: newEntityId(),
                type: 'bezier',
                p0: { x, y },
                p1: { x: x + 40, y },
                p2: { x: x + 80, y },
                p3: { x: x + 120, y },
                stroke: '#22c55e',
                fill: 'none',
                strokeWidth: 2,
                layerId: activeLayerId,
                ...defaultPhysics
            }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_bezier', id: newObj.id, startX: x, startY: y })
            return
        }

        if (activeTool === 'ruler') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'ruler', x1: x, y1: y, x2: x, y2: y, stroke: '#ef4444', strokeWidth: 2, rotation: 0, layerId: activeLayerId }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_ruler', id: newObj.id, startX: x, startY: y })
            return
        }

        if (activeTool === 'pencil') {
            beginHistoryGesture()
            const newObj = {
                id: newEntityId(),
                type: 'path',
                points: [{ x, y }], 
                stroke: '#10b981',
                fill: 'none',
                strokeWidth: 3,
                layerId: activeLayerId
            }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_polyline', id: newObj.id })
            return
        }

        if (activeTool === 'dimension') {
            beginHistoryGesture()
            const newObj = { id: newEntityId(), type: 'dimension', x1: x, y1: y, x2: x, y2: y, layerId: activeLayerId }
            setObjects(prev => [...prev, withEntityIdentity(newObj, prev)])
            setCurrentAction({ type: 'create_dimension', id: newObj.id, startX: x, startY: y })
            return
        }
    }

    const handlePointerMove = (e) => {
        const rawCoords = getRelativeCoordinates(e)
        
        setCursorPos(rawCoords)

        
        if (!is3DMode && panRef.current.panning) {
            const dx = e.clientX - panRef.current.startX
            const dy = e.clientY - panRef.current.startY
            setPan({ x: panRef.current.x + dx, y: panRef.current.y + dy })
            return
        }

        
        if (activeTool === 'pencil' && currentAction?.type === 'create_polyline') {
            const snap = findSnapPoint(rawCoords.x, rawCoords.y, currentAction.id)
            setCurrentAction(prev => ({ ...prev, currentX: snap.x, currentY: snap.y }))
            return;
        }

        if (!isDrawing || !currentAction) return

        
        const excludeId = currentAction.id || (currentAction.type === 'move' && selectedIds.length === 1 ? selectedIds[0] : null);
        const snap = findSnapPoint(rawCoords.x, rawCoords.y, excludeId)
        setSnapPoint(snap.snapped ? snap : null)

        let x = snap.x
        let y = snap.y

        
        if (e.shiftKey) {
            if (currentAction.type === 'create_rect') {
                const side = Math.max(Math.abs(x - currentAction.startX), Math.abs(y - currentAction.startY))
                x = currentAction.startX + (x > currentAction.startX ? side : -side)
                y = currentAction.startY + (y > currentAction.startY ? side : -side)
            } else if (currentAction.type === 'create_ruler' || (activeTool === 'pencil' && currentAction.type === 'create_polyline')) {
                const dx = x - currentAction.startX;
                const dy = y - currentAction.startY;
                if (Math.abs(dx) > Math.abs(dy)) y = currentAction.startY;
                else x = currentAction.startX;
            }
        }

        if (currentAction.type === 'select_window') {
            setCurrentAction(prev => ({ ...prev, currentX: x, currentY: y }))
            return
        }

        setObjects(prev => prev.map(obj => {

            if (currentAction.type === 'create_rect' && obj.id === currentAction.id) {
                
                const width = Math.abs(x - currentAction.startX)
                const height = Math.abs(y - currentAction.startY)
                const newX = Math.min(x, currentAction.startX)
                const newY = Math.min(y, currentAction.startY)
                return { ...obj, x: newX, y: newY, width, height }
            }

            if (currentAction.type === 'create_circle' && obj.id === currentAction.id) {
                const r = Math.sqrt((x - currentAction.startX) ** 2 + (y - currentAction.startY) ** 2)
                return { ...obj, r }
            }

            if ((currentAction.type === 'create_polygon' || currentAction.type === 'create_arc') && obj.id === currentAction.id) {
                const r = Math.sqrt((x - currentAction.startX) ** 2 + (y - currentAction.startY) ** 2)
                return { ...obj, r }
            }

            if (currentAction.type === 'create_ruler' && obj.id === currentAction.id) {
                return { ...obj, x2: x, y2: y }
            }

            if (currentAction.type === 'create_dimension' && obj.id === currentAction.id) {
                return { ...obj, x2: x, y2: y }
            }
            
            if (currentAction.type === 'create_bezier' && obj.id === currentAction.id) {
                const dx = x - currentAction.startX
                const dy = y - currentAction.startY
                return { ...obj, p3: { x, y }, p2: { x: currentAction.startX + dx * 0.66, y: currentAction.startY + dy * 0.66 } }
            }

            if (currentAction.type === 'create_path' && obj.id === currentAction.id) {
                
                return { ...obj, pathData: `${obj.pathData} L ${x} ${y} ` }
            }

            if (currentAction.type === 'move' && selectedIds.includes(obj.id)) {
                const dx = x - currentAction.startX
                const dy = y - currentAction.startY
                const originalObj = currentAction.originalObjects.find(o => o.id === obj.id)
                if (!originalObj) return obj;

                if (originalObj.type === 'rect') {
                    return { ...obj, x: originalObj.x + dx, y: originalObj.y + dy }
                }
                if (originalObj.type === 'circle' || originalObj.type === 'polygon' || originalObj.type === 'arc') {
                    return { ...obj, cx: originalObj.cx + dx, cy: originalObj.cy + dy }
                }
                if (originalObj.type === 'path') {
                    const currentTransform = originalObj.transform || '';
                    return { ...obj, transform: `translate(${dx}, ${dy}) ${currentTransform.replace(/translate\([^)]+\)/, '')} `.trim() }
                }
                if (originalObj.type === 'ruler') {
                    return { ...obj, x1: originalObj.x1 + dx, y1: originalObj.y1 + dy, x2: originalObj.x2 + dx, y2: originalObj.y2 + dy }
                }
            }

            if (currentAction.type === 'scale' && selectedIds.includes(obj.id)) {
                const currentDist = Math.max(1, Math.sqrt((x - currentAction.cx) ** 2 + (y - currentAction.cy) ** 2))
                const scaleFactor = currentDist / currentAction.initialDist
                const originalObj = currentAction.originalObjects.find(o => o.id === obj.id)
                if (!originalObj) return obj;

                if (originalObj.type === 'rect') {
                    const newW = originalObj.width * scaleFactor;
                    const newH = originalObj.height * scaleFactor;
                    
                    const newX = currentAction.cx - (currentAction.cx - originalObj.x) * scaleFactor;
                    const newY = currentAction.cy - (currentAction.cy - originalObj.y) * scaleFactor;
                    return { ...obj, x: newX, y: newY, width: newW, height: newH }
                }
                if (originalObj.type === 'circle' || originalObj.type === 'polygon' || originalObj.type === 'arc') {
                    const newCx = currentAction.cx - (currentAction.cx - originalObj.cx) * scaleFactor;
                    const newCy = currentAction.cy - (currentAction.cy - originalObj.cy) * scaleFactor;
                    return { ...obj, cx: newCx, cy: newCy, r: originalObj.r * scaleFactor }
                }
                if (originalObj.type === 'path' && originalObj.points) {
                    const newPoints = originalObj.points.map(p => ({
                        x: currentAction.cx - (currentAction.cx - p.x) * scaleFactor,
                        y: currentAction.cy - (currentAction.cy - p.y) * scaleFactor
                    }));
                    return { ...obj, points: newPoints }
                }
                if (originalObj.type === 'ruler') {
                    const newX1 = currentAction.cx - (currentAction.cx - originalObj.x1) * scaleFactor;
                    const newY1 = currentAction.cy - (currentAction.cy - originalObj.y1) * scaleFactor;
                    const newX2 = currentAction.cx - (currentAction.cx - originalObj.x2) * scaleFactor;
                    const newY2 = currentAction.cy - (currentAction.cy - originalObj.y2) * scaleFactor;
                    return { ...obj, x1: newX1, y1: newY1, x2: newX2, y2: newY2 }
                }
            }

            if (currentAction.type === 'rotate' && obj.id === currentAction.id) {
                const currentAngle = Math.atan2(y - currentAction.cy, x - currentAction.cx) * 180 / Math.PI
                const deltaAngle = currentAngle - currentAction.startAngle
                return { ...obj, rotation: currentAction.startRotation + deltaAngle }
            }

            if (currentAction.type === 'drag_handle' && obj.id === currentAction.id) {
                const orig = currentAction.originalObj;
                const ht = currentAction.handleType;

                if (obj.type === 'rect') {
                    let newX = orig.x, newY = orig.y, newW = orig.width, newH = orig.height;
                    
                    if (ht === 'tl') { newX = x; newY = y; newW = orig.width + (orig.x - x); newH = orig.height + (orig.y - y); }
                    if (ht === 'tr') { newY = y; newW = x - orig.x; newH = orig.height + (orig.y - y); }
                    if (ht === 'bl') { newX = x; newW = orig.width + (orig.x - x); newH = y - orig.y; }
                    if (ht === 'br') { newW = x - orig.x; newH = y - orig.y; }

                    if (newW < 0) { newX += newW; newW = Math.abs(newW); }
                    if (newH < 0) { newY += newH; newH = Math.abs(newH); }
                    return { ...obj, x: newX, y: newY, width: newW, height: newH };
                }
                if (obj.type === 'circle' || obj.type === 'polygon' || obj.type === 'arc') {
                    if (ht === 'right') {
                        const dist = Math.sqrt((x - orig.cx) ** 2 + (y - orig.cy) ** 2);
                        return { ...obj, r: dist };
                    }
                }
                if (obj.type === 'ruler' || obj.type === 'dimension') {
                    if (ht === 'p1') return { ...obj, x1: x, y1: y };
                    if (ht === 'p2') return { ...obj, x2: x, y2: y };
                }
                if (obj.type === 'path' && ht.startsWith('pt-')) {
                    const idx = parseInt(ht.split('-')[1]);
                    const newPoints = [...orig.points];
                    newPoints[idx] = { x, y };
                    return { ...obj, points: newPoints };
                }
            }

            return obj
        }))
    }

    const handlePointerUp = (e) => {
        if (panRef.current.panning) {
            panRef.current = { x: pan.x, y: pan.y, startX: 0, startY: 0, panning: false }
            endHistoryGesture()
            return
        }
        if (activeTool === 'pencil' && currentAction?.type === 'create_polyline') {
            
            
            if (!isDrawing) {
                endHistoryGesture()
                return;
            }

            let { x, y } = getRelativeCoordinates(e)
            const snap = findSnapPoint(x, y, currentAction.id);
            x = snap.x; y = snap.y;

            setObjects(prev => prev.map(obj => {
                if (obj.id === currentAction.id) {
                    
                    const lastPt = obj.points[obj.points.length - 1];
                    if (lastPt.x !== x || lastPt.y !== y) {
                        return { ...obj, points: [...obj.points, { x, y }] }
                    }
                }
                return obj
            }))
            
            setIsDrawing(false) 
            endHistoryGesture()
            return;
        }

        setIsDrawing(false)
        setSnapPoint(null)
        if (currentAction && currentAction.type === 'select_window') {
            const x1 = Math.min(currentAction.startX, currentAction.currentX)
            const y1 = Math.min(currentAction.startY, currentAction.currentY)
            const x2 = Math.max(currentAction.startX, currentAction.currentX)
            const y2 = Math.max(currentAction.startY, currentAction.currentY)
            const isWindow = currentAction.currentX > currentAction.startX

            const newlySelected = objects.filter(obj => {
                
                if (obj.layerId) {
                    const layer = layers.find(l => l.id === obj.layerId);
                    if (layer && layer.locked) return false;
                }

                let box = { x: 0, y: 0, w: 0, h: 0 }
                if (obj.type === 'rect') box = { x: obj.x, y: obj.y, w: obj.width, h: obj.height }
                else if (obj.type === 'circle' || obj.type === 'arc') box = { x: obj.cx - obj.r, y: obj.cy - obj.r, w: obj.r * 2, h: obj.r * 2 }
                else if (obj.type === 'polygon') box = { x: obj.cx - obj.r, y: obj.cy - obj.r, w: obj.r * 2, h: obj.r * 2 } 
                else if (obj.type === 'ruler') box = { x: Math.min(obj.x1, obj.x2), y: Math.min(obj.y1, obj.y2), w: Math.abs(obj.x2 - obj.x1), h: Math.abs(obj.y2 - obj.y1) }
                else if (obj.type === 'path' && obj.points) {
                    const xs = obj.points.map(p => p.x); const ys = obj.points.map(p => p.y);
                    box = { x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) }
                }

                if (isWindow) {
                    
                    return box.x >= x1 && box.y >= y1 && (box.x + box.w) <= x2 && (box.y + box.h) <= y2
                } else {
                    
                    return !(box.x > x2 || (box.x + box.w) < x1 || box.y > y2 || (box.y + box.h) < y1)
                }
            }).map(o => o.id)

            // Rubber-band result goes through the same single selection path, so
            // a window-select also updates the primary and clears any stale 3D
            // selection instead of leaving two pointers disagreeing.
            if (newlySelected.length === 0 && !e.shiftKey) {
                useStore.getState().deselectAll()
            } else {
                selectEntities(newlySelected, { additive: e.shiftKey, toggle: e.shiftKey })
            }

            setCurrentAction(null)
        }

        if (currentAction && currentAction.type !== 'create_polyline' && currentAction.type !== 'select_window') {
            setCurrentAction(null)
        }
        endHistoryGesture()
    }

    
    useEffect(() => {
        const handleKeyDown = (e) => {
            // Undo/redo is owned globally by AppLayout's listener; handling it
            // here too would fire it twice while the Design workspace is open.

            if (e.key === 'Escape' || e.key === 'Enter') {
                if (activeTool === 'pencil' && currentAction?.type === 'create_polyline') {
                    setCurrentAction(null)
                    setIsDrawing(false)
                }
                if (activeTool !== 'select') {
                    setActiveTool('select')
                }
            }


            if (e.key === 'Delete' || e.key === 'Backspace') {
                const el = document.activeElement;
                if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) return;
                const st = useStore.getState();
                if (st.selectedIds.length > 0 || st.selected3DIds.length > 0) {
                    e.preventDefault();
                    // Unified delete: handles 2D drafts + 3D shapes, prunes any
                    // dangling constraint refs, clears selection, and records its
                    // own history step (see store deleteEntities).
                    st.deleteObjects();
                }
            }
        }
        window.addEventListener('keydown', handleKeyDown)
        return () => window.removeEventListener('keydown', handleKeyDown)
    }, [activeTool, currentAction, setActiveTool])
    const constraints = useStore((s) => s.constraints)
    const handleSimulate = async () => {
        if (objects.length === 0 && shapes3D.length === 0) return;

        setIsSimulating(true);
        resetPlayback();

        try {
            const combinedObjects = [
                ...objects.map(o => {
                    const simObj = normalizeDraftToSimObject(o);
                    if (!simObj) return null;
                    return {
                        id: simObj.id,
                        geometry: {
                            id: simObj.id,
                            type: simObj.type === 'circle' ? 'sphere' : 'box',
                            position: simObj.position,
                            rotation: simObj.rotation,
                            dimensions: simObj.dimensions,
                            depth: simObj.depth
                        },
                        physics: {
                            mass: simObj.physics.mass,
                            restitution: simObj.physics.restitution,
                            friction: simObj.physics.friction,
                            is_static: simObj.physics.isStatic
                        }
                    };
                }).filter(Boolean),
                ...shapes3D.map(s => {
                    let geoType = s.type === 'cube' ? 'box' : s.type;
                    let dimX = s.params?.width || s.params?.radius || 1;
                    let dimY = s.params?.height || s.params?.radius || 1;
                    let dimZ = s.params?.depth || s.params?.radius || 1;
                    let posX = (s.position?.x !== undefined) ? s.position.x : (s.position?.[0] || 0);
                    let posY = (s.position?.y !== undefined) ? s.position.y : (s.position?.[1] || 0);
                    let posZ = (s.position?.z !== undefined) ? s.position.z : (s.position?.[2] || 0);

                    if (s.type === 'extruded_solid') {
                        geoType = 'box';
                        const profile = objects.find(o => o.id === (s.params?.profileId || s.profileId));
                        if (profile) {
                            dimX = profile.width || (profile.r ? profile.r * 2 : null) || (profile.radius ? profile.radius * 2 : null) || 20;
                            dimY = s.params?.distance || s.distance || 10;
                            dimZ = profile.height || (profile.r ? profile.r * 2 : null) || (profile.radius ? profile.radius * 2 : null) || 20;
                            const dir = s.params?.direction || s.direction || 'positive';
                            let zOffset = 0;
                            if (dir === 'negative') zOffset = -dimY / 2;
                            else if (dir === 'positive') zOffset = dimY / 2;
                            posX += profile.x + (profile.width || 0) / 2 || profile.cx || 0;
                            posY += zOffset;
                            posZ += profile.y + (profile.height || 0) / 2 || profile.cy || 0;
                        } else {
                            dimX = 20; dimY = 10; dimZ = 20;
                        }
                    }

                    return {
                        id: s.id,
                        geometry: {
                            id: s.id,
                            type: geoType,
                            position: { x: posX, y: posY, z: posZ },
                            rotation: {
                                x: (s.rotation?.x !== undefined) ? s.rotation.x : (s.rotation?.[0] || 0),
                                y: (s.rotation?.y !== undefined) ? s.rotation.y : (s.rotation?.[1] || 0),
                                z: (s.rotation?.z !== undefined) ? s.rotation.z : (s.rotation?.[2] || 0)
                            },
                            dimensions: { x: dimX, y: dimY, z: dimZ }
                        },
                        physics: {
                            mass: s.mass !== undefined ? parseFloat(s.mass) : 1.0,
                            restitution: s.restitution !== undefined ? parseFloat(s.restitution) : 0.5,
                            friction: s.friction !== undefined ? parseFloat(s.friction) : 0.3,
                            is_static: s.isStatic || false,
                            initial_velocity: s.initialVelocity || { x: 0, y: 0, z: 0 },
                            initial_angular_velocity: s.initialAngularVelocity || { x: 0, y: 0, z: 0 }
                        }
                    };
                })
            ];

            const duration = 2.0;

            // ── Step 1: Try the backend API ──────────────────────────────
            let backendFrames = null;
            const apiBase = import.meta.env.VITE_API_BASE || import.meta.env.VITE_API_URL;
            const host = window.location.hostname === 'localhost' ? '127.0.0.1' : window.location.hostname;
            const targetUrl = apiBase ? `${apiBase}/simulate` : `http://${host}:8000/simulate`;

            try {
                const payload = {
                    objects: combinedObjects,
                    constraints: constraints.map((c, idx) => ({
                        id: c.id || `con_${idx}`,
                        type: c.type,
                        target_a: c.targetA ?? c.objectA,
                        target_b: c.targetB ?? c.objectB ?? null,
                        pivot_a: c.pivotA || { x: 0, y: 0, z: 0 },
                        pivot_b: c.pivotB || { x: 0, y: 0, z: 0 },
                        axis: c.axis || { x: 0, y: 1, z: 0 },
                        distance: c.distance,
                        angle_limit: c.angleLimit,
                        motor_enabled: Boolean(c.motorEnabled ?? false),
                        target_velocity: Number(c.targetVelocity ?? 0),
                        max_force: Number(c.maxForce ?? 1000)
                    })),
                    gravity: {
                        x: simulationSettings.gravity?.x ?? 0,
                        y: -(simulationSettings.gravity?.y ?? 9.81),
                        z: simulationSettings.gravity?.z ?? 0
                    },
                    point_gravity: simulationSettings.pointGravity,
                    time_step: simulationSettings.timeStep,
                    sub_steps: simulationSettings.subSteps,
                    duration
                };

                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 3000);
                const req = await fetch(targetUrl, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload),
                    signal: controller.signal
                });
                clearTimeout(timeoutId);

                if (req.ok) {
                    const res = await req.json();
                    backendFrames = res.frames;
                }
            } catch (apiErr) {
                console.warn('[handleSimulate] Backend unreachable, using client-side solver:', apiErr.message);
            }

            // ── Step 2: If backend failed, run client-side MechanicsSolver ──
            if (!backendFrames || backendFrames.length === 0) {
                try {
                    const { default: MechanicsSolver } = await import('../utils/solvers/mechanicsSolver.js');
                    const solver = new MechanicsSolver({
                        gravity: simulationSettings.gravity,
                        timeStep: simulationSettings.timeStep ?? 0.016,
                        subSteps: Math.max(4, simulationSettings.subSteps ?? 4),
                        mode: 'accurate',
                        groundY: 600
                    });
                    const allBodies = [...objects, ...shapes3D.map(s => ({
                        ...s,
                        position: s.position,
                        velocity: s.initialVelocity ?? { x: 0, y: 0, z: 0 },
                        mass: s.mass ?? 1,
                        restitution: s.restitution ?? 0.5,
                        friction: s.friction ?? 0.3,
                        isStatic: s.isStatic ?? false
                    }))];
                    solver.setBodies(allBodies);
                    solver.setConstraints(constraints);

                    backendFrames = [];
                    const totalSteps = Math.ceil(duration / (simulationSettings.timeStep ?? 0.016));
                    for (let i = 0; i < totalSteps; i++) {
                        const snap = solver.step();
                        if (i % 3 === 0) {
                            backendFrames.push({
                                time: snap.time,
                                states: snap.bodies.map(b => ({
                                    id: b.id,
                                    position: b.position,
                                    rotation: b.rotation ?? { x: 0, y: 0, z: 0 },
                                    linear_velocity: b.velocity,
                                    angular_velocity: b.angularVelocity ?? { x: 0, y: 0, z: 0 }
                                }))
                            });
                        }
                    }
                    console.log(`[handleSimulate] Client-side solver produced ${backendFrames.length} frames`);
                } catch (solverErr) {
                    console.error('[handleSimulate] Client-side solver failed:', solverErr);
                    throw new Error(`Both backend and client solver failed: ${solverErr.message}`);
                }
            }

            // ── Step 3: Store frames THEN switch workspace ───────────────
            setSimulationFrames(backendFrames);
            useStore.getState().setActiveWorkspace('simulate');
            togglePlayback();

        } catch (err) {
            console.error("[handleSimulate] Error:", err);
            useStore.getState().setSimulationState({ time: 0 });
        } finally {
            setIsSimulating(false);
        }
    };

    
    const hatchPatterns = (
        <defs>
            <pattern id="hatch-crosshatch" width="8" height="8" patternUnits="userSpaceOnUse">
                <path d="M0,0 L8,8 M8,0 L0,8" stroke="currentColor" strokeWidth="0.8" opacity="0.4" />
            </pattern>
            <pattern id="hatch-lines" width="6" height="6" patternUnits="userSpaceOnUse">
                <line x1="0" y1="3" x2="6" y2="3" stroke="currentColor" strokeWidth="0.8" opacity="0.4" />
            </pattern>
            <pattern id="hatch-dots" width="6" height="6" patternUnits="userSpaceOnUse">
                <circle cx="3" cy="3" r="1" fill="currentColor" opacity="0.5" />
            </pattern>
        </defs>
    )

    
    const renderObject = (obj) => {
        const isSelected = selectedIds.includes(obj.id)
        const filter = isSelected ? 'drop-shadow(0px 0px 4px rgba(255, 255, 255, 0.8))' : 'none'
        const hatchFill = obj.hatch ? `url(#hatch-${obj.hatch})` : obj.fill
        const movingOpacity = currentAction?.type === 'move' && isSelected ? 0.5 : 1.0

        
        if (obj.type === 'dimension') {
            const dx = obj.x2 - obj.x1, dy = obj.y2 - obj.y1
            const dist = Math.sqrt(dx * dx + dy * dy).toFixed(1)
            const midX = (obj.x1 + obj.x2) / 2, midY = (obj.y1 + obj.y2) / 2
            const nx = -dy / Math.sqrt(dx * dx + dy * dy) * 20
            const ny = dx / Math.sqrt(dx * dx + dy * dy) * 20
            return (
                <g key={obj.id} style={{ pointerEvents: 'none' }}>
                    {}
                    <line x1={obj.x1} y1={obj.y1} x2={obj.x1 + nx} y2={obj.y1 + ny} stroke="#f59e0b" strokeWidth="1" strokeDasharray="2 2" />
                    <line x1={obj.x2} y1={obj.y2} x2={obj.x2 + nx} y2={obj.y2 + ny} stroke="#f59e0b" strokeWidth="1" strokeDasharray="2 2" />
                    {}
                    <line x1={obj.x1 + nx} y1={obj.y1 + ny} x2={obj.x2 + nx} y2={obj.y2 + ny} stroke="#f59e0b" strokeWidth="1.5"
                        markerEnd="url(#dim-arrow)" markerStart="url(#dim-arrow)" />
                    {}
                    <rect x={midX + nx - 22} y={midY + ny - 9} width="44" height="16" rx="3" fill="#1e293b" stroke="#f59e0b" strokeWidth="0.5" />
                    <text x={midX + nx} y={midY + ny + 3} fill="#f59e0b" fontSize="10" fontFamily="monospace" textAnchor="middle" fontWeight="bold">{dist}px</text>
                </g>
            )
        }

        if (obj.type === 'rect') {
            const cx = obj.x + obj.width / 2;
            const cy = obj.y + obj.height / 2;
            const transform = obj.rotation ? `rotate(${obj.rotation} ${cx} ${cy})` : ''
            const handleClick = (e) => {
                e.stopPropagation()
                if (activeTool === 'select') {
                    pickObject(obj.id, e)
                }
            }
            return (
                <g key={obj.id} transform={transform} filter={filter} style={{ cursor: activeTool === 'select' ? 'pointer' : 'default', opacity: movingOpacity }} onClick={handleClick}>
                    <rect x={obj.x} y={obj.y} width={obj.width} height={obj.height} fill={obj.fill}
                        stroke={isSelected ? '#ffffff' : obj.stroke} strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth} />
                    {obj.hatch && <rect x={obj.x} y={obj.y} width={obj.width} height={obj.height} fill={hatchFill} style={{ color: obj.stroke }} />}
                    {isSelected && <rect x={obj.x - 3} y={obj.y - 3} width={obj.width + 6} height={obj.height + 6} fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="1" strokeDasharray="4 3" rx="2" />}
                </g>
            )
        }

        if (obj.type === 'circle') {
            const transform = obj.rotation ? `rotate(${obj.rotation} ${obj.cx} ${obj.cy})` : ''
            const handleClick = (e) => {
                e.stopPropagation()
                
                if (obj.layerId) {
                    const layer = layers.find(l => l.id === obj.layerId);
                    if (layer && layer.locked) return;
                }

                if (activeTool === 'select') {
                    pickObject(obj.id, e)
                }
            }
            return (
                <g key={obj.id} transform={transform} filter={filter} style={{ cursor: activeTool === 'select' ? 'pointer' : 'default', opacity: movingOpacity }} onClick={handleClick}>
                    <circle cx={obj.cx} cy={obj.cy} r={obj.r} fill={obj.fill}
                        stroke={isSelected ? '#ffffff' : obj.stroke} strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth} />
                    {obj.hatch && <circle cx={obj.cx} cy={obj.cy} r={obj.r} fill={hatchFill} style={{ color: obj.stroke }} />}
                </g>
            )
        }

        if (obj.type === 'path') {
            
            let d = obj.pathData;
            if (obj.points && obj.points.length > 0) {
                d = `M ${obj.points[0].x} ${obj.points[0].y} `;
                for (let i = 1; i < obj.points.length; i++) {
                    d += `L ${obj.points[i].x} ${obj.points[i].y} `;
                }
            }

            return (
                <g key={obj.id} style={{ opacity: movingOpacity }}>
                    <path
                        d={d}
                        fill={obj.fill}
                        stroke={isSelected ? '#ffffff' : obj.stroke}
                        strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth}
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        transform={obj.transform || ''}
                        filter={filter}
                        style={{ cursor: activeTool === 'select' ? 'pointer' : 'default' }}
                        onClick={(e) => {
                            e.stopPropagation()
                            
                            if (obj.layerId) {
                                const layer = layers.find(l => l.id === obj.layerId);
                                if (layer && layer.locked) return;
                            }

                            if (activeTool === 'select') {
                                pickObject(obj.id, e)
                            }
                        }}
                    />
                    {}
                    {currentAction?.type === 'create_polyline' && currentAction.id === obj.id && currentAction.currentX !== undefined && obj.points.length > 0 && (
                        <line
                            x1={obj.points[obj.points.length - 1].x}
                            y1={obj.points[obj.points.length - 1].y}
                            x2={currentAction.currentX}
                            y2={currentAction.currentY}
                            stroke={obj.stroke}
                            strokeWidth={obj.strokeWidth}
                            strokeDasharray="4 4"
                            opacity={0.5}
                        />
                    )}
                </g>
            )
        }

        if (obj.type === 'bezier') {
            const d = `M ${obj.p0.x} ${obj.p0.y} C ${obj.p1.x} ${obj.p1.y} ${obj.p2.x} ${obj.p2.y} ${obj.p3.x} ${obj.p3.y}`
            return (
                <g key={obj.id} filter={filter} style={{ cursor: activeTool === 'select' ? 'pointer' : 'default' }}>
                    <path
                        d={d}
                        fill="none"
                        stroke={isSelected ? '#ffffff' : (obj.stroke || '#22c55e')}
                        strokeWidth={isSelected ? (obj.strokeWidth || 2) + 1 : (obj.strokeWidth || 2)}
                    />
                    <line x1={obj.p0.x} y1={obj.p0.y} x2={obj.p1.x} y2={obj.p1.y} stroke="#475569" strokeDasharray="4 2" />
                    <line x1={obj.p3.x} y1={obj.p3.y} x2={obj.p2.x} y2={obj.p2.y} stroke="#475569" strokeDasharray="4 2" />
                </g>
            )
        }

        if (obj.type === 'ruler') {
            const dx = obj.x2 - obj.x1
            const dy = obj.y2 - obj.y1
            const distance = Math.sqrt(dx * dx + dy * dy).toFixed(1)
            const midX = (obj.x1 + obj.x2) / 2
            const midY = (obj.y1 + obj.y2) / 2
            const transform = obj.rotation ? `rotate(${obj.rotation} ${midX} ${midY})` : ''

            return (
                <g
                    key={obj.id}
                    onClick={(e) => {
                        e.stopPropagation()
                        
                        if (obj.layerId) {
                            const layer = layers.find(l => l.id === obj.layerId);
                            if (layer && layer.locked) return;
                        }

                        if (activeTool === 'select') {
                            pickObject(obj.id, e)
                        }
                    }}
                    style={{ cursor: activeTool === 'select' ? 'pointer' : 'default' }}
                    filter={filter}
                    transform={transform}
                >
                    <line x1={obj.x1} y1={obj.y1} x2={obj.x2} y2={obj.y2} stroke={isSelected ? '#ffffff' : obj.stroke} strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth} strokeDasharray="4 4" />
                    <circle cx={obj.x1} cy={obj.y1} r="4" fill={obj.stroke} />
                    <circle cx={obj.x2} cy={obj.y2} r="4" fill={obj.stroke} />
                    {distance > 0 && (
                        <g>
                            <rect x={midX - 25} y={midY - 12} width="50" height="24" rx="4" fill="#1e293b" opacity="0.9" />
                            <text x={midX} y={midY + 4} fill="white" fontSize="12" fontFamily="monospace" textAnchor="middle">{distance}</text>
                        </g>
                    )}
                </g>
            )
        }

        if (obj.type === 'polygon') {
            const transform = obj.rotation ? `rotate(${obj.rotation} ${obj.cx} ${obj.cy})` : ''
            const points = [];
            for (let i = 0; i < obj.sides; i++) {
                const angle = (Math.PI * 2 * i) / obj.sides - Math.PI / 2;
                points.push(`${obj.cx + obj.r * Math.cos(angle)},${obj.cy + obj.r * Math.sin(angle)}`);
            }
            const d = points.length > 0 ? `M ${points[0]} ` + points.slice(1).map(p => `L ${p}`).join(' ') + ' Z' : '';

            return (
                <g key={obj.id} transform={transform} filter={filter} style={{ cursor: activeTool === 'select' ? 'pointer' : 'default', opacity: movingOpacity }} onClick={(e) => {
                    e.stopPropagation()
                    
                    if (obj.layerId) {
                        const layer = layers.find(l => l.id === obj.layerId);
                        if (layer && layer.locked) return;
                    }

                    if (activeTool === 'select') {
                        pickObject(obj.id, e)
                    }
                }}>
                    {d && <path d={d} fill={obj.fill} stroke={isSelected ? '#ffffff' : obj.stroke} strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth} strokeLinejoin="round" />}
                    {obj.hatch && d && <path d={d} fill={hatchFill} style={{ color: obj.stroke }} />}
                    {isSelected && <rect x={obj.cx - obj.r - 3} y={obj.cy - obj.r - 3} width={obj.r * 2 + 6} height={obj.r * 2 + 6} fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="1" strokeDasharray="4 3" rx="2" />}
                </g>
            )
        }

        if (obj.type === 'arc') {
            const transform = obj.rotation ? `rotate(${obj.rotation} ${obj.cx} ${obj.cy})` : ''
            const startRad = (obj.startAngle - 90) * Math.PI / 180;
            const endRad = (obj.endAngle - 90) * Math.PI / 180;
            const x1 = obj.cx + obj.r * Math.cos(startRad);
            const y1 = obj.cy + obj.r * Math.sin(startRad);
            const x2 = obj.cx + obj.r * Math.cos(endRad);
            const y2 = obj.cy + obj.r * Math.sin(endRad);

            let sweepAngle = obj.endAngle - obj.startAngle;
            if (sweepAngle < 0) sweepAngle += 360;
            let largeArcFlag = sweepAngle > 180 ? 1 : 0;
            const d = obj.r > 0 ? `M ${x1} ${y1} A ${obj.r} ${obj.r} 0 ${largeArcFlag} 1 ${x2} ${y2}` : '';

            return (
                <g key={obj.id} transform={transform} filter={filter} style={{ cursor: activeTool === 'select' ? 'pointer' : 'default', opacity: movingOpacity }} onClick={(e) => {
                    e.stopPropagation()
                    
                    if (obj.layerId) {
                        const layer = layers.find(l => l.id === obj.layerId);
                        if (layer && layer.locked) return;
                    }

                    if (activeTool === 'select') {
                        pickObject(obj.id, e)
                    }
                }}>
                    {d && <path d={d} fill={obj.fill} stroke={isSelected ? '#ffffff' : obj.stroke} strokeWidth={isSelected ? obj.strokeWidth + 1 : obj.strokeWidth} strokeLinecap="round" />}
                    {isSelected && <rect x={obj.cx - obj.r - 3} y={obj.cy - obj.r - 3} width={obj.r * 2 + 6} height={obj.r * 2 + 6} fill="none" stroke="rgba(255,255,255,0.3)" strokeWidth="1" strokeDasharray="4 3" rx="2" />}
                </g>
            )
        }

        return null
    }

    const renderHandles = (obj) => {
        if (!selectedIds.includes(obj.id)) return null;

        const handleProps = (handleType, x, y) => ({
            cx: x, cy: y, r: 4, fill: '#3b82f6', stroke: '#ffffff', strokeWidth: 1.5,
            className: "cursor-pointer hover:r-6 transition-all",
            onPointerDown: (e) => {
                e.preventDefault();
                e.stopPropagation();
                beginHistoryGesture();
                setIsDrawing(true);
                setCurrentAction({ type: 'drag_handle', id: obj.id, handleType, originalObj: { ...obj } });
            }
        });

        
        
        const cx = obj.cx || (obj.x + obj.width / 2) || ((obj.x1 + obj.x2) / 2);
        const cy = obj.cy || (obj.y + obj.height / 2) || ((obj.y1 + obj.y2) / 2);
        const transform = obj.rotation ? `rotate(${obj.rotation} ${cx} ${cy})` : '';

        if (obj.type === 'rect') {
            return (
                <g key={`handles-${obj.id}`} transform={transform}>
                    <circle {...handleProps('tl', obj.x, obj.y)} />
                    <circle {...handleProps('tr', obj.x + obj.width, obj.y)} />
                    <circle {...handleProps('bl', obj.x, obj.y + obj.height)} />
                    <circle {...handleProps('br', obj.x + obj.width, obj.y + obj.height)} />
                </g>
            )
        }
        if (obj.type === 'circle') {
            return (
                <g key={`handles-${obj.id}`} transform={transform}>
                    <circle {...handleProps('right', obj.cx + obj.r, obj.cy)} />
                </g>
            )
        }
        if (obj.type === 'ruler' || obj.type === 'dimension') {
            return (
                <g key={`handles-${obj.id}`} transform={transform}>
                    <circle {...handleProps('p1', obj.x1, obj.y1)} />
                    <circle {...handleProps('p2', obj.x2, obj.y2)} />
                </g>
            )
        }
        if (obj.type === 'path' && obj.points) {
            return (
                <g key={`handles-${obj.id}`} transform={obj.transform || ''}>
                    {obj.points.map((p, i) => <circle key={`pt-${i}`} {...handleProps(`pt-${i}`, p.x, p.y)} />)}
                </g>
            )
        }
        if (obj.type === 'bezier') {
            return (
                <g key={`handles-${obj.id}`}>
                    <circle {...handleProps('p0', obj.p0.x, obj.p0.y)} />
                    <circle {...handleProps('p1', obj.p1.x, obj.p1.y)} />
                    <circle {...handleProps('p2', obj.p2.x, obj.p2.y)} />
                    <circle {...handleProps('p3', obj.p3.x, obj.p3.y)} />
                </g>
            )
        }
        return null;
    }

    const renderedObjectNodes = renderedObjects.map(renderObject)
    const renderedHandleNodes = renderedObjects.filter(o => selectedIds.includes(o.id)).map(renderHandles)

    const hasContent = objects.length > 0 || shapes3D.length > 0 || isDrawing

    const onWheel = (e) => {
        if (is3DMode) return
        e.preventDefault()
        const scaleFactor = e.deltaY < 0 ? 1.1 : 0.9
        const rect = svgRef.current?.getBoundingClientRect()
        const cx = rect ? e.clientX - rect.left : 0
        const cy = rect ? e.clientY - rect.top : 0
        const newZoom = Math.min(4.0, Math.max(0.25, zoomLevel * scaleFactor))
        const zoomChange = newZoom / zoomLevel
        const newPanX = (pan.x - cx) * zoomChange + cx
        const newPanY = (pan.y - cy) * zoomChange + cy
        setZoomLevel(newZoom)
        setPan({ x: newPanX, y: newPanY })
    }
    
    const fitToScreen = () => {
        if (!svgRef.current || objects.length === 0) {
            setZoomLevel(1.0)
            setPan({ x: 0, y: 0 })
            return
        }
        const rect = svgRef.current.getBoundingClientRect()
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity
        objects.forEach(o => {
            if (o.type === 'rect') {
                minX = Math.min(minX, o.x)
                minY = Math.min(minY, o.y)
                maxX = Math.max(maxX, o.x + o.width)
                maxY = Math.max(maxY, o.y + o.height)
            } else if (o.type === 'circle' || o.type === 'polygon' || o.type === 'arc') {
                minX = Math.min(minX, o.cx - (o.r || 0))
                minY = Math.min(minY, o.cy - (o.r || 0))
                maxX = Math.max(maxX, o.cx + (o.r || 0))
                maxY = Math.max(maxY, o.cy + (o.r || 0))
            } else if (o.type === 'ruler' || o.type === 'dimension') {
                minX = Math.min(minX, o.x1, o.x2)
                minY = Math.min(minY, o.y1, o.y2)
                maxX = Math.max(maxX, o.x1, o.x2)
                maxY = Math.max(maxY, o.y1, o.y2)
            } else if (o.type === 'path' && o.points) {
                o.points.forEach(p => {
                    minX = Math.min(minX, p.x); minY = Math.min(minY, p.y)
                    maxX = Math.max(maxX, p.x); maxY = Math.max(maxY, p.y)
                })
            }
        })
        if (!isFinite(minX) || !isFinite(minY) || !isFinite(maxX) || !isFinite(maxY)) {
            setZoomLevel(1.0); setPan({ x: 0, y: 0 }); return
        }
        const contentW = Math.max(1, maxX - minX)
        const contentH = Math.max(1, maxY - minY)
        const scaleX = rect.width / contentW
        const scaleY = rect.height / contentH
        const newZoom = Math.min(scaleX, scaleY) * 0.8
        const contentCenterX = minX + contentW / 2
        const contentCenterY = minY + contentH / 2
        const screenCenterX = rect.width / 2
        const screenCenterY = rect.height / 2
        const newPanX = screenCenterX - contentCenterX * newZoom
        const newPanY = screenCenterY - contentCenterY * newZoom
        setZoomLevel(Math.min(4.0, Math.max(0.25, newZoom)))
        setPan({ x: newPanX, y: newPanY })
    }

    return (
        <div className={`w-full h-full relative flex flex-col overflow-hidden transition-colors ${showGrid ? 'grid-bg' : 'bg-[#0a0f1a]'}`}>
            {/* Scene file actions live in their own bar, so they are not confused
                with the drawing tools and do not shift position when the 2D/3D tool
                set changes. Save/Load/Validate belong in the workspace where scenes
                are authored, not only in Simulate.

                Offset to right-16 to clear the vertical view-controls column that
                already occupies top-4 right-4 — both are z-30, so at the same
                anchor the file buttons would have sat underneath the grid and snap
                toggles and been unclickable. */}
            <div className="absolute top-4 right-16 z-30 flex gap-1 glass p-1.5 rounded-xl shadow-2xl">
                <SceneFileActions />
            </div>
            {}
            <div className="absolute top-4 left-4 z-30 flex gap-2 glass p-1.5 rounded-xl shadow-2xl">
                {!is3DMode ? (
                    <>
                        {}
                        {[
                            { tool: 'select', icon: <MousePointer2 size={16} />, title: 'Select (V)' },
                            { tool: 'move', icon: <Move size={16} />, title: 'Move (M)' },
                            { tool: 'rotate', icon: <RefreshCw size={16} />, title: 'Rotate (R)' },
                            { tool: 'scale', icon: <Scaling size={16} />, title: 'Scale (S)' },
                        ].map(({ tool, icon, title }) => (
                            <button key={tool} onClick={() => setActiveTool(tool)}
                                className={`p-2 rounded-lg transition-all cursor-pointer text-[11px] flex items-center gap-1 ${activeTool === tool ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                                title={title}>{icon}</button>
                        ))}
                        <div className="w-[1px] bg-slate-700/50 mx-1" />
                        {[
                            { tool: 'rect', icon: <Square size={16} />, title: 'Rectangle (Re)' },
                            { tool: 'circle', icon: <Circle size={16} />, title: 'Circle (C)' },
                            { tool: 'polygon', icon: <Hexagon size={16} />, title: 'Polygon' },
                            { tool: 'arc', icon: <CircleDashed size={16} />, title: 'Arc' },
                            { tool: 'bezier', icon: <PenTool size={16} />, title: 'Bezier Curve' },
                            { tool: 'ruler', icon: <Ruler size={16} />, title: 'Measure / Line' },
                            { tool: 'pencil', icon: <PencilRuler size={16} />, title: 'Polyline (P)' },
                            { tool: 'dimension', icon: <DimIcon size={16} />, title: 'Dimension (DIM)' },
                        ].map(({ tool, icon, title }) => (
                            <button key={tool} onClick={() => setActiveTool(tool)}
                                className={`p-2 rounded-lg transition-all cursor-pointer ${activeTool === tool ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                                title={title}>{icon}</button>
                        ))}
                        <div className="w-[1px] bg-slate-700/50 mx-1" />
                        <button onClick={() => { if (selectedIds.length > 0) duplicateObjects() }}
                            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700/60 transition-all cursor-pointer"
                            title="Duplicate selected (Ctrl+D)">
                            <Copy size={16} />
                        </button>
                        <button onClick={() => { if (selectedIds.length > 0) mirrorObjects('y') }}
                            className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-700/60 transition-all cursor-pointer"
                            title="Mirror selected (X axis)">
                            <FlipHorizontal size={16} />
                        </button>
                        <button onClick={() => { if (selectedIds.length > 0) deleteObjects() }}
                            className="p-2 rounded-lg text-red-500 hover:text-red-400 hover:bg-slate-700/60 transition-all cursor-pointer"
                            title="Delete selected (Del)">
                            <Trash2 size={16} />
                        </button>
                        <div className="w-[1px] bg-slate-700/50 mx-1" />
                        <button
                            onClick={handleExtrude2DToCad}
                            disabled={isExtrudingCad}
                            className="px-2.5 py-1.5 rounded-lg bg-sky-600/80 hover:bg-sky-500 disabled:opacity-50 text-white text-[11px] font-medium flex items-center gap-1 cursor-pointer"
                            title="Extrude selected 2D profile to OpenCASCADE B-Rep solid and auto-subtract interior circles as bores">
                            <Layers size={14} />
                            <span>{isExtrudingCad ? 'Extruding…' : '2D → CAD'}</span>
                        </button>
                    </>
                ) : (
                    <>
                        {}
                        {[
                            { tool: 'select', icon: <MousePointer2 size={16} />, title: 'Select' },
                            { tool: 'translate', icon: <Move size={16} />, title: 'Translate' },
                            { tool: 'rotate', icon: <RefreshCw size={16} />, title: 'Rotate' },
                            { tool: 'scale', icon: <Maximize size={16} />, title: 'Scale' },
                        ].map(({ tool, icon, title }) => (
                            <button key={tool} onClick={() => setActive3DTool(tool)}
                                className={`p-2 rounded-lg transition-all cursor-pointer text-[11px] flex items-center gap-1 ${active3DTool === tool ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                                title={title}>{icon}</button>
                        ))}
                        <div className="w-[1px] bg-slate-700/50 mx-1" />
                        <button onClick={() => setActive3DTool('extrude')}
                            className={`p-2 rounded-lg transition-all cursor-pointer text-[11px] flex items-center gap-1 ${active3DTool === 'extrude' ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                            title="Extrude (Push/Pull 2D Shapes)"><Layers size={16} /></button>
                        <div className="w-[1px] bg-slate-700/50 mx-1" />
                        {[
                            { tool: 'cube', icon: <Box size={16} />, title: 'Add Cube' },
                            { tool: 'sphere', icon: <Globe size={16} />, title: 'Add Sphere' },
                            { tool: 'cylinder', icon: <Cylinder size={16} />, title: 'Add Cylinder' },
                            { tool: 'cone', icon: <Cone size={16} />, title: 'Add Cone' },
                            { tool: 'torus', icon: <CircleDashed size={16} />, title: 'Add Torus' },
                            { tool: 'plane', icon: <Square size={16} />, title: 'Add Plane' },
                            { tool: 'capsule', icon: <Activity size={16} />, title: 'Add Capsule' },
                        ].map(({ tool, icon, title }) => (
                            <button key={tool} onClick={() => setActive3DTool(tool)}
                                className={`p-2 rounded-lg transition-all cursor-pointer ${active3DTool === tool ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                                title={title}>{icon}</button>
                        ))}
                    </>
                )}
                <div className="w-[1px] bg-slate-700/50 mx-1" />
                <button
                    onClick={() => setIs3DView(!is3DMode)}
                    className={`p-2 rounded-lg transition-all cursor-pointer ${is3DMode ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                    title={is3DMode ? 'Switch to 2D' : 'Enter 3D Modeling'}>
                    {is3DMode ? <Layers size={16} /> : <Box size={16} />}
                </button>
                <button
                    onClick={() => setIsSplitView(!isSplitView)}
                    className={`p-2 rounded-lg transition-all cursor-pointer ${isSplitView ? 'tool-active' : 'text-slate-400 hover:text-white hover:bg-slate-700/60'}`}
                    title={isSplitView ? 'Single View' : 'Split View'}>
                    <Layers size={16} />
                </button>
                <button
                    onClick={handleQuickLoadCrankSlider}
                    className="px-2.5 py-1.5 rounded-lg bg-emerald-700/80 hover:bg-emerald-600 text-white text-[11px] font-medium cursor-pointer"
                    title="Load canonical motor-driven Crank–Slider v1 assembly">
                    Crank–Slider
                </button>
                <div className="relative">
                    <button
                        onClick={() => setExportMenuOpen(o => !o)}
                        disabled={exporting}
                        className={`p-2 rounded-lg transition-all cursor-pointer text-slate-400 hover:text-white hover:bg-slate-700/60 ${exportMenuOpen ? 'tool-active' : ''} ${exporting ? 'opacity-60 cursor-wait' : ''}`}
                        title="Export model (GLB / STL / OBJ)">
                        <Download size={16} />
                    </button>
                    {exportMenuOpen && (
                        <>
                            <div className="fixed inset-0 z-40" onClick={() => setExportMenuOpen(false)} />
                            <div className="absolute left-0 top-full mt-1 z-50 glass p-1 rounded-lg shadow-2xl flex flex-col min-w-[120px]"
                                onClick={(e) => e.stopPropagation()}>
                                {['glb', 'stl', 'obj'].map(fmt => (
                                    <button key={fmt}
                                        disabled={exporting}
                                        onClick={() => {
                                            setExportMenuOpen(false);
                                            setExporting(true);
                                            exportScene(fmt, objects, shapes3D)
                                                .catch(err => console.error('export failed:', err))
                                                .finally(() => setExporting(false));
                                        }}
                                        className="px-3 py-1.5 text-left text-[11px] text-slate-300 hover:text-white hover:bg-slate-700/60 rounded-md transition-colors cursor-pointer uppercase disabled:opacity-50">
                                        {exporting ? '...' : `.${fmt}`}
                                    </button>
                                ))}
                            </div>
                        </>
                    )}
                </div>
            </div>

            {cadStatusMsg && (
                <div
                    className={`absolute top-20 left-4 z-40 max-w-md px-3 py-2 rounded-lg border text-xs flex items-center gap-3 shadow-xl backdrop-blur ${
                        cadStatusMsg.ok
                            ? 'bg-emerald-950/90 border-emerald-500/40 text-emerald-200'
                            : 'bg-rose-950/90 border-rose-500/40 text-rose-200'
                    }`}
                >
                    <span>{cadStatusMsg.text}</span>
                    <button
                        onClick={() => setCadStatusMsg(null)}
                        className="ml-auto text-slate-400 hover:text-white cursor-pointer font-bold"
                        title="Dismiss"
                    >
                        ×
                    </button>
                </div>
            )}

            {}
            <div className="absolute top-4 right-4 z-30 flex flex-col gap-2">
                <div className="glass p-1.5 rounded-xl flex flex-col gap-1">
                    <button
                        onClick={rotateView}
                        className={`p-2 transition-colors cursor-pointer rounded-lg ${'text-slate-300 hover:text-white'} `}
                        title={`View: ${viewMode} `}
                    >
                        <Video size={18} />
                    </button>
                    <button
                        onClick={toggleGrid}
                        className={`p-2 transition-colors cursor-pointer rounded-lg ${showGrid ? 'text-primary bg-primary/10' : 'text-slate-500 hover:text-white'} `}
                        title="Toggle Grid"
                    >
                        <Grid size={18} />
                    </button>
                    <button
                        onClick={() => setSnappingEnabled(!snappingEnabled)}
                        className={`p-2 transition-colors cursor-pointer rounded-lg ${snappingEnabled ? 'text-primary bg-primary/10' : 'text-slate-500 hover:text-white'} `}
                        title="Toggle Snap to Grid/Objects"
                    >
                        <InfinityIcon size={18} />
                    </button>
                    <button
                        onClick={() => { setZoomLevel(1.0); setPan({ x: 0, y: 0 }); }}
                        className="p-2 text-slate-300 hover:text-white transition-colors cursor-pointer"
                        title="Reset View"
                    >
                        <RefreshCw size={18} />
                    </button>
                    <button
                        onClick={fitToScreen}
                        className="p-2 text-slate-300 hover:text-white transition-colors cursor-pointer"
                        title="Fit to Screen"
                    >
                        <Maximize size={18} />
                    </button>
                </div>
                <div className="glass p-1.5 rounded-xl flex flex-col gap-1">
                    <button
                        onClick={handleZoomIn}
                        className="p-2 text-slate-300 hover:text-white transition-colors cursor-pointer"
                    >
                        <Plus size={18} />
                    </button>
                    <button
                        onClick={handleZoomOut}
                        className="p-2 text-slate-300 hover:text-white transition-colors cursor-pointer"
                    >
                        <Minus size={18} />
                    </button>
                </div>
            </div>

            {}
            <div className="flex-1 relative">
                {isSplitView ? (
                    <div className="absolute inset-0 grid grid-cols-2 gap-0">
                        <div className="relative border-r border-slate-800">
                            <div
                                onWheel={onWheel}
                                style={{
                                    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoomLevel}) rotateX(${getRotation().rotateX}deg) rotateY(${getRotation().rotateY}deg) rotateZ(${getRotation().rotateZ}deg)`,
                                    transformOrigin: '0 0'
                                }}
                                className="relative w-full h-full flex items-center justify-center transform-gpu touch-none min-w-[400px] min-h-[300px] transition-transform duration-150"
                            >
                                {!hasContent && (
                                    <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                                        <div className="w-64 h-64 border border-primary/40 flex items-center justify-center">
                                            <div className="w-48 h-48 bg-primary/10 border-2 border-primary flex items-center justify-center rounded-xl glass shadow-[0_0_50px_rgba(37,106,244,0.3)]">
                                                <Cpu size={64} className="text-primary" />
                                            </div>
                                        </div>
                                    </div>
                                )}
                                <svg
                                    ref={svgRef}
                                    className="absolute inset-0 w-full h-full z-20"
                                    style={{
                                        cursor: activeTool === 'select' ? 'default' : activeTool === 'move' ? 'move' : 'crosshair'
                                    }}
                                    onPointerDown={handlePointerDown}
                                    onPointerMove={handlePointerMove}
                                    onPointerUp={handlePointerUp}
                                    onPointerLeave={handlePointerUp}
                                >
                                    {hatchPatterns}
                                    {renderedObjectNodes}
                                    {renderedHandleNodes}
                                    <defs>
                                        <marker id="dim-arrow" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto">
                                            <path d="M0,0 L6,3 L0,6 Z" fill="#f59e0b" />
                                        </marker>
                                    </defs>
                                    {snapPoint && snapPoint.snapped && (
                                        <g transform={`translate(${snapPoint.x}, ${snapPoint.y})`}>
                                            {snapPoint.type === 'endpoint' && (
                                                <rect x="-4" y="-4" width="8" height="8" fill="none" stroke="#22c55e" strokeWidth="1.5" />
                                            )}
                                            {snapPoint.type === 'midpoint' && (
                                                <path d="M -5 4 L 5 4 L 0 -5 Z" fill="none" stroke="#3b82f6" strokeWidth="1.5" />
                                            )}
                                            {snapPoint.type === 'center' && (
                                                <circle r="5" fill="none" stroke="#8b5cf6" strokeWidth="1.5" />
                                            )}
                                            {snapPoint.type === 'grid' && (
                                                <rect x="-2" y="-2" width="4" height="4" fill="none" stroke="#fbbf24" strokeWidth="1" />
                                            )}
                                        </g>
                                    )}
                                    {currentAction?.type === 'select_window' && (
                                        <rect
                                            x={Math.min(currentAction.startX, currentAction.currentX)}
                                            y={Math.min(currentAction.startY, currentAction.currentY)}
                                            width={Math.abs(currentAction.currentX - currentAction.startX)}
                                            height={Math.abs(currentAction.currentY - currentAction.startY)}
                                            fill={currentAction.currentX > currentAction.startX ? 'rgba(59, 130, 246, 0.2)' : 'rgba(34, 197, 94, 0.2)'}
                                            stroke={currentAction.currentX > currentAction.startX ? '#3b82f6' : '#22c55e'}
                                            strokeWidth="1"
                                            strokeDasharray={currentAction.currentX > currentAction.startX ? '' : '4 4'}
                                        />
                                    )}
                                    {!is3DMode && (
                                        <g transform={`translate(${cursorPos.x + 15}, ${cursorPos.y - 15})`} style={{ pointerEvents: 'none' }}>
                                            <rect
                                                x="0" y="-12" width="70" height="28"
                                                fill="rgba(15, 23, 42, 0.8)"
                                                rx="4"
                                                className="stroke-slate-700/50"
                                            />
                                            <text x="6" y="2" fill="#94a3b8" fontSize="9" fontFamily="monospace">
                                                X: {cursorPos.x.toFixed(1)}
                                            </text>
                                            <text x="6" y="12" fill="#94a3b8" fontSize="9" fontFamily="monospace">
                                                Y: {cursorPos.y.toFixed(1)}
                                            </text>
                                            {currentAction && (currentAction.startX !== undefined) && (
                                                <text x="6" y="-6" fill="#fbbf24" fontSize="10" fontWeight="bold" fontFamily="monospace">
                                                    L: {Math.sqrt((cursorPos.x - currentAction.startX) ** 2 + (cursorPos.y - currentAction.startY) ** 2).toFixed(1)}
                                                </text>
                                            )}
                                        </g>
                                    )}
                                </svg>
                            </div>
                        </div>
                        <div className="relative">
                            <Viewport3D objects={renderedObjects} isSimulating={isSimulating} />
                        </div>
                    </div>
                ) : is3DMode ? (
                    <div className="absolute inset-0 w-full h-full z-20">
                        <Viewport3D objects={renderedObjects} isSimulating={isSimulating} />
                        {useStore.getState().demoOverlay && (
                            <div className="absolute top-4 right-4 glass p-4 rounded-xl border border-primary/20 shadow-2xl animate-in fade-in slide-in-from-top-4 duration-500 max-w-xs transition-all">
                                <h3 className="text-primary font-bold text-lg flex items-center gap-2 mb-1">
                                    <div className="w-2 h-2 rounded-full bg-primary animate-pulse" />
                                    {useStore.getState().demoOverlay.title}
                                </h3>
                                <div className="text-xs text-slate-400 font-mono whitespace-pre-line leading-relaxed">
                                    {useStore.getState().demoOverlay.description}
                                </div>
                                <div className="mt-3 pt-3 border-t border-slate-700/50 flex justify-between items-center text-[10px] text-slate-500">
                                    <span>PHYSICS ENGINE: REALIS CORE v0.1.0</span>
                                    <span>FPS: 60.0</span>
                                </div>
                            </div>
                        )}
                    </div>
                ) : (
                    <div
                        onWheel={onWheel}
                        style={{
                            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoomLevel}) rotateX(${getRotation().rotateX}deg) rotateY(${getRotation().rotateY}deg) rotateZ(${getRotation().rotateZ}deg)`,
                            transformOrigin: '0 0'
                        }}
                        className="relative w-full h-full flex items-center justify-center transform-gpu touch-none min-w-[800px] min-h-[600px] transition-transform duration-150"
                    >
                        {!hasContent && (
                            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                                <div className="w-64 h-64 border border-primary/40 flex items-center justify-center">
                                    <div className="w-48 h-48 bg-primary/10 border-2 border-primary flex items-center justify-center rounded-xl glass shadow-[0_0_50px_rgba(37,106,244,0.3)]">
                                        <Cpu size={64} className="text-primary" />
                                    </div>
                                </div>
                            </div>
                        )}
                        {}
                        <svg
                            ref={svgRef}
                            className="absolute inset-0 w-full h-full z-20"
                            style={{
                                cursor: activeTool === 'select' ? 'default' : activeTool === 'move' ? 'move' : 'crosshair'
                            }}
                            onPointerDown={handlePointerDown}
                            onPointerMove={handlePointerMove}
                            onPointerUp={handlePointerUp}
                            
                            onPointerLeave={handlePointerUp}
                        >
                            {hatchPatterns}
                            {renderedObjectNodes}
                            {renderedHandleNodes}

                            {}
                            <defs>
                                <marker id="dim-arrow" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto">
                                    <path d="M0,0 L6,3 L0,6 Z" fill="#f59e0b" />
                                </marker>
                                <marker id="move-arrow-x" markerWidth="10" markerHeight="10" refX="6" refY="5" orient="auto">
                                    <path d="M0,0 L10,5 L0,10 Z" fill="#ef4444" />
                                </marker>
                                <marker id="move-arrow-y" markerWidth="10" markerHeight="10" refX="6" refY="5" orient="auto">
                                    <path d="M0,0 L10,5 L0,10 Z" fill="#22c55e" />
                                </marker>
                            </defs>

                            {}
                            {currentAction?.type === 'move' && selectedIds.length > 0 && (() => {
                                const obj = renderedObjects.find(o => o.id === selectedIds[0]);
                                if (!obj) return null;
                                let cx = 0, cy = 0;
                                if (obj.type === 'rect') { cx = obj.x + obj.width / 2; cy = obj.y + obj.height / 2; }
                                else if (obj.type === 'circle' || obj.type === 'polygon' || obj.type === 'arc') { cx = obj.cx; cy = obj.cy; }
                                else if (obj.type === 'ruler' || obj.type === 'dimension') { cx = (obj.x1 + obj.x2) / 2; cy = (obj.y1 + obj.y2) / 2; }
                                else if (obj.type === 'path' && obj.points && obj.points.length) {
                                    const xs = obj.points.map(p => p.x); const ys = obj.points.map(p => p.y);
                                    cx = (Math.min(...xs) + Math.max(...xs)) / 2; cy = (Math.min(...ys) + Math.max(...ys)) / 2;
                                }
                                return (
                                    <g key="move-gizmo" opacity="0.7">
                                        <circle cx={cx} cy={cy} r="6" fill="#0ea5e9" stroke="white" strokeWidth="1" />
                                        <line x1={cx} y1={cy} x2={cx + 40} y2={cy} stroke="#ef4444" strokeWidth="2" markerEnd="url(#move-arrow-x)" />
                                        <line x1={cx} y1={cy} x2={cx} y2={cy - 40} stroke="#22c55e" strokeWidth="2" markerEnd="url(#move-arrow-y)" />
                                        <text x={cx + 46} y={cy + 4} fill="#ef4444" fontSize="9" fontFamily="monospace">X</text>
                                        <text x={cx + 4} y={cy - 46} fill="#22c55e" fontSize="9" fontFamily="monospace">Y</text>
                                    </g>
                                );
                            })()}

                            {}
                            {snapPoint && snapPoint.snapped && (
                                <g transform={`translate(${snapPoint.x}, ${snapPoint.y})`}>
                                    {snapPoint.type === 'endpoint' && (
                                        <rect x="-4" y="-4" width="8" height="8" fill="none" stroke="#22c55e" strokeWidth="1.5" />
                                    )}
                                    {snapPoint.type === 'midpoint' && (
                                        <path d="M -5 4 L 5 4 L 0 -5 Z" fill="none" stroke="#3b82f6" strokeWidth="1.5" />
                                    )}
                                    {snapPoint.type === 'center' && (
                                        <circle r="5" fill="none" stroke="#8b5cf6" strokeWidth="1.5" />
                                    )}
                                    {snapPoint.type === 'grid' && (
                                        <rect x="-2" y="-2" width="4" height="4" fill="none" stroke="#fbbf24" strokeWidth="1" />
                                    )}
                                </g>
                            )}

                            {}
                            {currentAction?.type === 'select_window' && (
                                <rect
                                    x={Math.min(currentAction.startX, currentAction.currentX)}
                                    y={Math.min(currentAction.startY, currentAction.currentY)}
                                    width={Math.abs(currentAction.currentX - currentAction.startX)}
                                    height={Math.abs(currentAction.currentY - currentAction.startY)}
                                    fill={currentAction.currentX > currentAction.startX ? 'rgba(59, 130, 246, 0.2)' : 'rgba(34, 197, 94, 0.2)'}
                                    stroke={currentAction.currentX > currentAction.startX ? '#3b82f6' : '#22c55e'}
                                    strokeWidth="1"
                                    strokeDasharray={currentAction.currentX > currentAction.startX ? '' : '4 4'}
                                />
                            )}
                            {}
                            {!is3DMode && (
                                <g transform={`translate(${cursorPos.x + 15}, ${cursorPos.y - 15})`} style={{ pointerEvents: 'none' }}>
                                    <rect
                                        x="0" y="-12" width="70" height="28"
                                        fill="rgba(15, 23, 42, 0.8)"
                                        rx="4"
                                        className="stroke-slate-700/50"
                                    />
                                    <text x="6" y="2" fill="#94a3b8" fontSize="9" fontFamily="monospace">
                                        X: {cursorPos.x.toFixed(1)}
                                    </text>
                                    <text x="6" y="12" fill="#94a3b8" fontSize="9" fontFamily="monospace">
                                        Y: {cursorPos.y.toFixed(1)}
                                    </text>
                                    {currentAction && (currentAction.startX !== undefined) && (
                                        <text x="6" y="-6" fill="#fbbf24" fontSize="10" fontWeight="bold" fontFamily="monospace">
                                            L: {Math.sqrt((cursorPos.x - currentAction.startX) ** 2 + (cursorPos.y - currentAction.startY) ** 2).toFixed(1)}
                                        </text>
                                    )}
                                </g>
                            )}
                        </svg>

                        {}
                        <div className="absolute bottom-10 left-10 flex flex-col text-[10px] font-mono text-slate-500 gap-1 pointer-events-none">
                            <div className="flex items-center gap-2"><span className="w-4 h-[2px] bg-red-500"></span> X-AXIS</div>
                            <div className="flex items-center gap-2"><span className="w-4 h-[2px] bg-green-500"></span> Y-AXIS</div>
                            <div className="flex items-center gap-2"><span className="w-4 h-[2px] bg-primary"></span> Z-AXIS</div>
                        </div>
                    </div>
                )}
            </div>

            {}
            <CommandLine />

            {}
            <div className="glass px-6 py-3 flex items-center gap-6 shadow-2xl z-30 border-t border-slate-800">
                <div className="flex items-center gap-4">
                    <button
                        onClick={() => { resetPlayback(); setCurrentFrameIndex(0); }}
                        className="p-2 text-slate-400 hover:text-white cursor-pointer"
                    >
                        <SkipBack size={18} />
                    </button>
                    <button
                        onClick={simulationFrames.length > 0 ? togglePlayback : handleSimulate}
                        disabled={isSimulating}
                        className={`size-10 bg-primary hover:bg-primary/80 text-white rounded-full flex items-center justify-center shadow-lg shadow-primary/40 transition-all cursor-pointer ${isSimulating ? 'animate-pulse opacity-50' : ''} `}
                    >
                        {isPlaying ? <Square size={16} fill="currentColor" /> : <Play size={20} fill="currentColor" className="ml-1" />}
                    </button>
                    <button
                        onClick={() => setCurrentFrameIndex(prev => Math.min(prev + 5, simulationFrames.length - 1))}
                        className="p-2 text-slate-400 hover:text-white cursor-pointer"
                    >
                        <SkipForward size={18} />
                    </button>
                </div>

                <div className="h-8 w-[1px] bg-slate-700/50"></div>

                {}
                <div className="flex items-center gap-1">
                    <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider mr-2">Presets</span>
                    <select
                        onChange={(e) => {
                            if (e.target.value) {
                                SimulationDemoManager.loadDemo(e.target.value, useStore.getState());
                                useStore.getState().setActiveWorkspace('simulate');
                            }
                        }}
                        defaultValue=""
                        className="bg-slate-900 border border-slate-700 text-slate-200 text-xs font-medium rounded-lg px-3 py-1.5 outline-none cursor-pointer hover:border-primary/50 transition-colors shadow-inner"
                    >
                        <option value="" disabled>Select Physics Preset...</option>
                        {PRESET_CATALOG.map(p => (
                            <option key={p.id} value={p.id}>{p.name}</option>
                        ))}
                    </select>
                </div>
                <div className="h-8 w-[1px] bg-slate-700/50"></div>
                <div className="flex items-center gap-1">
                    <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider mr-2">Demos</span>
                    {[
                        { id: 'free_fall', label: 'Drop', title: 'Free Fall (100m Drop)' },
                        { id: 'single_pendulum', label: 'Pivot', title: 'Pendulum Constraint' },
                        { id: 'elastic_inelastic_collision', label: 'Impact', title: 'Elastic Collision' },
                        { id: 'domino_chain', label: 'Domino', title: 'Domino Chain' },
                        { id: 'orbital_mechanics', label: 'Orbit', title: 'Orbital Motion' },
                    ].map(demo => (
                        <button
                            key={demo.id}
                            onClick={() => {
                                SimulationDemoManager.loadDemo(demo.id, useStore.getState());
                                useStore.getState().setActiveWorkspace('simulate');
                            }}
                            className="px-3 py-1.5 rounded-lg text-[11px] font-medium bg-slate-800/50 text-slate-400 hover:bg-primary/20 hover:text-primary transition-all cursor-pointer border border-transparent hover:border-primary/30"
                            title={demo.title}
                        >
                            {demo.label}
                        </button>
                    ))}
                </div>
                <div className="h-8 w-[1px] bg-slate-700/50"></div>
                <div className="flex flex-col min-w-64">
                    <div className="flex justify-between text-[10px] mb-1 font-mono text-slate-500">
                        <span>TIMELINE {isSimulating && "- COMPUTING..."}</span>
                        <span>
                            {simulationFrames.length > 0
                                ? `${(simulationFrames[currentFrameIndex]?.time || 0).toFixed(2)}s / ${(simulationFrames[simulationFrames.length - 1]?.time || 0).toFixed(2)}s`
                                : "0.00s / 0.00s"}
                        </span>
                    </div>
                    <div className="relative w-full h-1.5 flex items-center">
                        <input
                            type="range"
                            min="0"
                            max={Math.max(0, simulationFrames.length - 1)}
                            value={currentFrameIndex}
                            onChange={(e) => {
                                if (isPlaying) togglePlayback();
                                setCurrentFrameIndex(parseInt(e.target.value));
                            }}
                            className="w-full h-full appearance-none bg-slate-800 rounded-full outline-none cursor-pointer accent-primary slider-thumb"
                        />
                        {}
                        <div
                            className="absolute left-0 top-0 h-full bg-primary/40 rounded-full pointer-events-none"
                            style={{ width: simulationFrames.length > 0 ? `${(currentFrameIndex / (simulationFrames.length - 1)) * 100}%` : '0%' }}
                        />
                    </div>
                </div>
            </div>
        </div>
    )
}