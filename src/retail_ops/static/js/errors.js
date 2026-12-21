import { formatMinor } from "./money.js";

function payloadMessage(payload) {
  if (typeof payload?.message === "string") {
    return payload.message;
  }
  if (typeof payload?.detail === "string") {
    return payload.detail;
  }
  if (Array.isArray(payload?.detail)) {
    return payload.detail.map((item) => `${item.loc?.at(-1) ?? ""}: ${item.msg}`).join("; ");
  }
  return "";
}

// [message from the server, key, arabic, english]. The text is [title, body]
const KNOWN = [
  [
    /holds (\d+) units of product \d+, (\d+) are needed/,
    "insufficient_stock",
    (found) => ["الكمية غير متاحة في الفرع", `المتاح ${found[1]} والمطلوب ${found[2]}. قلل الكمية أو استلم مخزون للفرع.`],
    (found) => ["The branch does not hold that many", `Available ${found[1]}, needed ${found[2]}.`],
  ],
  [
    /payments cover (\d+) of (\d+)/,
    "underpaid",
    (found) => ["المبلغ المدفوع أقل من الإجمالي", `المدفوع ${formatMinor(found[1])} والمطلوب ${formatMinor(found[2])}.`],
    (found) => ["The payment is below the total", `Paid ${formatMinor(found[1])}, the sale needs ${formatMinor(found[2])}.`],
  ],
  [
    /card payment cannot exceed/,
    "price_changed",
    () => ["سعر صنف اتغير", "الإجمالي اتحدث. راجعه واسحب المبلغ الجديد."],
    () => ["A price changed", "The total was updated. Check it and charge the new amount."],
  ],
  [
    /has no price/,
    "no_price",
    () => ["الصنف مالوش سعر مسجل", "المدير يحدد سعر للصنف وبعدين كمل البيعة."],
    () => ["The item has no price", "A manager has to set its price first."],
  ],
  [
    /product .* is not active/,
    "inactive",
    () => ["الصنف موقوف", "الصنف ده موقوف عن البيع. شيله من السلة."],
    () => ["The item is not for sale", "It was switched off. Remove it from the cart."],
  ],
  [
    /was used for another/,
    "used_reference",
    () => ["الطلب الأول اتسجل بالفعل", "المحاولة الأولى وصلت بقيم مختلفة. راجعها قبل ما تسجل غيرها."],
    () => ["The first request was already saved", "The first try went through with other values. Check it before sending more."],
  ],
  [
    /shift \d+ is closed/,
    "shift_closed",
    () => ["الوردية مقفولة", "الوردية دي اتقفلت. افتح وردية جديدة وكمل."],
    () => ["The shift is closed", "Open a new shift to continue."],
  ],
  [
    /already open/,
    "shift_open",
    () => ["فيه وردية مفتوحة بالفعل", "الحساب ده عنده وردية مفتوحة على الفرع ده. حدّث الصفحة وكمل عليها."],
    () => ["A shift is already open", "This account has an open shift at this branch. Reload to continue on it."],
  ],
  [
    /another cashier/,
    "other_cashier",
    () => ["الوردية بتاعة كاشير تاني", "سجل دخول بالحساب اللي فتح الوردية."],
    () => ["The shift belongs to another cashier", "Sign in with the account that opened it."],
  ],
  [
    /no usable tax profile/,
    "no_tax",
    () => ["صنف مالوش بيانات ضريبة", "المدير يسجل ضريبة الصنف قبل بيعه."],
    () => ["An item has no tax profile", "A manager has to set its tax before it can be sold."],
  ],
  [
    /no active fiscal device|has no address/,
    "no_device",
    () => ["الفرع مش جاهز للإيصال الإلكتروني", "محتاج جهاز مفعّل وعنوان مسجل للفرع."],
    () => ["The branch is not set up for e-receipts", "It needs an active device and an address."],
  ],
  [
    /needs the buyer id/,
    "needs_buyer",
    () => ["البيعة محتاجة بيانات المشتري", "أي فاتورة 150,000 جنيه أو أكتر لازم ليها اسم المشتري ورقمه القومي، والشاشة دي ما بتاخدهمش. كلم المدير."],
    () => ["The sale needs the buyer's details", "A sale of EGP 150,000 or more needs the buyer's name and national id, which this screen does not take. Call a manager."],
  ],
  [
    /has no receipt document/,
    "no_receipt",
    () => ["مفيش إيصال للبيعة دي", "البيعة اتسجلت من غير جهاز إيصالات على الفرع."],
    () => ["This sale has no receipt", "It was made without a receipt device at the branch."],
  ],
  [
    /belongs to a closed shift/,
    "void_closed",
    () => ["الوردية اتقفلت", "البيعة دي ما ينفعش تتلغي، اعملها مرتجع."],
    () => ["The shift is closed", "This sale can be returned, not voided."],
  ],
  [
    /already voided|voided by someone else/,
    "voided",
    () => ["البيعة ملغية", "البيعة دي اتلغت قبل كده."],
    () => ["The sale is voided", "It was voided before."],
  ],
  [
    /already has a return/,
    "has_return",
    () => ["البيعة عليها مرتجع", "ما ينفعش تتلغي بعد المرتجع. رجّع باقي الأصناف بدل الإلغاء."],
    () => ["The sale has a return", "Return the remaining items instead of voiding it."],
  ],
  [
    /has (\d+) units left to return/,
    "return_units",
    (found) => ["الكمية أكبر من المتبقي", `المتبقي للإرجاع ${found[1]} بس.`],
    (found) => ["More than what is left", `Only ${found[1]} can be returned.`],
  ],
  [
    /at most (\d+) can go back to the card/,
    "card_refund",
    (found) => ["المبلغ أكبر من المدفوع بالبطاقة", `أقصى مبلغ يرجع على البطاقة ${formatMinor(found[1])}.`],
    (found) => ["More than was paid by card", `At most ${formatMinor(found[1])} can go back to the card.`],
  ],
  [
    /card refund cannot exceed/,
    "card_refund",
    () => ["المبلغ أكبر من المدفوع بالبطاقة", "راجع المبلغ اللي هيرجع على البطاقة."],
    () => ["More than was paid by card", "Check the amount going back to the card."],
  ],
];

