// All artwork uses the same stepped grid. Decorative only, with text labels in the UI.
const ink = "#220e30";
function Owl() {
  return (
    <g>
      <path fill={ink} d="M2 0h4v2h8V0h4v6h1v7h1v4h-4v2h-2v1h-2v-2H8v2H6v-1H4v-2H0v-4h1V6h1z" />
      <path fill="#a268e6" d="M3 1h2v2h10V1h2v5h1v7h1v3h-3v-3h-1v4H5v-4H4v3H1v-3h1V6h1z" />
      <path fill="#dcb0ff" d="M3 1h2v2h10V1h2v4h-2v3H5V5H3zM2 12h2v2H2z" />
      <path fill="#fff4db" d="M5 10h10v6h-2v1H7v-1H5z" />
      {[3, 11].map((x) => (
        <g key={x} transform={`translate(${x} 5)`}>
          <path fill={ink} d="M1 0h5v1h1v2h1v2H7v2H6v1H1V7H0V6h-1V2h1V1h1z" />
          <path fill="#ffce45" d="M1 1h5v1h1v4H6v1H1V6H0V2h1z" />
          <path fill={ink} d="M2 2h3v1h1v3H5V5H4V4H3v1H2v1H1V3h1z" />
          <path fill="white" d="M1 1h2v1H1z" />
        </g>
      ))}
      <path fill="#ff9438" d="M9 12h2v2H9zM5 17h2v2H5zM13 17h2v2h-2z" />
    </g>
  );
}
export function Mascot() {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 20" width="42" height="42" shapeRendering="crispEdges">
      <Owl />
    </svg>
  );
}
function Spark({ x, y, size = 1 }: { x: number; y: number; size?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path fill="#fff584" d="M2 0h2v2h2v2H4v2H2V4H0V2h2z" />
      <path fill="#fffdf1" d="M2 2h2v2H2z" />
    </g>
  );
}
function Trophy() {
  return (
    <>
      <Spark x={3} y={10} />
      <Spark x={10} y={2} size={0.6} />
      <Spark x={42} y={8} size={0.65} />
      <g transform="translate(15 0)">
        <Owl />
      </g>
      <g stroke={ink} strokeWidth="2" strokeLinejoin="miter">
        <path
          fill="#ffb12f"
          d="M10 20H5v2H3v6h2v3h3v2h8v-4h-6v-2H8v-3h4zm30 0h5v2h2v6h-2v3h-3v2h-8v-4h6v-2h2v-3h-4z"
        />
        <path
          fill="#ffca36"
          d="M11 16h28v6h-2v6h-2v3h-3v2h-4v5h6v4H16v-4h6v-5h-4v-2h-3v-3h-2v-6h-2z"
        />
        <path fill="#9a4654" d="M14 42h22v4H14z" />
      </g>
      <path fill="#fff296" d="M12 17h25v2H12zM15 21h3v7h-2v-2h-1zM17 39h10v2H17z" />
      <path fill="#ed8120" d="M33 21h3v7h-2v2h-3v2h-5v4h-3v-6h6v-2h3v-3h1z" />
      <path fill="#83391c" d="M24 21h3v7h2v2h-8v-2h3v-4h-2v-2h2z" />
      <path fill="#ffad78" d="M16 43h15v1H16z" />
      <Spark x={4} y={35} size={0.8} />
      <Spark x={40} y={34} />
    </>
  );
}
function Rocket() {
  return (
    <>
      <Spark x={6} y={9} />
      <Spark x={22} y={2} size={0.6} />
      <Spark x={41} y={29} />
      <path fill="#ff923b" d="M1 45h5v-6h3v-5h5v-6h8v8h-5v4h-5v4H8v3H1z" />
      <path fill="#ffef74" d="M5 44h4v-5h4v-5h4v-4h4v4h-3v4h-4v3h-4v3z" />
      <g stroke={ink} strokeWidth="2">
        <path fill="#ff5575" d="M8 25v-5h3v-3h4v-2h9v11H13v-1zm16 1h10v9h-3v4h-4v2h-4v-7z" />
        <path fill="#b095d9" d="M13 27h14v8H18v-3h-5z" />
        <path
          fill="#fff7ed"
          d="M13 25v-3h4v-4h4v-4h4v-4h5V7h5V5h10v9h-2v5h-3v5h-4v4h-5v3h-5v3h-4z"
        />
      </g>
      <path fill="#ff526a" d="M32 8h4V6h8v8h-2v4h-2v-3h-3v-3h-3v-2h-2z" />
      <path fill="#d9c5ee" d="M22 31h4v-2h4v-3h5v-3h4v-3h2v3h-2v2h-4v3h-4v2h-5v3h-3z" />
      <path fill={ink} d="M26 14h6v2h2v6h-2v2h-6v-2h-2v-6h2z" />
      <path fill="#66bdef" d="M27 16h4v1h1v4h-1v1h-4v-1h-1v-4h1z" />
      <path fill="white" d="M27 16h3v2h-3z" />
      <path fill={ink} d="M11 34h3v-5h4v-4h7v5h-4v4h-5v3h-5z" />
      <path fill="#ff6081" d="M14 34h2v-4h3v-3h4v2h-3v3h-4v2z" />
      <path fill="#ffffff" d="M26 48v-3h4v-4h6v-3h6v2h5v4h3v4z" />
    </>
  );
}
function Books() {
  return (
    <g transform="translate(4 4)">
      {["#ffbb39", "#ff637c", "#8870ee"].map((color, i) => (
        <g key={color} transform={`translate(${i === 1 ? 0 : 4} ${26 - 12 * i})`}>
          <path fill={color} stroke={ink} strokeWidth="2" d="M1 6h4V3h5V1h24v10h-5v3h-5v2H1z" />
          <path fill="#fff4ce" d="M8 9h16V7h5V5h4v5h-5v2h-5v2H8z" />
          <path fill={ink} d="M2 6h22v2H2z" />
          <path fill="#fff7dd" d="M3 9h2v5H3z" />
        </g>
      ))}
    </g>
  );
}
function LibraryOwl() {
  return (
    <>
      <Spark x={1} y={16} />
      <Spark x={41} y={4} size={1.2} />
      <Spark x={5} y={4} size={0.6} />
      <g transform="translate(10 1) scale(1.5)">
        <Owl />
      </g>
      <g transform="translate(6 21) scale(.62)">
        <Books />
      </g>
      <Spark x={39} y={33} />
    </>
  );
}

