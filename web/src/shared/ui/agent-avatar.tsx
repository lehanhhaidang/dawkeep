const palette = [
  "#3874ed",
  "#8f5ada",
  "#e18323",
  "#169b82",
  "#db5784",
  "#5271bc",
  "#c18a24",
  "#1494b6",
  "#9b64d8",
];
const antennas = [
  "M19 14V9h-2V5h6v4h-2v5Z",
  "M8 16V7h4v3h3v5h10v-5h3V7h4v9Z",
  "M12 14v-4h4V7h3v3h3V6h4v7Z",
];

/** The same agent keeps its avatar across filtering, reordering and approval requests. */
export function AgentAvatar({ id, small = false }: { id: string; small?: boolean }) {
  const i = Array.from(id).reduce((n, ch) => (n * 31 + ch.charCodeAt(0)) % palette.length, 0),
    c = palette[i] ?? palette[0],
    dark = "#202841";
  return (
    <svg
      className={small ? "size-7 shrink-0 rounded-lg" : "size-11 shrink-0 rounded-xl"}
      aria-hidden
      viewBox="0 0 40 40"
      shapeRendering="crispEdges"
      style={{ background: "color-mix(in srgb," + c + " 13%,var(--color-surface))" }}
    >
      <g fill={c} transform="translate(0 1)">
        <path d={antennas[i % 3]} />
        <path d="M11 12h18v3h3v13h-3v3H11v-3H8V15h3Z" />
        <path opacity=".24" fill="black" d="M8 25h24v3h-3v3H11v-3H8Z" />
        <path fill={i % 2 ? dark : c} d="M5 18h3v8H5zm27 0h3v8h-3z" />
        <rect x="11" y="16" width="18" height="10" fill={i % 3 === 1 ? "white" : dark} />
        <path
          fill={i % 3 === 1 ? dark : "white"}
          d={i % 3 === 2 ? "M14 20h5v3h-5zm8 0h5v3h-5z" : "M15 18h3v5h-3zm7 0h3v5h-3z"}
        />
        <path fill="white" opacity=".6" d="M12 13h7v2h-7Z" />
      </g>
    </svg>
  );
}
