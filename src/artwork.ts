export const artworkSizes = [
  [600, 900],   // Portrait capsule
  [1920, 620],  // Hero
  [640, 240],   // Transparent logo
  [920, 430],   // Landscape header
  [256, 256],   // Shortcut icon
] as const;

export function renderArtwork(type: number): string {
  const [width, height] = artworkSizes[type];
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Steam 이미지 생성에 실패했습니다.");

  if (type !== 2) {
    ctx.fillStyle = "#102234";
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = "#164b67";
    ctx.beginPath();
    ctx.moveTo(width * 0.72, 0);
    ctx.lineTo(width, 0);
    ctx.lineTo(width, height);
    ctx.lineTo(width * 0.45, height);
    ctx.fill();

    ctx.strokeStyle = "#5ed8f5";
    ctx.lineWidth = Math.max(3, width * 0.006);
    ctx.beginPath();
    ctx.moveTo(width * 0.12, height * 0.78);
    ctx.lineTo(width * 0.32, height * 0.78);
    ctx.stroke();
  }

  ctx.fillStyle = "#f4faff";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = `bold ${Math.round(type === 4 ? 165 : Math.min(width / 6, height / 3))}px sans-serif`;
  ctx.fillText(type === 4 ? "N" : "NexonPlug", type === 1 ? width * 0.73 : width / 2,
    height / 2, width * (type === 1 ? 0.43 : 0.85));

  return canvas.toDataURL("image/png").split(",", 2)[1];
}
