// Our own line icons (24x24 paths), built as SVG elements (never from markup).
const ICONS = {
  plus: ["M12 5v14", "M5 12h14"],
  edit: ["M4 20h4l10-10-4-4L4 16z", "M14 6l4 4"],
  trash: ["M4 7h16", "M9 7V4h6v3", "M6 7l1 13h10l1-13"],
  folder: ["M3 6h6l2 2h10v11H3z"],
  search: ["M11 4a7 7 0 1 1 0 14a7 7 0 1 1 0-14", "M20 20l-4-4"],
  star: ["M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"],
  stadium: ["M3 18c3-6 15-6 18 0", "M6 18V10", "M18 18V10", "M12 18v-9", "M3 21h18"],
  shirt: ["M8 4l-5 3 2 4 3-1v10h8V10l3 1 2-4-5-3c-1 2-2 3-4 3S9 6 8 4z"],
  pad: ["M6 8h12a4 4 0 0 1 4 4v1a4 4 0 0 1-7 2.6L14 15h-4l-1 .6A4 4 0 0 1 2 13v-1a4 4 0 0 1 4-4z", "M7 11v3", "M5.5 12.5h3"],
  speaker: ["M4 9h4l5-4v14l-5-4H4z", "M16 9a4 4 0 0 1 0 6", "M18.5 6.5a8 8 0 0 1 0 11"],
  image: ["M3 5h18v14H3z", "M3 16l5-5 4 4 3-3 6 6", "M15.5 8.5a1 1 0 1 0 0 .1"],
  check: ["M5 12l5 5 9-10"],
  x: ["M6 6l12 12", "M18 6L6 18"],
  bolt: ["M13 3L5 14h6l-1 7 8-11h-6z"],
  sort: ["M7 4v16", "M4 7l3-3 3 3", "M17 20V4", "M14 17l3 3 3-3"],
  up: ["M12 19V5", "M6 11l6-6 6 6"],
  down: ["M12 5v14", "M6 13l6 6 6-6"],
  zip: ["M5 3h10l4 4v14H5z", "M11 5v2", "M11 9v2", "M11 13v3"],
  brush: ["M14 4l6 6-8 8-6-6z", "M6 12l-3 7 7-3"],
  palette: ["M12 3a9 9 0 1 0 0 18c1.5 0 2-1 2-2s-1-2 0-3h3a4 4 0 0 0 4-4c0-5-4-9-9-9z", "M7.5 11a.5.5 0 1 0 0 .1", "M10 7a.5.5 0 1 0 0 .1", "M15 7.5a.5.5 0 1 0 0 .1"],
  power: ["M12 3v9", "M6.3 6.3a8 8 0 1 0 11.4 0"],
  warn: ["M12 3l10 18H2z", "M12 10v5", "M12 18v.1"],
  okc: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18", "M8 12l3 3 5-6"],
  grip: ["M8 6h.01", "M8 12h.01", "M8 18h.01", "M16 6h.01", "M16 12h.01", "M16 18h.01"],
  play: ["M7 4l13 8-13 8z"],
  undo: ["M9 14L4 9l5-5", "M4 9h10a6 6 0 0 1 0 12h-3"],
  link: ["M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1", "M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"],
  log: ["M4 6h16", "M4 12h16", "M4 18h10"],
  refresh: ["M20 11a8 8 0 1 0-2.3 5.7", "M20 4v7h-7"],
  layers: ["M12 3l9 5-9 5-9-5z", "M3 13l9 5 9-5", "M3 17.5l9 5 9-5"],
  box: ["M12 3l8 4.5v9L12 21l-8-4.5v-9z", "M12 12l8-4.5", "M12 12v9", "M12 12L4 7.5"],
  download: ["M12 4v11", "M7 10l5 5 5-5", "M4 19h16"],
  settings: ["M12 15.5a3.5 3.5 0 1 0 0-7a3.5 3.5 0 1 0 0 7z", "M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1-2 2-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5v.2h-2.8v-.2a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1-2-2 .1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H4.9v-2.8h.2a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1 2-2 .1.1a1.6 1.6 0 0 0 1.8.3 1.6 1.6 0 0 0 1-1.5v-.2h2.8v.2a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1 2 2-.1.1a1.6 1.6 0 0 0-.3 1.8 1.6 1.6 0 0 0 1.5 1h.2v2.8h-.2a1.6 1.6 0 0 0-1.5 1z"],
  more: ["M5 12h.01", "M12 12h.01", "M19 12h.01"],
  shield: ["M12 3l8 3.2v5.3c0 4.6-3.4 8.2-8 9.5-4.6-1.3-8-4.9-8-9.5V6.2z", "M8.8 12l2.2 2.2 4.4-4.4"],
  info: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18", "M12 11v5", "M12 8h.01"],
  panel: ["M3 5h18v14H3z", "M15 5v14"],
  external: ["M14 5h5v5", "M10 14L19 5", "M19 14v5H5V5h5"],
  chevronDown: ["M6 9l6 6 6-6"],
  left: ["M15 6l-6 6 6 6"],
  right: ["M9 6l6 6-6 6"],
  sliders: ["M4 7h10", "M18 7h2", "M14 5v4", "M4 17h4", "M12 17h8", "M8 15v4"],
  wrench: ["M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17l3 3 5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-2.5z"],
  wifiOff: ["M2 2l20 20", "M16.7 11.1a7 7 0 0 1 1.7 1.3", "M5.6 12.4a10.5 10.5 0 0 1 5-2.8", "M10.7 5.1A14 14 0 0 1 21 9", "M3 9a14 14 0 0 1 3.7-2.4", "M8.5 16a5 5 0 0 1 5.9-.5", "M12 20h.01"],
  users: ["M16 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 4 18.5V20", "M10 11a3.5 3.5 0 1 0 0-7a3.5 3.5 0 1 0 0 7z", "M20 20v-1.5a3.5 3.5 0 0 0-2.5-3.35", "M15.5 4.2a3.5 3.5 0 0 1 0 6.6"],
  copy: ["M9 9h10v11H9z", "M5 15H4V4h11v1"],
  upload: ["M12 15V4", "M7 9l5-5 5 5", "M4 19h16"],
  cube: ["M12 3l8 4.5v9L12 21l-8-4.5v-9z", "M12 12l8-4.5", "M12 12v9", "M12 12L4 7.5"],
  compass: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18", "M15.5 8.5l-2 5-5 2 2-5z"],
};

function icon(name, cls) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "icon" + (cls ? " " + cls : ""));
  svg.setAttribute("aria-hidden", "true");
  if (name === "more") {
    for (const cx of [5, 12, 19]) {
      const c = document.createElementNS(ns, "circle");
      c.setAttribute("cx", String(cx));
      c.setAttribute("cy", "12");
      c.setAttribute("r", "2");
      c.setAttribute("fill", "currentColor");
      c.setAttribute("stroke", "none");
      svg.appendChild(c);
    }
    return svg;
  }
  for (const d of ICONS[name] || []) {
    const p = document.createElementNS(ns, "path");
    p.setAttribute("d", d);
    svg.appendChild(p);
  }
  return svg;
}