const BY_STATUS = {
  401: [
    "unauthorized",
    ["الجلسة انتهت", "سجل الدخول تاني. السلة محفوظة."],
    ["The session ended", "Sign in again, the cart is kept."],
  ],
  403: [
    "forbidden",
    ["صلاحيتك ما تسمحش بالخطوة دي", "سجل دخول بحساب ليه الصلاحية أو الفرع ده."],
    ["Your account cannot do this", "Sign in with an account that has this role or branch."],
  ],
  404: [
    "not_found",
    ["مش موجود", "السجل ده مش موجود على السيرفر."],
    ["Not found", "The record is not on the server."],
  ],
  409: [
    "conflict",
    ["السيرفر رفض العملية", "مفيش حاجة اتغيرت. السبب مكتوب تحت."],
    ["The server refused it", "Nothing was changed. The reason is below."],
  ],
  422: [
    "invalid",
    ["البيانات ناقصة أو غير مقبولة", "راجع الحقول وجرّب تاني."],
    ["The request was rejected as invalid", "Check the fields and try again."],
  ],
  429: [
    "too_many",
    ["محاولات دخول كتير", "استنى 15 دقيقة وجرّب تاني."],
    ["Too many sign-in attempts", "Wait 15 minutes and try again."],
  ],
};

const NETWORK = [
  "network",
  ["الشبكة قطعت", "مش مؤكد إن الطلب اتسجل. جرّب تاني لما الاتصال يرجع."],
  ["The network dropped", "Whether the request was saved is unknown. Try again once the connection is back."],
];

const TIMEOUT = [
  "timeout",
  ["السيرفر اتأخر في الرد", "مش مؤكد إن الطلب اتسجل. استنى لحظة وجرّب تاني."],
  ["The server did not answer in time", "Whether the request was saved is unknown. Wait a moment and try again."],
];

const SERVER = [
  "server",
  ["خطأ في السيرفر", "مش مؤكد إن الطلب اتسجل. جرّب تاني، ولو اتكرر بلّغ الدعم."],
  ["Server error", "Whether the request was saved is unknown. Try again, and report it if it repeats."],
];

export function makeFailure(key, ar, en, detail = "") {
  return { key, titleAr: ar[0], bodyAr: ar[1], titleEn: en[0], bodyEn: en[1], detail };
}

export function describeFailure({ status, payload = null, timedOut = false }) {
  if (status === 0) {
    return makeFailure(...(timedOut ? TIMEOUT : NETWORK));
  }
  const message = payloadMessage(payload);
  for (const [pattern, key, ar, en] of KNOWN) {
    const found = pattern.exec(message);
    if (found) {
      return makeFailure(key, ar(found), en(found));
    }
  }
  const [key, ar, en] = BY_STATUS[status] ?? SERVER;
  const explained = ["unauthorized", "forbidden", "too_many"].includes(key);
  return makeFailure(key, ar, en, explained ? "" : message);
}

export function describeLoginFailure(error) {
  if (error.status === 401) {
    return makeFailure(
      "credentials",
      ["البريد أو كلمة المرور غلط", "راجعهم وجرّب تاني."],
      ["Wrong email or password", "Check them and try again."],
    );
  }
  return describeFailure(error);
}
