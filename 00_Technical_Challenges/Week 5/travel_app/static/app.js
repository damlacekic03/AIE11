// Frontend: onboarding form -> profile API, a chat box -> /api/chat,
// and a "My places" screen -> visit log API.
// No framework on purpose: one page, no build step.

const $ = (id) => document.getElementById(id);

// A random id per browser; it keys the user's memory on the server (no login in v0).
function getUserId() {
  let id = localStorage.getItem("user_id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("user_id", id);
  }
  return id;
}
const userId = getUserId();
// One id per conversation. New page load = new conversation (the chat log on screen starts empty,
// so the server's memory of the thread must too). Profile reset starts a new one as well.
let threadId = crypto.randomUUID();
let hasProfile = false; // true once a profile is saved on the server; controls the reset button

function show(view) {
  $("onboarding").hidden = view !== "onboarding";
  $("chat").hidden = view !== "chat";
  $("places").hidden = view !== "places";
  $("open-places").hidden = view !== "chat";
  $("edit-profile").hidden = view !== "chat";
  $("back-chat").hidden = view !== "places";
  $("reset-profile").hidden = !(view === "onboarding" && hasProfile);
  if (view === "chat") $("message").focus();
  if (view === "places") loadVisits();
}

function checked(group) {
  return [...document.querySelectorAll(`[data-name="${group}"] input:checked`)].map((i) => i.value);
}

function readForm() {
  return {
    interests: checked("interests"),
    pace: checked("pace")[0] || "",
    budget: checked("budget")[0] || "",
    crowds: checked("crowds")[0] || "",
    dislikes: checked("dislikes"),
    notes: $("notes").value.trim(),
  };
}

function fillForm(p) {
  document.querySelectorAll("#profile-form .chips input").forEach((i) => {
    const group = i.closest(".chips").dataset.name;
    const v = p[group];
    i.checked = Array.isArray(v) ? v.includes(i.value) : v === i.value;
  });
  $("notes").value = p.notes || "";
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    const err = new Error(`${res.status}`);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

function addMessage(text, cls) {
  const el = document.createElement("div");
  el.className = `msg ${cls}`;
  el.textContent = text; // textContent, never innerHTML: model output is untrusted
  $("log").appendChild(el);
  $("log").scrollTop = $("log").scrollHeight;
  return el;
}

/* ---------- onboarding ---------- */

$("profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.submitter;
  btn.disabled = true;
  try {
    await api(`/api/profile/${userId}`, json("PUT", readForm()));
    hasProfile = true;
    if (!$("log").children.length) {
      addMessage("Thanks, I'll keep that in mind. What are you planning in Istanbul?", "bot");
    }
    show("chat");
  } catch {
    alert("Could not save your answers. Please try again.");
  } finally {
    btn.disabled = false;
  }
});

/* ---------- chat ---------- */

$("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("message").value.trim();
  if (!text) return;
  $("message").value = "";
  $("send").disabled = true;
  addMessage(text, "user");
  const pending = addMessage("Thinking…", "bot pending");
  try {
    const { reply } = await api("/api/chat", json("POST", { user_id: userId, thread_id: threadId, message: text }));
    pending.textContent = reply;
    pending.classList.remove("pending");
  } catch (err) {
    pending.remove();
    if (err.status === 409) show("onboarding");
    else addMessage("Something went wrong. Please try again.", "error");
  } finally {
    $("send").disabled = false;
    $("message").focus();
  }
});

/* ---------- navigation ---------- */

$("edit-profile").addEventListener("click", () => show("onboarding"));

$("reset-profile").addEventListener("click", async () => {
  const ok = confirm(
    "Delete your taste profile and start over?\n\nYour saved places and ratings stay. This cannot be undone.",
  );
  if (!ok) return;
  const btn = $("reset-profile");
  btn.disabled = true;
  try {
    try {
      await api(`/api/profile/${userId}`, { method: "DELETE" });
    } catch (err) {
      if (err.status !== 404) throw err; // 404 = already gone, which is what we wanted
    }
    hasProfile = false;
    threadId = crypto.randomUUID();
    $("profile-form").reset();
    $("log").replaceChildren(); // the old conversation was shaped by the old profile
    show("onboarding");
    window.scrollTo(0, 0);
  } catch {
    alert("Could not delete your profile. Please try again.");
  } finally {
    btn.disabled = false;
  }
});
$("open-places").addEventListener("click", () => show("places"));
$("back-chat").addEventListener("click", () => show("chat"));

