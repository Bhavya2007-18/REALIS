from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import re
import sys

try:
    from tools.sketch_ai.api import router as sketch_router
    from tools.cad.api import cad_router
    from tools.cad.ocp_service import cad_kernel_info
    from tools.solvers.api import solvers_router
    from tools.vv.api import vv_router
    from tools.libraries.api import libraries_router
    from tools.cpp_bridge import is_cpp_available, cpp_library_path, cpp_api_info, simulate_cpp
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools.sketch_ai.api import router as sketch_router
    from tools.cad.api import cad_router
    from tools.cad.ocp_service import cad_kernel_info
    from tools.solvers.api import solvers_router
    from tools.vv.api import vv_router
    from tools.libraries.api import libraries_router
    from tools.cpp_bridge import is_cpp_available, cpp_library_path, cpp_api_info, simulate_cpp

# Ensure REALIS root is in scope for core.ai_import
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.ai_import.models import AIImportRequest, AIImportResponse
from core.ai_import.pipeline import AISketchPipeline

ai_pipeline = AISketchPipeline()

app = FastAPI(
    title="REALIS Physics & Orchestration API",
    description="Hybrid solver orchestration API (C++17 realis_core via ctypes C ABI with Python reference fallback)",
)

# In-memory storage of the last simulation result, used by /api/context and /api/chat.
last_sim_result: Optional[Dict[str, Any]] = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sketch_router)
app.include_router(cad_router)
app.include_router(solvers_router)
app.include_router(vv_router)
app.include_router(libraries_router)


class Vector3(BaseModel):
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


class Vector2(BaseModel):
    x: float = 0.0
    y: float = 0.0


class CadGeometry(BaseModel):
    id: str = ""
    type: str = "box"
    position: Vector3 = Vector3()
    rotation: Vector3 = Vector3()
    dimensions: Vector3 = Vector3(x=1.0, y=1.0, z=1.0)
    path: Optional[List[Vector2]] = None
    depth: float = 0.0


class PhysicsProperties(BaseModel):
    mass: float = 1.0
    restitution: float = 0.5
    friction: float = 0.3
    is_static: bool = False
    initial_velocity: Vector3 = Vector3()
    initial_angular_velocity: Vector3 = Vector3()


class SceneObject(BaseModel):
    id: str
    geometry: CadGeometry
    physics: PhysicsProperties = PhysicsProperties()


class PhysicsConstraint(BaseModel):
    id: str = ""
    type: str = "distance"
    target_a: str
    target_b: Optional[str] = None
    distance: Optional[float] = 0.0
    pivot_a: Optional[Vector3] = None
    pivot_b: Optional[Vector3] = None
    axis: Optional[Vector3] = None
    angle_limit: Optional[float] = None
    min_limit: Optional[float] = None
    max_limit: Optional[float] = None
    motor_enabled: bool = False
    target_velocity: float = 0.0
    max_force: float = 1000.0
    target_linear_velocity_mps: Optional[float] = None
    max_force_N: Optional[float] = None
    target_angular_velocity_rad_s: Optional[float] = None
    max_torque_Nm: Optional[float] = None


class SimulationRequest(BaseModel):
    objects: List[SceneObject]
    constraints: List[PhysicsConstraint] = []
    time_step: float = 0.01
    duration: float = 2.0
    gravity: Vector3 = Vector3(x=0.0, y=-9.81, z=0.0)
    point_gravity: Optional[dict] = None
    sub_steps: int = 4
    air_resistance: float = 0.0
    backend: str = "auto"  # "auto" | "cpp" | "python"
    require_authoritative: bool = False


class JointReactionModel(BaseModel):
    joint_id: int = 0
    id: str = ""
    force_N: Vector3
    torque_Nm: Vector3
    constraint_error: float = 0.0


class ObjectState(BaseModel):
    id: str
    position: Vector3
    rotation: Vector3
    linear_velocity: Vector3
    angular_velocity: Vector3
    force: Optional[Vector3] = None


class ContactPoint(BaseModel):
    id_a: str
    id_b: str
    point: Dict[str, float]


class SimulationFrame(BaseModel):
    time: float
    states: List[ObjectState]
    contacts: List[ContactPoint] = []
    reactions: List[JointReactionModel] = []
    energy: Optional[Dict[str, float]] = None


class SimulationResponse(BaseModel):
    frames: List[SimulationFrame]
    energy_drift: float
    engine_used: str = "python_reference_v0.2"
    abi_info: Optional[Dict[str, int]] = None
    energy: Optional[Dict[str, float]] = None
    warnings: List[str] = []


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    scene: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    tool_calls: Optional[List[dict]] = None


