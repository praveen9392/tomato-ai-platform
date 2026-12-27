import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Badge, Button } from "./UI";

interface NodeInfo {
  id: string;
  label: string;
  desc: string;
  color: number;
  pos: [number, number, number];
}

const PIPELINE_NODES: NodeInfo[] = [
  {
    id: "guardrails",
    label: "Guardrails & PII",
    desc: "Pre-flight blocked-topic check, PII redaction, and JSON-schema validation.",
    color: 0xf59e0b,
    pos: [-2.4, 0.2, 0],
  },
  {
    id: "cache",
    label: "Semantic Cache",
    desc: "Tenant-isolated cosine + numeric-guard cache for sub-millisecond hits.",
    color: 0x3b82f6,
    pos: [-0.8, -0.35, 0.4],
  },
  {
    id: "router",
    label: "Policy Router",
    desc: "Routes auto/model requests with circuit breakers, retries, and budget gates.",
    color: 0xef4444,
    pos: [0.8, 0.35, -0.2],
  },
  {
    id: "providers",
    label: "LLM Providers",
    desc: "Mock-first adapters (Mock, Gemini, Groq) with global 3-call real quota.",
    color: 0x10b981,
    pos: [2.4, -0.1, 0],
  },
];

export function GatewayTopology3D({ activePulse = false }: { activePulse?: boolean }) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [selected, setSelected] = useState<NodeInfo>(PIPELINE_NODES[2]);
  const [enabled, setEnabled] = useState(() => {
    if (typeof window === "undefined") return true;
    return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  });

  useEffect(() => {
    if (!enabled || !mountRef.current) return;
    const container = mountRef.current;
    const width = container.clientWidth || 600;
    const height = 220;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
    camera.position.set(0, 0.4, 5.4);

    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const ambient = new THREE.AmbientLight(0xffffff, 0.7);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
    keyLight.position.set(3, 4, 5);
    scene.add(ambient, keyLight);

    const group = new THREE.Group();
    scene.add(group);

    const geometries: THREE.BufferGeometry[] = [];
    const materials: THREE.Material[] = [];

    // Nodes
    const nodeGeo = new THREE.IcosahedronGeometry(0.32, 1);
    geometries.push(nodeGeo);
    const meshes: THREE.Mesh[] = [];

    for (const n of PIPELINE_NODES) {
      const mat = new THREE.MeshStandardMaterial({
        color: n.color,
        roughness: 0.28,
        metalness: 0.35,
      });
      materials.push(mat);
      const mesh = new THREE.Mesh(nodeGeo, mat);
      mesh.position.set(...n.pos);
      group.add(mesh);
      meshes.push(mesh);
    }

    // Connecting lines
    const points = PIPELINE_NODES.map((n) => new THREE.Vector3(...n.pos));
    const lineGeo = new THREE.BufferGeometry().setFromPoints(points);
    const lineMat = new THREE.LineBasicMaterial({ color: 0x475569, transparent: true, opacity: 0.8 });
    geometries.push(lineGeo);
    materials.push(lineMat);
    group.add(new THREE.Line(lineGeo, lineMat));

    // Animated packet pulse
    const pulseGeo = new THREE.SphereGeometry(0.09, 12, 12);
    const pulseMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
    geometries.push(pulseGeo);
    materials.push(pulseMat);
    const pulse = new THREE.Mesh(pulseGeo, pulseMat);
    group.add(pulse);

    // Drag-to-rotate state
    let isDragging = false;
    let prevX = 0;
    let prevY = 0;
    let targetRotY = 0;
    let targetRotX = 0.08;

    const onPointerDown = (e: PointerEvent) => {
      isDragging = true;
      prevX = e.clientX;
      prevY = e.clientY;
    };
    const onPointerMove = (e: PointerEvent) => {
      if (!isDragging) return;
      targetRotY += (e.clientX - prevX) * 0.008;
      targetRotX = Math.max(-0.5, Math.min(0.5, targetRotX + (e.clientY - prevY) * 0.006));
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
      t += activePulse ? 0.035 : 0.012;
      if (!isDragging) {
        targetRotY += 0.002;
      }
      group.rotation.y += (targetRotY - group.rotation.y) * 0.08;
      group.rotation.x += (targetRotX - group.rotation.x) * 0.08;

      meshes.forEach((m, i) => {
        m.rotation.y += 0.008 + i * 0.002;
      });

      // Interpolate pulse along pipeline
      const progress = (t % 3) / 3;
      const seg = Math.min(2, Math.floor(progress * 3));
      const localT = progress * 3 - seg;
      pulse.position.lerpVectors(points[seg], points[seg + 1], localT);

      renderer.render(scene, camera);
    };
    animate();

    const onResize = () => {
      if (!container) return;
      const w = container.clientWidth || 600;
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
          <h2 style={{ margin: 0 }}>3D Gateway Pipeline Topology</h2>
          <Badge tone="blue">Drag to rotate</Badge>
        </div>
        <Button variant="secondary" onClick={() => setEnabled((e) => !e)} style={{ padding: "4px 10px", fontSize: 12 }}>
          {enabled ? "Disable 3D" : "Enable 3D"}
        </Button>
      </div>

      {enabled && (
        <div
          ref={mountRef}
          style={{
            width: "100%",
            height: 220,
            cursor: "grab",
            borderRadius: 8,
            background: "radial-gradient(circle at 50% 50%, #162033 0%, #090d16 100%)",
            marginBottom: 12,
          }}
          aria-label="Interactive 3D LLM Gateway topology"
        />
      )}

      <div className="row" style={{ marginBottom: 8 }}>
        {PIPELINE_NODES.map((n) => (
          <Button
            key={n.id}
            variant={selected.id === n.id ? "primary" : "secondary"}
            onClick={() => setSelected(n)}
            style={{ padding: "5px 10px", fontSize: 12 }}
          >
            {n.label}
          </Button>
        ))}
      </div>
      <p className="kpi-label" style={{ margin: 0 }}>
        <strong>{selected.label}:</strong> {selected.desc}
      </p>
    </div>
  );
}
