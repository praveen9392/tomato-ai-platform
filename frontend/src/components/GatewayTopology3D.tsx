import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Badge, Button } from "./UI";

interface NodeInfo {
  id: string;
  step: string;
  label: string;
  role: string;
  desc: string;
  color: number;
  pos: [number, number, number];
}

const PIPELINE_NODES: NodeInfo[] = [
  {
    id: "client",
    step: "1",
    label: "Client App",
    role: "Your App / SDK",
    desc: "Sends OpenAI-compatible chat/completion requests with your Bearer API key.",
    color: 0x94a3b8,
    pos: [-3.0, 0.1, 0],
  },
  {
    id: "gateway",
    step: "2",
    label: "Tomato AI Gateway",
    role: "Auth & Guardrails",
    desc: "Validates API key, enforces team RPM/budget limits, and redacts PII/blocked topics.",
    color: 0xef4444,
    pos: [-1.5, -0.25, 0.3],
  },
  {
    id: "cache",
    step: "3",
    label: "Semantic Cache",
    role: "Sub-ms Hit",
    desc: "Checks tenant-isolated cosine + numeric-guard cache before calling any LLM.",
    color: 0x3b82f6,
    pos: [0.0, 0.25, 0.1],
  },
  {
    id: "router",
    step: "4",
    label: "Policy Router",
    role: "Resilience",
    desc: "Selects provider based on team policy (auto/fast/strong) with circuit breakers & retries.",
    color: 0xf59e0b,
    pos: [1.5, -0.2, -0.2],
  },
  {
    id: "providers",
    step: "5",
    label: "LLM Providers",
    role: "Mock / Gemini / Groq",
    desc: "Executes inference via mock-first adapters and emits async observability traces.",
    color: 0x10b981,
    pos: [3.0, 0.1, 0],
  },
];

