import { amountHtml } from "./money.js";
import { paymentText } from "./sale.js";
import { bi, esc } from "./text.js";
import { emptyRow, shortEmail, skeletonRows, timeLabel, whileBusy } from "./ui.js";

const PAGE = 50;
const COLUMNS = 5;

// newest first. A refresh that does not reach the rows on screen replaces them
export function mergeNewest(rows, newest) {
  const known = new Set(rows.map((row) => row.id));
  if (!newest.some((row) => known.has(row.id))) {
    return newest;
  }
  const fresh = new Map(newest.map((row) => [row.id, row]));
  const added = newest.filter((row) => !known.has(row.id));
  return [...added, ...rows.map((row) => fresh.get(row.id) ?? row)];
}

function rowHtml(sale) {
  const badge = sale.voided_at ? `<span class="badge danger">${bi("ملغية", "Voided")}</span>` : "";
  return `<tr>
    <td class="tight"><button class="link mono" type="button" data-sale="${sale.id}">${esc(sale.reference)}</button> ${badge}</td>
    <td class="mono tight">${esc(timeLabel(sale.created_at))}</td>
    <td>${esc(shortEmail(sale.cashier_email))}</td>
    <td>${esc(paymentText(sale))}</td>
    <td class="num">${amountHtml(sale.total_minor)}</td>
  </tr>`;
}

export function createSalesList({ api, body, more, onOpen, onError }) {
  let filters = {};
  let rows = [];
  let turn = 0;

  function render(lastPage) {
    if (lastPage !== undefined) {
      more.hidden = lastPage;
    }
    body.innerHTML = rows.length
      ? rows.map(rowHtml).join("")
      : emptyRow(COLUMNS, "مفيش مبيعات.", "No sales.");
  }

  async function read(extra) {
    const asked = turn;
    const page = await api.sales({ ...filters, limit: PAGE, ...extra });
    return asked === turn ? page : null;
  }

  more.addEventListener("click", () =>
    whileBusy(more, async () => {
      body.insertAdjacentHTML("beforeend", skeletonRows(COLUMNS, 3));
      try {
        const page = await read({ beforeId: rows.at(-1).id });
        if (page) {
          rows = [...rows, ...page];
          render(page.length < PAGE);
        }
      } catch (error) {
        render();
        onError(error);
      }
    }),
  );

  body.addEventListener("click", (event) => {
    const button = event.target.closest("[data-sale]");
    if (button) {
      onOpen(Number(button.dataset.sale));
    }
  });

  return {
    async load(next) {
      turn += 1;
      filters = next;
      rows = [];
      more.hidden = true;
      body.innerHTML = skeletonRows(COLUMNS);
      const page = await read();
      if (page) {
        rows = page;
        render(page.length < PAGE);
      }
    },
    async refresh(next = filters) {
      filters = next;
      const newest = await read();
      if (newest) {
        const merged = mergeNewest(rows, newest);
        const replaced = merged === newest;
        rows = merged;
        render(replaced ? newest.length < PAGE : undefined);
      }
    },
    clear() {
      turn += 1;
      rows = [];
      body.innerHTML = "";
      more.hidden = true;
    },
  };
}