/* ---------- my places (visit log) ---------- */

let picked = null; // {id, name} chosen from the search results, or null for free text
let searchTimer = null;

function setPicked(place) {
  picked = place;
  const label = $("place-picked");
  label.hidden = !place;
  label.textContent = place ? `Selected: ${place.name}` : "";
}

function renderResults(items) {
  const list = $("place-results");
  list.replaceChildren();
  items.forEach((p) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = p.name;
    const sub = document.createElement("small");
    sub.textContent = `${p.neighbourhood} · ${p.category}`;
    btn.appendChild(sub);
    btn.addEventListener("click", () => {
      $("place-search").value = p.name;
      setPicked({ id: p.id, name: p.name });
      list.hidden = true;
    });
    li.appendChild(btn);
    list.appendChild(li);
  });
  list.hidden = items.length === 0;
}

$("place-search").addEventListener("input", () => {
  const q = $("place-search").value.trim();
  if (picked && picked.name !== q) setPicked(null);
  clearTimeout(searchTimer);
  if (q.length < 2) {
    renderResults([]);
    return;
  }
  searchTimer = setTimeout(async () => {
    try {
      renderResults(await api(`/api/places?q=${encodeURIComponent(q)}`));
    } catch {
      renderResults([]);
    }
  }, 200);
});

function showVisitError(msg) {
  $("visit-error").hidden = !msg;
  $("visit-error").textContent = msg || "";
}

function renderVisits(visits) {
  const list = $("visit-list");
  list.replaceChildren();
  $("visit-empty").hidden = visits.length > 0;
  visits.forEach((v) => {
    const li = document.createElement("li");
    const body = document.createElement("div");
    const title = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = v.place_name;
    const rate = document.createElement("span");
    rate.className = "rate";
    rate.textContent = ` ${v.rating}/5`;
    title.append(name, rate);
    body.appendChild(title);
    if (v.note) {
      const note = document.createElement("p");
      note.className = "note";
      note.textContent = v.note;
      body.appendChild(note);
    }
    const date = document.createElement("div");
    date.className = "date";
    date.textContent = v.date;
    body.appendChild(date);

    const del = document.createElement("button");
    del.className = "del";
    del.type = "button";
    del.textContent = "Remove";
    del.setAttribute("aria-label", `Remove ${v.place_name}`);
    del.addEventListener("click", async () => {
      del.disabled = true;
      try {
        await api(`/api/visits/${userId}/${v.id}`, { method: "DELETE" });
        loadVisits();
      } catch {
        del.disabled = false;
        showVisitError("Could not remove that visit.");
      }
    });
    li.append(body, del);
    list.appendChild(li);
  });
}

async function loadVisits() {
  try {
    renderVisits(await api(`/api/visits/${userId}`));
  } catch {
    showVisitError("Could not load your visits.");
  }
}

$("visit-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  showVisitError("");
  const name = $("place-search").value.trim();
  const rating = document.querySelector('#stars input:checked');
  if (!name) return showVisitError("Pick or type a place.");
  if (!rating) return showVisitError("Give it a rating from 1 to 5.");
  const btn = e.submitter;
  btn.disabled = true;
  try {
    await api(
      `/api/visits/${userId}`,
      json("POST", {
        place_id: picked && picked.name === name ? picked.id : null,
        place_name: name,
        rating: Number(rating.value),
        note: $("visit-note").value.trim(),
      }),
    );
    $("visit-form").reset();
    setPicked(null);
    renderResults([]);
    loadVisits();
  } catch {
    showVisitError("Could not save that visit. Please try again.");
  } finally {
    btn.disabled = false;
  }
});

/* ---------- start ---------- */

(async function init() {
  try {
    fillForm(await api(`/api/profile/${userId}`));
    hasProfile = true;
    addMessage("Welcome back. What are you planning in Istanbul?", "bot");
    show("chat");
  } catch (err) {
    show("onboarding"); // 404: first visit
  }
})();
