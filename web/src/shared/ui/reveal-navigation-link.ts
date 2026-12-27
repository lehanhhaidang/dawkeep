/** Keep a directly opened subpage visible without scrolling the document. */
export function revealNavigationLink(link: HTMLAnchorElement | null) {
  const strip = link?.closest<HTMLElement>("[data-navigation-strip]");
  if (!link || !strip || strip.scrollWidth <= strip.clientWidth) return;
  const { left, right } = link.getBoundingClientRect();
  const bounds = strip.getBoundingClientRect();
  if (left < bounds.left) strip.scrollLeft += left - bounds.left;
  else if (right > bounds.right) strip.scrollLeft += right - bounds.right;
}
