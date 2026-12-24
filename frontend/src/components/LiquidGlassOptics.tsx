import {useEffect, useState} from "react";

/**
 * Generates an analytic rounded-capsule displacement map for real backdrop
 * refraction. The center stays neutral (128,128); displacement is concentrated
 * in an 8–24px curved edge band, matching the StyleKit liquid-glass contract.
 */
function buildCapsuleDisplacementMap(): string {
  const width = 256;
  const height = 128;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) return "";
  const image = context.createImageData(width, height);
  const halfW = width / 2;
  const halfH = height / 2;
  const radius = halfH;
  const band = 24;

  const sdf = (px: number, py: number) => {
    const qx = Math.abs(px - halfW) - (halfW - radius);
    const qy = Math.abs(py - halfH) - (halfH - radius);
    return Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) + Math.min(Math.max(qx, qy), 0) - radius;
  };

  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const px = x + 0.5;
      const py = y + 0.5;
      const distance = sdf(px, py);
      const inside = -distance;
      let dx = 0;
      let dy = 0;
      if (inside > 0 && inside < band) {
        const nx = sdf(px + 1, py) - sdf(px - 1, py);
        const ny = sdf(px, py + 1) - sdf(px, py - 1);
        const length = Math.hypot(nx, ny) || 1;
        const t = 1 - inside / band;
        const strength = t * t * (3 - 2 * t) * 0.42;
        dx = (nx / length) * strength;
        dy = (ny / length) * strength;
      }
      const offset = (y * width + x) * 4;
      image.data[offset] = Math.max(0, Math.min(255, Math.round(128 + dx * 127)));
      image.data[offset + 1] = Math.max(0, Math.min(255, Math.round(128 + dy * 127)));
      image.data[offset + 2] = 128;
      image.data[offset + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return canvas.toDataURL("image/png");
}

export function LiquidGlassOptics() {
  const [mapUrl, setMapUrl] = useState("");

  useEffect(() => {
    const url = buildCapsuleDisplacementMap();
    setMapUrl(url);
    const chromium = /Chrome\/|Chromium\/|Edg\//.test(navigator.userAgent);
    if (url && chromium) {
      document.documentElement.classList.add("lg-refract");
    }
    return () => document.documentElement.classList.remove("lg-refract");
  }, []);

  useEffect(() => {
    const handlePointerMove = (event: PointerEvent) => {
      const target = (event.target as Element | null)?.closest?.("[data-glass]") as HTMLElement | null;
      if (!target) return;
      const rect = target.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      target.style.setProperty("--lg-mx", `${Math.max(0, Math.min(100, ((event.clientX - rect.left) / rect.width) * 100))}%`);
      target.style.setProperty("--lg-my", `${Math.max(0, Math.min(100, ((event.clientY - rect.top) / rect.height) * 100))}%`);
    };
    document.addEventListener("pointermove", handlePointerMove, {passive: true});
    return () => document.removeEventListener("pointermove", handlePointerMove);
  }, []);

  return (
    <svg aria-hidden="true" className="lg-optics-defs" focusable="false">
      <defs>
        <filter id="lg-refraction" x="-10%" y="-10%" width="120%" height="120%" colorInterpolationFilters="sRGB">
          {mapUrl && (
            <feImage
              href={mapUrl}
              x="0"
              y="0"
              width="100%"
              height="100%"
              preserveAspectRatio="none"
              result="lg-map"
            />
          )}
          <feDisplacementMap
            in="SourceGraphic"
            in2="lg-map"
            scale="34"
            xChannelSelector="R"
            yChannelSelector="G"
            result="lg-displaced"
          />
          <feGaussianBlur in="lg-displaced" stdDeviation="0.3" />
        </filter>
      </defs>
    </svg>
  );
}
