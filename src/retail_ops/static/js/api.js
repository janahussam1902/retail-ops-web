export class HttpError extends Error {
  constructor(status, payload, timedOut = false) {
    super(`http ${status}`);
    this.name = "HttpError";
    this.status = status;
    this.payload = payload;
    this.timedOut = timedOut;
  }
}

function readJson(text) {
  if (!text) {
    return null;
  }
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function query(path, values) {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(values)) {
    if (value !== null && value !== undefined && value !== "") {
      params.set(name, value);
    }
  }
  return `${path}?${params}`;
}

async function allPages(load, size = 1000) {
  const rows = [];
  for (;;) {
    const page = await load(size, rows.length);
    rows.push(...page);
    if (page.length < size) {
      return rows;
    }
  }
}

// the token stays in memory, so a script or the next person cannot read it from the browser
export function createApi() {
  let token = null;

  async function request(path, { method = "GET", body, form, text = false, timeout = 15000 } = {}) {
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    if (body) {
      headers["Content-Type"] = "application/json";
    }
    const signal = AbortSignal.timeout(timeout);
    let response;
    let content;
    try {
      response = await fetch(`/api/v1${path}`, {
        method,
        headers,
        body: form ?? (body && JSON.stringify(body)),
        signal,
        cache: "no-store",
      });
      content = await response.text();
    } catch {
      throw new HttpError(0, null, signal.aborted);
    }
    if (!response.ok) {
      throw new HttpError(response.status, readJson(content));
    }
    return text ? content : readJson(content);
  }

  const post = (path, body, options) => request(path, { method: "POST", body, ...options });

  return {
    async login(email, password) {
      token = null;
      const form = new URLSearchParams({ username: email, password });
      const answer = await request("/auth/token", { method: "POST", form });
      token = answer.access_token;
      return request("/auth/me");
    },
    forget() {
      token = null;
    },

    locations: () => request("/locations"),
    products: () => allPages((limit, offset) => request(query("/products", { limit, offset }))),
    productByBarcode: (barcode) => request(`/products/by-barcode/${encodeURIComponent(barcode)}`),
    stock: (locationId) =>
      allPages((limit, offset) =>
        request(query("/stock", { location_id: locationId, limit, offset })),
      ),

    devices: (locationId) => request(query("/pos/devices", { location_id: locationId })),
    currentShift: (locationId) => request(query("/pos/shifts/current", { location_id: locationId })),
    openShift: (body) => post("/pos/shifts", body),
    closeShift: (shiftId, countedMinor) =>
      post(`/pos/shifts/${shiftId}/close`, { closing_count_minor: countedMinor }),
    moveCash: (shiftId, body) => post(`/pos/shifts/${shiftId}/cash`, body),
    shifts: ({ locationId, since, status }) =>
      request(query("/pos/shifts", { location_id: locationId, since, status, limit: 500 })),

    createSale: (body) => post("/pos/sales", body, { timeout: 20000 }),
    sale: (saleId) => request(`/pos/sales/${saleId}`),
    sales: ({ locationId, shiftId, reference, clientReference, since, beforeId, limit = 50 }) =>
      request(
        query("/pos/sales", {
          location_id: locationId,
          shift_id: shiftId,
          reference,
          client_reference: clientReference,
          since,
          before_id: beforeId,
          limit,
        }),
      ),
    receipt: (saleId, reprint) =>
      request(query(`/pos/sales/${saleId}/receipt`, { reprint }), { text: true }),
    returns: (saleId) => request(`/pos/sales/${saleId}/returns`),
    returnGoods: (saleId, body) => post(`/pos/sales/${saleId}/returns`, body),
    voidSale: (saleId, body) => post(`/pos/sales/${saleId}/void`, body),

    dailyReport: (locationId) => request(query("/reports/sales/daily", { location_id: locationId })),
    transfers: ({ status, limit = 500 }) => request(query("/transfers", { status, limit })),
    dispatchTransfer: (transferId) => post(`/transfers/${transferId}/dispatch`),
    receiveTransfer: (transferId) => post(`/transfers/${transferId}/receive`),
  };
}

export function serverTime(value) {
  if (!value) {
    return null;
  }
  return new Date(/[zZ]|[+-]\d{2}:?\d{2}$/.test(value) ? value : `${value}Z`);
}
