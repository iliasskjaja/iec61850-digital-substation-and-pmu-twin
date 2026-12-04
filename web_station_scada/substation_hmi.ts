/**
 * substation_hmi.ts
 *
 * Station-level SCADA HMI logic for the 225 kV / 22 kV digital substation
 * twin. Renders breaker states (XCBR/XSWI), the live GOOSE stNum/sqNum
 * supervision log, IEEE C37.118 synchrophasor vectors, and the event list.
 *
 * The busbar-fault scenario is driven by the same numbers as the C++ IED
 * demo: PTRC.Tr burst at T0/T1/T2 = 2/4/8 ms, 0.25 ms simulated transfer,
 * breaker opens 3 cycles (60 ms) after the trip.
 *
 * Append ?fault=1 to the URL to auto-trigger the fault 1.2 s after load
 * (used for the headless screenshot in assets/).
 */

interface GooseEntry {
  offsetMs: number;
  stNum: number;
  sqNum: number;
  trip: boolean;
  transferMs: number;
}

interface HmiState {
  faultActive: boolean;
  breakerOpen: boolean;
  stNum: number;
  sqNum: number;
  freq: number;
  rocof: number;
  angle1: number;
  angle2: number;
  mag1: number;
  mag2: number;
}

const state: HmiState = {
  faultActive: false,
  breakerOpen: false,
  stNum: 0,
  sqNum: 0,
  freq: 50.0,
  rocof: 0.0,
  angle1: 0.0,
  angle2: 0.0,
  mag1: 1.0,
  mag2: 1.0,
};

let tripSimT = 0;   // simT value when the breaker opened

const $ = (id: string): HTMLElement => document.getElementById(id)!;

// ---------------------------------------------------------------------------
// PTP clock
// ---------------------------------------------------------------------------
setInterval(() => {
  const now = new Date();
  const ms = now.getMilliseconds().toString().padStart(3, "0");
  $("ptp-clock").textContent =
    now.toLocaleTimeString("en-GB") + "." + ms + " UTC";
}, 47);

// ---------------------------------------------------------------------------
// GOOSE log
// ---------------------------------------------------------------------------
function gooseTx(entry: GooseEntry): void {
  const tbody = $("goose-log");
  const tr = document.createElement("tr");
  if (entry.sqNum === 0) tr.className = "burst-first";
  tr.innerHTML =
    `<td>+${entry.offsetMs.toFixed(0)}</td>` +
    `<td>${entry.stNum}</td>` +
    `<td>${entry.sqNum}</td>` +
    `<td class="${entry.trip ? "trip-on" : "trip-off"}">` +
    `${entry.trip ? "TRUE (TRIP)" : "FALSE"}</td>` +
    `<td>${entry.transferMs.toFixed(2)} ms</td>`;
  tbody.prepend(tr);
  while (tbody.children.length > 14) tbody.removeChild(tbody.lastChild!);
}

function alarm(text: string, sev: "info" | "warn" | "crit"): void {
  const li = document.createElement("li");
  li.className = sev;
  const t = new Date().toLocaleTimeString("en-GB");
  li.textContent = `[${t}] ${text}`;
  $("alarm-list").prepend(li);
}

// ---------------------------------------------------------------------------
// Breaker visuals
// ---------------------------------------------------------------------------
function setBreaker(open: boolean): void {
  state.breakerOpen = open;
  const br = $("br-qa1");
  const dot = $("dot-qa1");
  const txt = $("txt-qa1");
  if (open) {
    br.classList.remove("closed");
    br.classList.add("open");
    dot.className = "dot open";
    txt.textContent = "OPEN (tripped)";
  } else {
    br.classList.remove("open");
    br.classList.add("closed");
    dot.className = "dot ok";
    txt.textContent = "CLOSED";
  }
}

// ---------------------------------------------------------------------------
// Fault scenario
// ---------------------------------------------------------------------------
function triggerFault(): void {
  if (state.faultActive) return;
  state.faultActive = true;
  $("fault-star").classList.remove("hidden");
  $("ptp-status").textContent = "DISTURBANCE IN PROGRESS";
  $("ptp-status").className = "pill warn";
  $("txt-cilo").textContent = "BLOCKED - trip in progress";
  $("dot-cilo").className = "dot crit";

  alarm("PTOC1 pickup: 225 kV busbar 3-phase fault, I = 8.75 kA", "warn");
  alarm("PTRC1.Tr asserted -> GOOSE burst (stNum " + (state.stNum + 1) + ")", "crit");

  // GOOSE burst identical to the C++ IED: 0, 2, 6, 14, 30 ms
  state.stNum += 1;
  state.sqNum = 0;
  const burst = [0, 2, 6, 14, 30, 62];
  burst.forEach((offset, i) => {
    window.setTimeout(() => {
      gooseTx({
        offsetMs: offset,
        stNum: state.stNum,
        sqNum: state.sqNum++,
        trip: true,
        transferMs: 0.25,
      });
      if (i === 0) {
        alarm("GOOSE trip received by BCU, transfer 0.25 ms (< 3 ms Class P1)", "info");
      }
    }, offset);
  });

  // Breaker clears in 3 cycles (60 ms)
  window.setTimeout(() => {
    setBreaker(true);
    tripSimT = simT;
    alarm("XCBR QA1 OPEN - fault cleared in 60 ms (3 cycles)", "crit");
  }, 60);

  // 22 kV QB1 stays healthy; reclose blocked while earthing logic stands
  window.setTimeout(() => {
    alarm("CILO: auto-reclose blocked - maintenance earthing switch check", "warn");
  }, 900);
}

