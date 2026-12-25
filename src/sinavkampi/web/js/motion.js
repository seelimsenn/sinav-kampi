const calm = matchMedia("(prefers-reduced-motion: reduce)");

export const isCalm = () => calm.matches;

// Every scripted movement goes through here, so the reduced-motion setting turns all of it off.
export async function play(node, frames, options = {}) {
  if (calm.matches || !node.isConnected) return;
  const animation = node.animate(frames, {
    duration: 240,
    easing: "cubic-bezier(0.16, 1, 0.3, 1)",
    fill: "backwards",
    ...options,
  });
  await animation.finished.catch(() => {});
}
