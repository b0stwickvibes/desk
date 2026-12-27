// Small shared pieces for the page. Text from the data file goes in as text, never as markup.
export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === 'class') node.className = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  node.append(...kids.filter((k) => k != null && k !== false));
  return node;
}

export const tone = (n) => (n > 0 ? 'win' : n < 0 ? 'loss' : 'flat');

/** A definition list from [label, value] pairs. */
export const facts = (rows, cls = 'facts') => el('dl', { class: cls }, ...rows.flatMap(([k, v]) => [el('dt', {}, k), el('dd', {}, v)]));
