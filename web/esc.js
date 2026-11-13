// Escape text for HTML: data names (facility, utility, intake) go through this before innerHTML or a
// Leaflet tooltip.
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]);