export function GatewayTopology3D({ activePulse = false }: { activePulse?: boolean }) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const labelRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const [selected, setSelected] = useState<NodeInfo>(PIPELINE_NODES[1]);
  const [enabled, setEnabled] = useState(() => {
    if (typeof window === "undefined") return true;
    return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });

  useEffect(() => {
    if (!enabled || !mountRef.current) return;
    const container = mountRef.current;
    const width = container.clientWidth || 640;
    const height = 210;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.35, 6.2);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const ambient = new THREE.AmbientLight(0xffffff, 0.75);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
    keyLight.position.set(3, 4, 5);
    scene.add(ambient, keyLight);

    const group = new THREE.Group();
    scene.add(group);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];
    const nodeGeo = new THREE.IcosahedronGeometry(0.28, 1);
    geometries.push(nodeGeo);
    const meshes: THREE.Mesh[] = [];

    for (const n of PIPELINE_NODES) {
      const mat = new THREE.MeshStandardMaterial({
        color: n.color,
        roughness: 0.25,
        metalness: 0.35,
      });
      materials.push(mat);
      const mesh = new THREE.Mesh(nodeGeo, mat);
      mesh.position.set(...n.pos);
      group.add(mesh);
      meshes.push(mesh);
    }

    const points = PIPELINE_NODES.map((n) => new THREE.Vector3(...n.pos));
    const lineGeo = new THREE.BufferGeometry().setFromPoints(points);
    const lineMat = new THREE.LineBasicMaterial({ color: 0x64748b, transparent: true, opacity: 0.85 });
    geometries.push(lineGeo);
    materials.push(lineMat);
    group.add(new THREE.Line(lineGeo, lineMat));

    const pulseGeo = new THREE.SphereGeometry(0.09, 12, 12);
    const pulseMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
    geometries.push(pulseGeo);
    materials.push(pulseMat);
    const pulse = new THREE.Mesh(pulseGeo, pulseMat);
    group.add(pulse);

    let isDragging = false;
    let prevX = 0;
    let prevY = 0;
    let targetRotY = 0;
    let targetRotX = 0.06;

    const onPointerDown = (e: PointerEvent) => {
      isDragging = true;
      prevX = e.clientX;
      prevY = e.clientY;
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!isDragging) return;
      targetRotY += (e.clientX - prevX) * 0.008;
      targetRotX = Math.max(-0.45, Math.min(0.45, targetRotX + (e.clientY - prevY) * 0.006));
      prevX = e.clientX;
      prevY = e.clientY;
    };
    const onPointerUp = () => {
      isDragging = false;
    };

    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);

    let frameId = 0;
    let t = 0;
    const animate = () => {
      frameId = requestAnimationFrame(animate);
      t += activePulse ? 0.04 : 0.014;
      if (!isDragging) targetRotY += 0.0015;
      group.rotation.y += (targetRotY - group.rotation.y) * 0.08;
      group.rotation.x += (targetRotX - group.rotation.x) * 0.08;
      meshes.forEach((m, i) => {
        m.rotation.y += 0.007 + i * 0.0015;
      });
      const progress = (t % 4) / 4;
      const seg = Math.min(3, Math.floor(progress * 4));
      const localT = progress * 4 - seg;
      pulse.position.lerpVectors(points[seg], points[seg + 1], localT);

      // Project 3D node positions to 2D floating labels
      const w = container.clientWidth || 640;
      const projVec = new THREE.Vector3();
      meshes.forEach((mesh, idx) => {
        const el = labelRefs.current[idx];
        if (!el) return;
        mesh.getWorldPosition(projVec);
        projVec.y += 0.45;
        projVec.project(camera);
        const x = (projVec.x * 0.5 + 0.5) * w;
        const y = (-projVec.y * 0.5 + 0.5) * height;
        el.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`;
      });

      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 640;
      camera.aspect = w / height;
      camera.updateProjectionMatrix();
      renderer.setSize(w, height);
    };
    window.addEventListener("resize", onResize);

    return () => {
      cancelAnimationFrame(frameId);
      dom.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
      window.removeEventListener("resize", onResize);
      geometries.forEach((g) => g.dispose());
      materials.forEach((m) => m.dispose());
      renderer.dispose();
    };
  }, [enabled, activePulse]);

  return (
    <div className="card" style={{ padding: 16 }}>
      <div className="row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
        <div className="row">
          <h2 style={{ margin: 0 }}>How Tomato AI Routes Your Request</h2>
          <Badge tone="blue">Drag 3D to rotate</Badge>
        </div>
        <Button variant="secondary" onClick={() => setEnabled((e) => !e)} style={{ padding: "4px 10px", fontSize: 12 }}>
          {enabled ? "Hide 3D" : "Show 3D"}
        </Button>
      </div>

      <p className="kpi-label" style={{ marginBottom: 10 }}>
        Red pulse = live API request traversing <strong>Client → Gateway → Cache → Router → LLM</strong>. Click any node to inspect.
      </p>

      {enabled && (
        <div
          style={{
            position: "relative",
            width: "100%",
            height: 210,
            borderRadius: 8,
            overflow: "hidden",
            background: "radial-gradient(circle at 50% 50%, rgba(30,41,59,0.55) 0%, rgba(9,13,22,0.9) 100%)",
            marginBottom: 12,
          }}
        >
          <div
            ref={mountRef}
            style={{ width: "100%", height: "100%", cursor: "grab" }}
            aria-label="Interactive 3D LLM Gateway request flow: Client App to Tomato AI Gateway to Semantic Cache to Policy Router to LLM Providers"
          />
          {PIPELINE_NODES.map((n, idx) => (
            <button
              key={n.id}
              ref={(el) => {
                labelRefs.current[idx] = el;
              }}
              onClick={() => setSelected(n)}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                padding: "3px 8px",
                fontSize: 11,
                fontWeight: 600,
                borderRadius: 999,
                border: `1px solid ${selected.id === n.id ? "#ef4444" : "rgba(148,163,184,0.35)"}`,
                background: selected.id === n.id ? "rgba(239,68,68,0.9)" : "rgba(15,23,42,0.85)",
                color: "#f8fafc",
                cursor: "pointer",
                pointerEvents: "auto",
                whiteSpace: "nowrap",
              }}
            >
              {n.step}. {n.label}
            </button>
          ))}
        </div>
      )}

      <div className="row" style={{ marginBottom: 10 }}>
        {PIPELINE_NODES.map((n) => (
          <Button
            key={n.id}
            variant={selected.id === n.id ? "primary" : "secondary"}
            onClick={() => setSelected(n)}
            style={{ padding: "6px 11px", fontSize: 12 }}
          >
            {n.step}. {n.label} ({n.role})
          </Button>
        ))}
      </div>
      <p className="kpi-label" style={{ margin: 0, fontSize: 13 }}>
        <strong>
          Step {selected.step} — {selected.label}:
        </strong>{" "}
        {selected.desc}
      </p>
    </div>
  );
}
