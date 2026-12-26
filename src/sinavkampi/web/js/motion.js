const calm = matchMedia("(prefers-reduced-motion: reduce)");
const EASE = "cubic-bezier(0.65, 0, 0.35, 1)";

export const isCalm = () => calm.matches;

// Every scripted movement goes through here, so the reduced-motion setting turns all of it off.
export async function play(node, frames, options = {}) {
  // A hidden page does not run animations; nothing may wait at its starting point there.
  if (calm.matches || !node.isConnected || document.visibilityState !== "visible") return;
  const animation = node.animate(frames, { duration: 700, easing: EASE, fill: "backwards", ...options });
  await animation.finished.catch(() => {});
}

/** Moves an element from where it was (`from`, a rectangle) to where it is now. */
export function glide(node, from) {
  const to = node.getBoundingClientRect();
  if (!from?.width || !to.width) return Promise.resolve();
  const move = `translate(${from.left - to.left}px, ${from.top - to.top}px)`;
  const size = `scale(${from.width / to.width}, ${from.height / to.height})`;
  return play(node, [
    { transformOrigin: "top left", transform: `${move} ${size}` },
    { transformOrigin: "top left", transform: "none" },
  ]);
}

/** A strip of highlighter travels from one place on the screen to another. */
export async function fly(from, to, delay = 0) {
  if (calm.matches || !from.width || !to.width || document.visibilityState !== "visible") return;
  const strip = document.createElement("div");
  strip.className = "flyer";
  document.body.append(strip);
  const box = (r) => ({ left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px` });
  const animation = strip.animate(
    [
      { ...box(from), opacity: 1 },
      { ...box(to), opacity: 0.85, offset: 0.82 },
      { ...box(to), opacity: 0 },
    ],
    { duration: 900, delay, easing: EASE, fill: "both" },
  );
  await animation.finished.catch(() => {});
  strip.remove();
}