function resetScenario(): void {
  state.faultActive = false;
  $("fault-star").classList.add("hidden");
  setBreaker(false);
  $("txt-cilo").textContent = "RELEASED";
  $("dot-cilo").className = "dot ok";
  $("ptp-status").textContent = "PTP 1588v2 LOCKED";
  $("ptp-status").className = "pill ok";
  state.stNum += 1;
  state.sqNum = 0;
  gooseTx({ offsetMs: 0, stNum: state.stNum, sqNum: state.sqNum, trip: false, transferMs: 0.25 });
  alarm("Operator reset - XCBR QA1 reclosed, bay back in service", "info");
}

// ---------------------------------------------------------------------------
// PMU phasor animation (50 fps)
// ---------------------------------------------------------------------------
const canvas = document.getElementById("phasor-canvas") as HTMLCanvasElement;
const ctx = canvas.getContext("2d")!;
let simT = 0;

function pmuStep(): void {
  simT += 0.02;
  if (state.faultActive && !state.breakerOpen) {
    state.freq = Math.max(49.55, state.freq - 0.012);
    state.rocof = -0.6;
    state.angle2 -= 2.4;
    state.mag1 = 0.82;
  } else if (state.breakerOpen) {
    // Post-fault damped swing, same numbers as the PMU dashboard figure
    const dt = Math.max(simT - tripSimT, 0.0);
    state.freq = 50.0 - 0.35 * Math.exp(-dt / 1.5);
    state.rocof = (0.35 / 1.5) * Math.exp(-dt / 1.5);
    state.mag1 = 1.0 - 0.18 * Math.exp(-dt / 0.8);
    state.angle2 = state.angle1 -
      55.0 * (1.0 - Math.exp(-dt / 0.6)) * Math.cos(2 * Math.PI * 0.7 * dt);
  } else {
    state.freq = 50.0 + Math.sin(simT * 0.7) * 0.012;
    state.rocof = Math.cos(simT * 0.7) * 0.008;
    state.mag1 = 1.0;
  }
  state.angle1 += 0.9;
  state.angle2 += 0.9;

  $("pmu-u1").textContent = state.mag1.toFixed(3);
  $("pmu-a1").textContent = (state.angle1 % 360).toFixed(1);
  $("pmu-u2").textContent = state.mag2.toFixed(3);
  $("pmu-a2").textContent = (state.angle2 % 360).toFixed(1);
  $("pmu-f").textContent = state.freq.toFixed(3);
  $("pmu-rocof").textContent =
    (state.rocof >= 0 ? "+" : "") + state.rocof.toFixed(2);
}

function drawPhasors(): void {
  const w = canvas.width, h = canvas.height;
  const cx = w / 2, cy = h / 2, r = w / 2 - 18;
  ctx.clearRect(0, 0, w, h);

  ctx.strokeStyle = "#2a3a4d";
  ctx.lineWidth = 1;
  for (const rr of [r, r * 0.66, r * 0.33]) {
    ctx.beginPath();
    ctx.arc(cx, cy, rr, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(cx - r, cy); ctx.lineTo(cx + r, cy);
  ctx.moveTo(cx, cy - r); ctx.lineTo(cx, cy + r);
  ctx.stroke();

  const draw = (mag: number, angleDeg: number, color: string, label: string) => {
    const a = (angleDeg * Math.PI) / 180;
    const x = cx + Math.cos(a) * r * mag;
    const y = cy - Math.sin(a) * r * mag;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(x, y);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(x, y, 4, 0, Math.PI * 2);
    ctx.fill();
    ctx.font = "bold 12px sans-serif";
    ctx.fillText(label, x + 8, y - 8);
  };

  draw(state.mag2, state.angle2, "#58a6ff", "U2");
  draw(state.mag1, state.angle1, state.mag1 < 0.95 ? "#f85149" : "#3fb950", "U1");
}

function loop(): void {
  pmuStep();
  drawPhasors();
  requestAnimationFrame(loop);
}

// ---------------------------------------------------------------------------
// Wiring
// ---------------------------------------------------------------------------
$("btn-fault").addEventListener("click", triggerFault);
$("btn-reset").addEventListener("click", resetScenario);

alarm("SCADA online - subscribed to TripGCB, SV streams MU1/MU2 @ 4000 Hz", "info");
alarm("CILO interlocking healthy - all switching releases granted", "info");

  if (new URLSearchParams(window.location.search).get("fault") === "1") {
  window.setTimeout(triggerFault, 1200);
}

loop();
