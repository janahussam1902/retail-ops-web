import { emptyRow, el, skeletonRows } from "./ui.js";

const PAGE = 50;

// a table filled from rows already loaded, shown a page at a time
export function createTable({ name, columns, rowHtml, empty }) {
  const body = el(`${name}Body`);
  const more = el(`${name}More`);
  const count = el(`${name}Count`);
  let rows = [];
  let shown = PAGE;

  function render() {
    const page = rows.slice(0, shown);
    body.innerHTML = page.length ? page.map(rowHtml).join("") : emptyRow(columns, ...empty);
    more.hidden = rows.length <= shown;
    count.textContent = rows.length;
  }

  more.addEventListener("click", () => {
    shown += PAGE;
    render();
  });

  return {
    loading() {
      shown = PAGE;
      count.textContent = "";
      more.hidden = true;
      body.innerHTML = skeletonRows(columns);
    },
    show(next) {
      rows = next;
      render();
    },
  };
}
