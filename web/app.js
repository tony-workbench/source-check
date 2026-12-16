// Source Check, replayed from one recorded real run (data/run.json): another model's real answer went to the
// Source Check agent over Fetch.ai, and every claim, quote and reason below is what came back. The numbers come
// from data/proof.json. The pictures (img/) are generated icons.
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let RUN, PROOF, STEP, CLAIMS, at = 0, timers = [];

// which picture stands for a source page
function icon(url, page) {
  if (/\.pdf$|downloadpdffile/i.test(url || "")) return /dailymed|fda/i.test(url) ? "label" : "pdf";
  if (/wikipedia/.test(url || "")) return "book";
  if (/\.gov|nhs\.uk/.test(url || "")) return "gov";
  return "chip";
}
const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
const short = (reason) => reason.replace(/^the quote does not say this \((\w+)\):.*/, "the quote says something else")
  .replace("no sentence on the sources states this", "no sentence on the page says this")
  .replace("the proposed quote is not on the page", "that quote is not on the page");

// the answer with each claim's own words wrapped, numbered in order
function marked(answer) {
  let html = "", pos = 0;
  const spans = CLAIMS.map((c, i) => ({ i, at: c.span ? answer.indexOf(c.span, 0) : -1, c }))
    .filter((s) => s.at >= 0).sort((a, b) => a.at - b.at);
  for (const s of spans) {
    if (s.at < pos) continue;            // overlapping words are shown once, under the first claim
    html += gap(answer.slice(pos, s.at));
    html += `<span class="c" data-i="${s.i}">${esc(s.c.span)}<sup>${s.i + 1}</sup></span>`;
    pos = s.at + s.c.span.length;
  }
  return html + gap(answer.slice(pos));
}

// text no claim covers: it is not in the clean answer, so it fades once checking starts
function gap(text) {
  return /[A-Za-z]{3}/.test(text) ? `<span class="u">${esc(text)}</span>` : esc(text);
}

function cleanHtml() {
  // each kept claim carries the same number as its card on the right
  const parts = CLAIMS.map((c, i) => [c, i]).filter(([c]) => c.kept).map(([c, i]) => {
    const text = c.span && !CLAIMS.some((d) => !d.kept && d.span === c.span) ? c.span : c.claim;
    const t = text.replace(/[,;\s]+$/, "");
    return `${esc(/[.!?]$/.test(t) ? t : t + ".")}<span class="n">${i + 1}</span>`;
  });
  return parts.join(" ");
}

function card(c, i) {
  // in the clean answer, kept claims backed by the same quote share one card ("2, 4")
  const same = (d) => d.kept && c.kept && d.quote === c.quote;
  const first = CLAIMS.findIndex(same);
  const more = CLAIMS.map((d, j) => j).filter((j) => j > i && same(CLAIMS[j]));
  const extra = first === i && more.length ? more.map((j) => `<span class="num more">${j + 1}</span>`).join("") : "";
  const dup = first !== i && first >= 0 ? " dup" : "";
  const where = c.kept ? `${host(c.url)}${c.page ? ` · page ${c.page}` : ""}${c.header_shown ? ` · header “${c.header_shown}”` : ""}` : short(c.reason);
  const text = c.kept ? `“${c.quote}”` : c.claim;
  return `<div class="chk ${c.kept ? "kept" : "dropped"}${dup}" data-i="${i}">` +
    `<img class="ic" src="img/${icon(c.url || (STEP.sources || [])[0])}.jpg" alt="">` +
    `<div><div class="q"><span class="num">${i + 1}</span>${extra}${esc(text)}</div><div class="src">${esc(where)}</div></div></div>`;
}