// A different silhouette for each slot, so color is never the only cue.
export function Player({ slot }: { slot: number }) {
  return (
    <svg className="player" viewBox="0 0 32 30" aria-hidden="true" shapeRendering="crispEdges">
      <path fill={ink} opacity=".16" d="M5 26h22v2H5z" />
      {slot === 0 ? (
        <g transform="translate(3 2) scale(1.3)">
          <Owl />
        </g>
      ) : (
        <>
          {slot === 1 ? (
            <>
              <path
                fill={ink}
                d="M6 4h5v3h10V4h5v3h-2v3h3v3h2v9h-3v3h-6v-3h-8v3H6v-3H3v-9h2v-3h3V7H6z"
              />
              <path fill="#ff815b" d="M10 9h12v3h3v3h2v5H5v-5h2v-3h3z" />
              <path fill="#ffe276" d="M10 10h11v2H10zM7 13h3v2H7z" />
              <path fill="#fff0d5" d="M7 15h18v4H7z" />
            </>
          ) : (
            <>
              <path fill={ink} d="M3 2h4v2h3v3h12V4h3V2h4v19h-3v3h-5v2H11v-2H6v-3H3z" />
              <path fill="#fff5e9" d="M5 5h2v2h2v2h14V7h2V5h2v15h-3v2H8v-2H5z" />
              <path fill="#ff99b9" d="M6 8h2v2H6zM24 8h2v2h-2zM6 17h4v2H6zM22 17h4v2h-4z" />
              <path fill="#ff5d87" d="M11 22h10v2H11z" />
            </>
          )}
          <path fill={ink} d="M10 13h3v4h-3zM19 13h3v4h-3zM14 17h4v2h-4z" />
        </>
      )}
      <Spark x={0} y={7} size={0.7} />
      <Spark x={26} y={21} size={0.8} />
    </svg>
  );
}
const pictures = {
  library: LibraryOwl,
  trophy: Trophy,
  rocket: Rocket,
  books: Books,
  stars: () => (
    <>
      <path fill={ink} d="M17 3h9v9h4v5h9v9h-9v5h-4v9h-9v-9h-4v-5H4v-9h9v-5h4z" />
      <path fill="#ffcf36" d="M19 5h5v9h4v5h9v5h-9v5h-4v9h-5v-9h-4v-5H6v-5h9v-5h4z" />
      <path fill="#fff799" d="M19 9h3v12H11v-2h6v-4h2z" />
      <Spark x={36} y={4} />
      <Spark x={34} y={32} size={1.7} />
    </>
  ),
};
export function Picture({ kind }: { kind: keyof typeof pictures }) {
  const Art = pictures[kind];
  return (
    <svg className="week-art" viewBox="0 0 50 48" aria-hidden="true" shapeRendering="crispEdges">
      <Art />
    </svg>
  );
}

