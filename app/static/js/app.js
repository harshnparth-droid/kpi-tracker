function initCountdown() {
  document.querySelectorAll("[data-countdown]").forEach((el) => {
    const deadline = new Date(el.dataset.deadline);
    const tick = () => {
      const total = Math.max(0, Math.floor((deadline - new Date()) / 1000));
      const days = Math.floor(total / 86400);
      const hours = Math.floor((total % 86400) / 3600);
      const minutes = Math.floor((total % 3600) / 60);
      const seconds = total % 60;
      el.textContent = (days ? days + "d " : "") + hours + "h " + minutes + "m " + seconds + "s";
    };
    tick();
    setInterval(tick, 1000);
  });
}

function initUsername() {
  const first = document.querySelector("[data-first]");
  const username = document.querySelector("[data-username]");
  if (!first || !username) return;
  let touched = username.dataset.touched === "1";
  username.addEventListener("input", () => { touched = true; });
  first.addEventListener("input", () => {
    if (touched) return;
    username.value = first.value.toLowerCase().replace(/\s+/g, "").replace(/[^a-z'-]/g, "");
  });
}

function plainAmount(value) {
  return (value || "").replace(/[^0-9.]/g, "");
}

function formatAmount(value) {
  const cleaned = plainAmount(value);
  if (!cleaned) return "";
  const number = Number(cleaned);
  if (!Number.isFinite(number)) return cleaned;
  const [whole, fraction] = cleaned.split(".");
  const withCommas = Number(whole || "0").toLocaleString("en-US");
  return fraction !== undefined ? withCommas + "." + fraction.slice(0, 2) : withCommas;
}

function initSteppers() {
  document.querySelectorAll(".stepper").forEach((wrap) => {
    const input = wrap.querySelector("input");
    wrap.querySelectorAll("[data-step]").forEach((button) => {
      button.addEventListener("click", () => {
        const current = parseInt(input.value, 10);
        const next = Math.max(0, (Number.isFinite(current) ? current : 0) + Number(button.dataset.step));
        input.value = String(next);
      });
    });
  });
}

function initMoneyInputs() {
  document.querySelectorAll(".money-input").forEach((input) => {
    input.addEventListener("blur", () => {
      input.value = formatAmount(input.value);
    });
  });
}

function initSalePreview() {
  const form = document.querySelector("[data-sale-form]");
  if (!form) return;
  const out = form.querySelector("[data-sale-preview]");
  const refresh = async () => {
    const params = new URLSearchParams({
      submitted_at: form.submitted_at.value,
      ap: plainAmount(form.ap.value) || "0",
    });
    const response = await fetch("/sales/preview?" + params.toString());
    if (!response.ok) return;
    const data = await response.json();
    if (out && data.summary) out.textContent = data.summary;
  };
  form.addEventListener("input", refresh);
  refresh();
}

function applyTally(data) {
  Object.entries(data).forEach(([key, value]) => {
    document.querySelectorAll('[data-count="' + key + '"]').forEach((el) => {
      el.textContent = String(value);
    });
    document.querySelectorAll('[data-dec="' + key + '"]').forEach((button) => {
      button.disabled = Number(value) <= 0;
    });
    document.querySelectorAll('[data-bar="' + key + '"]').forEach((bar) => {
      if (data.bars && data.bars[key] != null) bar.style.width = data.bars[key] + "%";
    });
  });
  const ap = document.querySelector("[data-ap]");
  if (ap && document.activeElement !== ap && data.ap_input != null) ap.value = data.ap_input;
}

function initTally() {
  document.querySelectorAll("[data-tally]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = event.submitter ? new FormData(form, event.submitter) : new FormData(form);
      const response = await fetch(form.getAttribute("action"), {
        method: "POST",
        body,
        headers: { Accept: "application/json" },
      });
      if (!response.ok) return;
      applyTally(await response.json());
    });
  });
}

function initLoading() {
  document.querySelectorAll("form:not([data-tally])").forEach((form) => {
    form.addEventListener("submit", () => {
      const button = form.querySelector("button[type='submit'][data-loading]");
      if (!button) return;
      button.disabled = true;
      button.textContent = button.dataset.loading || "Saving…";
    });
  });
}

function initFees() {
  const table = document.querySelector("[data-fees]");
  if (!table) return;
  const body = table.querySelector("tbody");
  const search = document.querySelector("[data-fee-search]");
  const count = document.querySelector("[data-fee-count]");
  const rows = Array.from(body.querySelectorAll("tr"));
  const apply = () => {
    const query = (search.value || "").trim().toLowerCase();
    let shown = 0;
    rows.forEach((row) => {
      const ok = !query || row.dataset.search.includes(query);
      row.hidden = !ok;
      if (ok) shown += 1;
    });
    if (count) count.textContent = "Showing " + shown + " of " + rows.length;
  };
  search.addEventListener("input", apply);
  let direction = 1;
  let last = "";
  table.querySelectorAll("th[data-sort]").forEach((header) => {
    header.addEventListener("click", () => {
      const key = header.dataset.sort;
      direction = last === key ? -direction : 1;
      last = key;
      rows.sort((a, b) => {
        if (key === "fee") {
          const af = a.dataset.fee === "" ? null : Number(a.dataset.fee);
          const bf = b.dataset.fee === "" ? null : Number(b.dataset.fee);
          if (af === null && bf === null) return a.dataset.state.localeCompare(b.dataset.state);
          if (af === null) return 1;
          if (bf === null) return -1;
          return (af - bf) * direction;
        }
        return (a.dataset[key] || "").localeCompare(b.dataset[key] || "") * direction;
      });
      rows.forEach((row) => body.appendChild(row));
      apply();
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initCountdown();
  initUsername();
  initSteppers();
  initMoneyInputs();
  initSalePreview();
  initFees();
  initTally();
  initLoading();
});
