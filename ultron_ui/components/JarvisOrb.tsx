"use client";
import { useEffect, useRef, useState } from "react";
import { createOrbScene } from "@/lib/orbScene";

export default function JarvisOrb() {
  const containerRef = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState("INITIALISING");
  useEffect(() => {
    if (!containerRef.current) return;
    const scene = createOrbScene(containerRef.current);
    const update = (event: Event) => {
      const detail = (event as CustomEvent).detail;
      const speaking = Boolean(detail.speaking && !detail.muted);
      setStatus(detail.muted ? "MUTED" : speaking ? "SPEAKING" : detail.state);
      scene.setSpeaking(speaking);
    };
    window.addEventListener("ultron-state", update);
    return () => {
      window.removeEventListener("ultron-state", update);
      scene.dispose();
    };
  }, []);
  return <>
    <div ref={containerRef} className="orb-root" aria-label="Ultron voice visualization" />
    <div className="overlay-vignette" />
    <div className="overlay-grain" />
    <div className="overlay-scanlines" />
    <div className="hud hud-title">U.L.T.R.O.N.</div>
    <div className="assistant-status" role="status">{status}</div>
  </>;
}