function render(step, upto) {
  at = step;
  const st = $("stage");
  st.dataset.step = step;
  st.classList.toggle("after", step === 3);
  st.classList.toggle("fake", step === 4);
  const shown = step >= 2 ? (upto ?? CLAIMS.length) : 0;
  document.querySelectorAll(".answer .c").forEach((el) => {
    const i = Number(el.dataset.i);
    el.className = "c" + (i < shown ? (CLAIMS[i].kept ? " kept" : " dropped") : "");
  });
  document.querySelectorAll(".chk").forEach((el) => el.classList.toggle("in", Number(el.dataset.i) < shown));
  $("tag").textContent = step === 3 ? "checked" : "its answer";

  const P = PROOF.real, n = (v) => esc(Number(v) || 0);
  const kept = CLAIMS.filter((c) => c.kept).length;
  const receipt = {
    1: `A real answer from ${esc(STEP.from_model.split("/").pop())} <i><span class="sep">· </span>sent to Source Check over Fetch.ai</i>`,
    2: `Removed ${n(P.removed_pct)}% of unsupported claims <i><span class="sep">· </span>kept ${n(P.kept_pct)}% of supported ones, ${n(P.answers)} real answers</i>`,
    3: `${n(kept)} claims kept, each with its sentence <i><span class="sep">· </span>${n(PROOF.blind_lowest_pct)}%+ right on every kind of unseen case</i>`,
    4: `A claim with no quote on the page is always removed <i><span class="sep">· </span>${n(PROOF.attacks_blocked)} of ${n(PROOF.attacks)} attacks blocked</i>`,
  }[step];
  $("receipt").innerHTML = receipt && (step !== 2 || shown >= CLAIMS.length) ? `<span class="badge${step === 4 ? " bad" : ""}">${receipt}</span>` : "";
  document.querySelectorAll(".rail button").forEach((b) => b.setAttribute("aria-current", Number(b.dataset.step) === step));
  const on = document.querySelector('.rail [aria-current="true"]');
  if (on) on.parentElement.scrollLeft = on.offsetLeft - 16;   // on a phone the row scrolls
}

function autoplay() {
  timers.forEach(clearTimeout);
  render(1);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return render(2);
  const gap = Math.min(520, 3000 / CLAIMS.length);
  timers = CLAIMS.map((_, i) => setTimeout(() => render(2, i + 1), 600 + i * gap));
  timers.push(setTimeout(() => render(3), 600 + CLAIMS.length * gap + 1600));
}

function fill() {
  STEP = RUN.steps.find((s) => s.id === "check");
  CLAIMS = STEP.reply.data.claims;
  $("who").textContent = STEP.from_model.split("/").pop();
  $("question").textContent = STEP.question;
  $("answer").innerHTML = marked(STEP.answer);
  $("clean").innerHTML = cleanHtml();
  $("checks").innerHTML = CLAIMS.map(card).join("");
  $("checks").classList.toggle("many", CLAIMS.length > 6);
  $("addr").textContent = RUN.checker;
  $("run-steps").innerHTML = RUN.steps.map((s) => s.kind === "CheckRequest"
    ? `<li><b>CheckRequest</b> ← ${esc(s.answer)}<br>${esc(s.reply.data.clean_answer)}</li>`
    : `<li><b>Chat</b> ← “${esc(s.says)}”<br>${esc(s.reply)}</li>`).join("");
}

document.querySelectorAll(".rail button").forEach((b) => b.onclick = () => {
  timers.forEach(clearTimeout);
  render(Number(b.dataset.step));
});
document.addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") { timers.forEach(clearTimeout); render(Math.min(4, at + 1)); }
  if (e.key === "ArrowLeft") { timers.forEach(clearTimeout); render(Math.max(1, at - 1)); }
});

Promise.all(["data/run.json", "data/proof.json"].map((u) => fetch(u).then((r) => r.json())))
  .then(([run, proof]) => {
    RUN = run; PROOF = proof;
    fill();
    const want = parseInt(new URLSearchParams(location.search).get("step"));
    want ? render(want) : autoplay();
  })
  .catch(() => { document.querySelector(".headline").textContent = "Could not load the recorded run."; });