@app.get("/")
def read_root():
    return {"status": "REALIS API Online"}


@app.post("/api/ai_import", response_model=AIImportResponse)
def run_ai_import(req: AIImportRequest):
    """Executes the Sketch-to-Simulation pipeline (supports user hypothesis confirmation)."""
    try:
        return ai_pipeline.process(req, force_hypothesis=req.force_hypothesis)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health_check():
    cpp_ok = is_cpp_available()
    return {
        "status": "ok",
        "engine": "cpp_realis_core" if cpp_ok else "python_reference_v0.2",
        "cpp_engine_available": cpp_ok,
        "cpp_library_path": cpp_library_path(),
        "cpp_abi_info": cpp_api_info(),
        "cad_kernel": cad_kernel_info(),
        "available_backends": ["cpp", "python"] if cpp_ok else ["python"],
        "physics_enabled": True,
        "sketch_pipeline": "local-opencv",
        "libraries_api": "/api/libraries",
    }


def _to_dict_objects(req: SimulationRequest) -> List[Dict[str, Any]]:
    out = []
    for obj in req.objects:
        out.append({
            "id": obj.id,
            "geometry": {
                "id": obj.geometry.id or obj.id,
                "type": obj.geometry.type,
                "position": obj.geometry.position.model_dump(),
                "rotation": obj.geometry.rotation.model_dump(),
                "dimensions": obj.geometry.dimensions.model_dump(),
            },
            "physics": {
                "mass": obj.physics.mass,
                "restitution": obj.physics.restitution,
                "friction": obj.physics.friction,
                "is_static": obj.physics.is_static,
                "initial_velocity": obj.physics.initial_velocity.model_dump(),
                "initial_angular_velocity": obj.physics.initial_angular_velocity.model_dump(),
            },
        })
    return out


def _to_dict_constraints(req: SimulationRequest) -> List[Dict[str, Any]]:
    out = []
    for idx, con in enumerate(req.constraints):
        out.append({
            "id": con.id or f"con_{idx}",
            "type": con.type,
            "target_a": con.target_a,
            "target_b": con.target_b,
            "distance": con.distance,
            "pivot_a": con.pivot_a.model_dump() if con.pivot_a else None,
            "pivot_b": con.pivot_b.model_dump() if con.pivot_b else None,
            "axis": con.axis.model_dump() if con.axis else None,
            "angle_limit": con.angle_limit,
            "min_limit": con.min_limit,
            "max_limit": con.max_limit,
            "motor_enabled": con.motor_enabled,
            "target_velocity": con.target_velocity,
            "max_force": con.max_force,
            "target_linear_velocity_mps": con.target_linear_velocity_mps,
            "max_force_N": con.max_force_N,
            "target_angular_velocity_rad_s": con.target_angular_velocity_rad_s,
            "max_torque_Nm": con.max_torque_Nm,
        })
    return out


