/** Create a text-only DOM element with optional children. */
export function element(tag, className, text, children = []) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  node.append(...children);
  return node;
}


/** Avoid constructing large hidden histories and JSON trees on each service update. */
export function fillOnOpen(details, render, expanded) {
  function fill() {
    if (details.open && details.childElementCount === 1) details.append(render());
  }
  details.addEventListener("toggle", fill);
  const summary = details.firstElementChild;
  if (expanded?.has(summary.dataset.monitorKey ?? summary.textContent)) {
    details.open = true;
    fill();
  }
}