// Props and expressions share the header owl's 20-pixel sprite.
export function Scout({
  pose,
}: {
  pose: "search" | "read" | "lost" | "error" | "calendar" | "teach";
}) {
  return (
    <svg
      className={"week-art scout scout-" + pose}
      viewBox="0 0 36 34"
      width="64"
      height="60"
      shapeRendering="crispEdges"
      aria-hidden="true"
    >
      <Spark x={0} y={11} size={0.65} />
      <Spark x={30} y={24} size={0.6} />
      <g transform="translate(8 7)">
        <Owl />
      </g>
      {pose === "search" && (
        <g stroke={ink} strokeWidth="1.5">
          <path fill="#ffbd43" d="M27 18h3v2h2v2h2v4h-4v-2h-2v-2h-2z" />
          <path fill="#8bebff" fillOpacity=".72" d="M21 10h7v2h2v7h-2v2h-7v-2h-2v-7h2z" />
          <path stroke="white" d="M22 16v-3h3" />
        </g>
      )}
      {pose === "lost" && (
        <path
          fill="#ffdb59"
          stroke={ink}
          strokeWidth=".7"
          d="M26 0h8v2h2v5h-2v2h-3v3h-3V7h3V5h2V3h-5v2h-3V2h1zm2 13h3v3h-3z"
        />
      )}
      {pose === "error" && (
        <>
          <Spark x={14} y={0} />
          <Spark x={28} y={3} size={0.75} />
          {[10, 18].map((x) => (
            <path
              key={x}
              transform={"translate(" + x + " 12)"}
              fill={ink}
              d="M1 1h2v2h2V1h2v2H5v2h2v2H5V5H3v2H1V5h2V3H1z"
            />
          ))}
        </>
      )}
      {pose === "calendar" && (
        <g stroke={ink}>
          <path fill="#ffefce" d="M13 20h17v12H13z" />
          <path fill="#ff7295" d="M13 19h17v5H13z" />
          <path strokeWidth="2" d="M17 17v4m9-4v4m-10 7h3m5 0h3" />
          <path fill="none" d="M22 24l-2 4h3l-2 5" />
        </g>
      )}
      {pose === "teach" && (
        <>
          <path fill={ink} d="M3 5L18 0l15 5-6 2v4l-9-2-9 2V7z" />
          <path stroke="#ffd05c" strokeWidth="2" d="M30 5v9m-2 0h4" />
          <path fill="none" stroke={ink} d="M10 12h7v6h-7zM19 12h7v6h-7zM17 14h2" />
        </>
      )}
      {(pose === "read" || pose === "teach") && (
        <g stroke={ink}>
          <path fill="#fa7192" d="M5 21h10l3 2 3-2h10v10h-9l-4 2-4-2H5z" />
          <path fill="#fff1ce" d="M7 19h7l4 2 4-2h7v10h-7l-4 2-4-2H7z" />
          <path d="M18 21v10m-9-8h6m-6 3h5m7-3h6m-5 3h5" stroke="#ae7187" />
          <path className="turn-page" fill="#fffdfa" d="M18 21l8-4v10l-8 4z" />
        </g>
      )}
    </svg>
  );
}