@app.post("/simulate", response_model=SimulationResponse)
def run_simulation(req: SimulationRequest):
    from tools.physics import simulate as py_simulate

    objs = _to_dict_objects(req)
    cons = _to_dict_constraints(req)
    gravity = (req.gravity.x, req.gravity.y, req.gravity.z)
    backend_pref = (req.backend or "auto").lower()
    use_cpp = (
        backend_pref in ("auto", "cpp")
        and is_cpp_available()
        and req.point_gravity is None
    )

    if req.require_authoritative:
        if backend_pref == "python":
            raise HTTPException(
                status_code=400,
                detail="Authoritative runs cannot use Python reference fallback; native C++ backend is required.",
            )
        if not is_cpp_available():
            raise HTTPException(
                status_code=503,
                detail="Authoritative native C++ backend (realis_sim ABI v2) is required but not built.",
            )
        if req.point_gravity is not None:
            raise HTTPException(
                status_code=400,
                detail="Authoritative native C++ backend does not support point_gravity.",
            )
    elif backend_pref == "cpp" and not is_cpp_available():
        raise HTTPException(
            status_code=503,
            detail="C++ backend requested but realis_sim shared library (ABI v2) is not built.",
        )

    try:
        if use_cpp:
            result = simulate_cpp(
                objs,
                cons,
                time_step=req.time_step,
                duration=req.duration,
                gravity=gravity,
                sub_steps=req.sub_steps,
            )
        else:
            result = py_simulate(
                objs,
                cons,
                time_step=req.time_step,
                duration=req.duration,
                gravity=gravity,
                point_gravity=req.point_gravity,
                sub_steps=req.sub_steps,
                air_resistance=req.air_resistance,
            )

        frames = []
        for f in result["frames"]:
            states = []
            for st in f["states"]:
                force_dict = st.get("force")
                states.append(ObjectState(
                    id=st["id"],
                    position=Vector3(**st["position"]),
                    rotation=Vector3(**st["rotation"]),
                    linear_velocity=Vector3(**st["linear_velocity"]),
                    angular_velocity=Vector3(**st["angular_velocity"]),
                    force=Vector3(**force_dict) if force_dict else None,
                ))
            contacts = [
                ContactPoint(id_a=c["id_a"], id_b=c["id_b"], point=c["point"])
                for c in f.get("contacts", [])
            ]
            reactions = [
                JointReactionModel(
                    joint_id=int(r.get("joint_id", 0)),
                    id=str(r.get("id", "")),
                    force_N=Vector3(**r["force_N"]),
                    torque_Nm=Vector3(**r["torque_Nm"]),
                    constraint_error=float(r.get("constraint_error", 0.0)),
                )
                for r in f.get("reactions", [])
            ]
            frames.append(SimulationFrame(
                time=f["time"],
                states=states,
                contacts=contacts,
                reactions=reactions,
                energy=f.get("energy"),
            ))

        engine_used = result.get("engine_used", "python_reference_v0.2")
        warnings = list(result.get("warnings") or [])
        if use_cpp and req.air_resistance > 0.0:
            warnings.append("C++ realis_core does not model linear air_resistance yet; pass backend='python' when drag is required.")
        if backend_pref == "auto" and not use_cpp:
            warnings.append("Using Python reference solver (native C++ realis_sim library not built or point_gravity active).")

        global last_sim_result
        last_sim_result = {
            "engine_used": engine_used,
            "time_step": req.time_step,
            "sub_steps": req.sub_steps,
            "duration": req.duration,
            "n_frames": len(frames),
            "objects": [{"id": o.id} for o in req.objects],
            "constraints": [
                {"id": c.id, "type": c.type, "target_a": c.target_a, "target_b": c.target_b, "motor_enabled": c.motor_enabled}
                for c in req.constraints
            ],
            "gravity": req.gravity.model_dump(),
            "energy": result.get("energy", {}),
            "energy_drift": float(result.get("energy_drift", 0.0)),
            "contacts_count": result.get("contacts_count", 0),
            "warnings": warnings,
            "final_states": [s.model_dump() for s in frames[-1].states] if frames else [],
        }

        return SimulationResponse(
            frames=frames,
            energy_drift=float(result.get("energy_drift", 0.0)),
            engine_used=engine_used,
            abi_info=result.get("abi_info"),
            energy=result.get("energy"),
            warnings=warnings,
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Physics simulation failed: {str(e)}")


@app.get("/api/context")
def get_simulation_context():
    """Context Engineering endpoint: authoritative simulation state & provenance for AI reasoning."""
    if not last_sim_result:
        return {
            "status": "idle",
            "has_simulation": False,
            "cpp_engine_available": is_cpp_available(),
            "message": "No active or recent simulation session.",
        }
    return {
        "status": "completed",
        "has_simulation": True,
        "cpp_engine_available": is_cpp_available(),
        "summary": last_sim_result,
    }


@app.post("/api/chat", response_model=ChatResponse)
def handle_chat(req: ChatRequest):
    if not req.messages:
        raise HTTPException(status_code=400, detail="Empty messages")

    last_msg = req.messages[-1].content.lower()
    tool_calls = []
    reply = ""

    # Context-grounded analysis queries (backed by real /api/context telemetry)
    if any(k in last_msg for k in ["analyze", "energy", "drift", "status", "summary", "report", "efficiency", "validate", "result"]):
        if not last_sim_result:
            scene_note = f"\n\nCurrent scene context:\n{req.scene}" if req.scene else ""
            reply = (
                "No simulation has run yet, so no energy or drift metrics exist. "
                "Run a simulation first to inspect real energy conservation, contacts, and solver provenance."
                + scene_note
            )
        else:
            e = last_sim_result.get("energy", {})
            drift = last_sim_result.get("energy_drift", 0.0)
            engine = last_sim_result.get("engine_used", "unknown")
            contacts = last_sim_result.get("contacts_count", 0)
            warns = last_sim_result.get("warnings") or []
            verdict = "within <1% conservation bound" if drift < 1.0 else "exceeds 1% bound — reduce dt or increase sub-steps"
            reply = (
                f"Simulation Summary ({engine}, dt={last_sim_result.get('time_step')}s, "
                f"{last_sim_result.get('n_frames')} frames):\n"
                f"- Kinetic: {e.get('kinetic', 0):.3f} J | Potential: {e.get('potential', 0):.3f} J | Total: {e.get('total', 0):.3f} J\n"
                f"- Energy drift: {drift:.3f}% ({verdict})\n"
                f"- Contacts recorded: {contacts}"
            )
            if warns:
                reply += "\n- Warnings: " + "; ".join(warns)
        return ChatResponse(reply=reply, tool_calls=None)

    if any(k in last_msg for k in ["make it static", "make static", "make it a floor", "ground", "fix it in place", "don't move", "make it solid"]):
        reply = "Marked the selected object as static (immovable)."
        tool_calls.append({"tool": "set_physics", "args": {"field": "isStatic", "value": True}})
    elif any(k in last_msg for k in ["make it dynamic", "make dynamic", "unfix", "let it move"]):
        reply = "Marked the selected object as dynamic."
        tool_calls.append({"tool": "set_physics", "args": {"field": "isStatic", "value": False}})
    elif "mass" in last_msg and any(c.isdigit() for c in last_msg):
        nums = re.findall(r"\d+\.?\d*", last_msg)
        mass_val = float(nums[0])
        reply = f"Set mass of the selected object to **{mass_val} kg**."
        tool_calls.append({"tool": "set_physics", "args": {"field": "mass", "value": mass_val}})
    elif "friction" in last_msg and any(c.isdigit() for c in last_msg):
        nums = re.findall(r"\d+\.?\d*", last_msg)
        val = min(1.0, float(nums[0]))
        reply = f"Set friction to **{val}** on the selected object (range 0–1)."
        tool_calls.append({"tool": "set_physics", "args": {"field": "friction", "value": val}})
    elif any(k in last_msg for k in ["restitution", "bounciness", "bounce", "elastic"]) and any(c.isdigit() for c in last_msg):
        nums = re.findall(r"\d+\.?\d*", last_msg)
        val = min(1.0, float(nums[0]))
        reply = f"Set restitution to **{val}** on the selected object (range 0–1)."
        tool_calls.append({"tool": "set_physics", "args": {"field": "restitution", "value": val}})
    elif any(k in last_msg for k in ["pin it", "anchor", "pin to world", "pin to ground", "fixed joint", "fix to world"]):
        reply = "Added a **Fixed Anchor** constraint on the selected object."
        tool_calls.append({"tool": "add_joint", "args": {"type": "fixed"}})
    elif any(k in last_msg for k in ["hinge", "revolute"]):
        reply = "Added a **Hinge (Revolute)** joint on the selected object."
        tool_calls.append({"tool": "add_joint", "args": {"type": "hinge"}})
    elif any(k in last_msg for k in ["slider", "prismatic"]):
        reply = "Added a **Slider (Prismatic)** joint on the selected object."
        tool_calls.append({"tool": "add_joint", "args": {"type": "slider"}})
    elif any(k in last_msg for k in ["link", "distance joint", "rod", "connect objects", "joint between"]):
        reply = "Added a **Distance Joint** between the selected objects."
        tool_calls.append({"tool": "add_joint", "args": {"type": "distance"}})
    elif any(k in last_msg for k in ["cube", "box", "rectangle", "rect"]):
        nums = re.findall(r"\d+\.?\d*", last_msg)
        w = float(nums[0]) if len(nums) > 0 else 100.0
        h = float(nums[1]) if len(nums) > 1 else w
        reply = f"Created a **{int(w)}x{int(h)} rectangle**."
        tool_calls.append({"tool": "create_object", "args": {"type": "rect", "x": 300, "y": 200, "width": w, "height": h}})
    elif any(k in last_msg for k in ["circle", "sphere", "disc", "ball", "cylinder"]):
        nums = re.findall(r"\d+\.?\d*", last_msg)
        r = float(nums[0]) if nums else 50.0
        reply = f"Created a **circle with radius {int(r)}**."
        tool_calls.append({"tool": "create_object", "args": {"type": "circle", "cx": 400, "cy": 300, "r": r}})
    elif any(k in last_msg for k in ["simulate", "run simulation", "play", "start simulation"]):
        reply = "Starting simulation."
        tool_calls.append({"tool": "run_simulation", "args": {"action": "start"}})
    else:
        reply = (
            "Supported commands:\n"
            "- **'analyze simulation'** — inspect real energy, drift, contacts, and solver provenance\n"
            "- **'make it static'** / **'make it dynamic'** — toggle body mobility\n"
            "- **'set mass to 5'** / **'set friction to 0.3'** / **'set restitution to 0.5'**\n"
            "- **'pin it to world'** / **'add hinge joint'** / **'add slider joint'** / **'distance joint'**\n"
            "- **'draw a 100x50 box'** / **'draw a circle of radius 40'**"
        )

    return ChatResponse(reply=reply, tool_calls=tool_calls if tool_calls else None)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
