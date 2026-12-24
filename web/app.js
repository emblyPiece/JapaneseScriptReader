"use strict";
// Script Reader 화면 로직
// - 화면 캡처: 브라우저 화면 공유(getDisplayMedia). X11/Wayland 모두 동작하고, 창 하나만 공유하면 창을 옮겨도 영역이 유지됨
// - 인식: 캡처한 영역을 PNG로 서버(/api/ocr)에 보내면 (전처리) → OCR → 한자 읽기 결과(JSON)를 돌려줌

const $ = (id) => document.getElementById(id);
const HISTORY_MAX = 50;
const SETTINGS_KEY = "script-reader-settings";
// 전처리 단계별 설정 (서버의 pipeline.DEFAULT_PREPROCESS와 같은 이름)
const PRE_NUMBERS = ["scale", "color_tolerance", "blur", "threshold", "block_size", "c", "pad_x", "pad_y"];
const PRE_FLAGS = ["color_filter", "grayscale", "invert", "denoise", "crop"];
const PRE_CHOICES = ["text_color", "binarize"];

const state = {
  config: null,
  settings: {
    engine: "RapidOCR", interval: 1000, fontSize: 28, showFurigana: true, showWordList: true,
    preEnabled: false, scale: 2, color_filter: false, text_color: "#ffffff", color_tolerance: 30, grayscale: false, invert: false, denoise: false, blur: 3,
    binarize: "none", threshold: 150, block_size: 11, c: 3, crop: false, pad_x: 15, pad_y: 15,
    aiEnabled: false, translateEnabled: false, translateLanguage: "ko",
  },
  stream: null,
  region: null,          // 공유 화면 기준 {x, y, w, h} (실제 픽셀). null이면 전체
  paused: false,
  busy: false,
  current: null,         // 현재 표시 중인 결과 {text, lines}
  history: [],
  activeWordEl: null,
  overlay: null,         // 번역 오버레이 창 상태 (/api/overlay) {open, moving, options, screens}
  overlayQueue: Promise.resolve(),
  overlayPending: false,
  overlaySent: "",       // 마지막으로 보낸 내용 (같으면 다시 보내지 않음)
  overlayText: "",       // 오버레이에 마지막으로 보여준 번역
  ticker: null,
  lastImage: null,       // 마지막으로 서버에 보낸 이미지 (설정을 바꾸면 이걸로 다시 인식)
  rerunPending: false,
  pickingColor: false,   // "화면에서 고르기" 중이면 캡처 영역 이미지를 클릭해 글자 색을 고름
  previewView: "processed", // 전처리를 켰을 때 캡처 영역에 보여줄 이미지: "processed"(전처리 결과) 또는 "raw"(원본)
  ai: null,              // 서버의 AI 설정 (/api/ai). 키는 일부만 들어 있음
  restoreSeq: 0,         // AI 교정 요청 번호. 응답이 늦게 와서 그 사이 새 문장이 나왔으면 버림
  translateSeq: 0,       // AI 번역 요청 번호 (위와 같은 용도)
  lastOcrText: "",       // lastImage의 OCR 결과
  imageRead: null,       // AI가 읽기를 기다리는 문장 {result, blob, ready}. ready는 대사 출력이 끝나 화면이 멈췄다는 뜻
  imageReading: false,   // AI가 이미지를 읽는 중 (한 번에 하나만 요청)
  screenSeq: 0,          // 화면의 문장이 바뀔 때마다 1씩 늘어남
  rereadSeq: -1,         // "AI로 다시 읽기"를 쓴 문장의 screenSeq. 같은 문장에는 한 번만 쓸 수 있음
  lastImageRead: null,   // AI에 마지막으로 보낸 이미지와 그 결과 {key, data}. 같은 이미지면 다시 요청하지 않음
  imageReadCache: new Map(), // OCR 원문 → AI가 읽은 결과. OCR 결과가 흔들려도 같은 문장을 다시 요청하지 않도록
};

// ---------------------------------------------------------------- 설정 저장
function loadSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");
    // 예전 버전은 이진화를 켜기/끄기(true/false)로 저장했음 → 방식 이름으로 바꿈
    if (typeof saved.binarize === "boolean") saved.binarize = saved.binarize ? "adaptive" : "none";
    Object.assign(state.settings, saved);
  } catch { /* 저장소를 못 쓰는 환경이면 기본값 사용 */ }
}
function saveSettings() {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(state.settings)); } catch { }
}

// ---------------------------------------------------------------- 상태 표시
function setStatus(kind, text) {
  const el = $("status");
  el.dataset.state = kind;
  el.textContent = text;
}
function refreshStatus() {
  if (!state.stream) return setStatus("idle", "대기 중");
  if (state.paused) return setStatus("paused", "일시정지");
  setStatus("live", "실시간 읽는 중");
}
function setMeta(text, isError = false) {
  const el = $("meta");
  el.textContent = text;
  el.classList.toggle("error", isError);
}

// ---------------------------------------------------------------- 후리가나
const kataToHira = (s) => s.replace(/[ァ-ヶ]/g, (ch) => String.fromCharCode(ch.charCodeAt(0) - 0x60));

// 行き/いき → 行[い]き 처럼 앞뒤 가나(오쿠리가나)를 빼고 한자 부분에만 읽기를 붙임
function splitFurigana(surface, reading) {
  const s = [...surface], r = [...reading];
  let head = 0, tail = 0;
  while (head < s.length - 1 && head < r.length && kataToHira(s[head]) === r[head] && !isKanji(s[head])) head++;
  while (tail < s.length - head - 1 && tail < r.length - head - 1 &&
         kataToHira(s[s.length - 1 - tail]) === r[r.length - 1 - tail] && !isKanji(s[s.length - 1 - tail])) tail++;
  return {
    pre: s.slice(0, head).join(""),
    base: s.slice(head, s.length - tail).join(""),
    rt: r.slice(head, r.length - tail).join(""),
    post: s.slice(s.length - tail).join(""),
  };
}
function isKanji(ch) { return /[一-鿿㐀-䶿々〆ヶ]/.test(ch); }

function wordElement(w) {
  if (!w.has_kanji) return document.createTextNode(w.surface);
  const span = document.createElement("span");
  span.className = "kw";
  span.tabIndex = 0;
  span.title = `${w.reading} · 클릭하면 사전 링크`;
  span._word = w;
  const { pre, base, rt, post } = splitFurigana(w.surface, w.reading);
  if (pre) span.append(pre);
  if (rt && rt !== base) {
    const ruby = document.createElement("ruby");
    const rtEl = document.createElement("rt");
    rtEl.textContent = rt;
    ruby.append(base, rtEl);
    span.append(ruby);
  } else {
    span.append(base);
  }
  if (post) span.append(post);
  return span;
}

function renderLines(container, lines) {
  container.replaceChildren();
  for (const line of lines) {
    const div = document.createElement("div");
    div.className = "line";
    for (const w of line) div.append(wordElement(w));
    container.append(div);
  }
}

// ---------------------------------------------------------------- 결과 표시
function showResult(result, source) {
  const meta = `${source} · ${result.elapsed_ms ?? 0}ms · ${state.settings.engine}`;
  const fromScreen = source === "화면";
  if (!result.text) {
    // 직접 넣은 이미지는 OCR이 글자를 못 찾아도 AI가 읽어 봄
    if (!fromScreen && autoReadsImage()) queueImageRead(result, { ready: true, extract: true });
    // 글자가 없는 화면(장면 전환 등)에서는 이전 결과를 유지
    setMeta(state.current ? `${meta} · 글자 없음 (이전 문장 유지)` : `${meta} · 글자를 찾지 못했습니다`);
    return;
  }
  // AI로 교정한 문장이면 OCR 원문(original)끼리 비교
  if (state.current && (state.current.original ?? state.current.text) === result.text) {
    setMeta(meta);
    confirmImageRead();
    return;
  }
  if (state.current) pushHistory(state.current);
  showCurrent(result);
  setMeta(meta);
  $("aiStatus").textContent = "";
  setTrStatus("");
  // 교정이 켜져 있으면 교정이 끝난 뒤 그 문장을 번역 (같은 문장을 두 번 번역하지 않도록)
  state.imageRead = null;
  if (autoReadsImage()) queueImageRead(result, { ready: !fromScreen });
  else if (state.settings.aiEnabled) restoreWithAi(result);
  else if (state.settings.translateEnabled) translateWithAi(result);
}

function showCurrent(result) {
  state.current = result;
  $("emptyState").hidden = true;
  $("sentence").hidden = false;
  renderLines($("sentence"), result.lines);
  renderWordTable(result.lines);
  hideWordCard();
  // AI가 고친 문장이면 아래에 OCR 원문을 함께 보여줌
  $("aiOriginal").hidden = !result.original;
  $("aiOriginalText").textContent = result.original || "";
  renderTranslation($("translation"), result);
  updateActionButtons();
}

// 번역이 켜져 있고 번역문이 있을 때만 보여줌. anyLanguage가 아니면 지금 고른 언어의 번역만
function renderTranslation(el, result, { anyLanguage = false } = {}) {
  const tr = result.translation;
  const show = wantsTranslation(result) && !!tr && (anyLanguage || tr.language === state.settings.translateLanguage);
  el.hidden = !show;
  el.textContent = show ? tr.text : "";
  if (el.id === "translation") updateOverlay();
}

// ---------------------------------------------------------------- 번역 오버레이 (게임 위에 뜨는 창은 파이썬이 띄움)
const OVERLAY_NUMBERS = { ovOpacity: "opacity", ovFontSize: "fontSize", ovWidth: "width" };

// 요청을 하나씩 순서대로 보냄: 늦게 도착한 이전 문장이 새 문장을 덮지 않도록
function postOverlay(change) {
  state.overlayQueue = state.overlayQueue.then(async () => {
    try {
      state.overlay = await postJson("/api/overlay", change);
      $("overlayNote").textContent = "";
    } catch (e) {
      $("overlayNote").textContent = `오버레이 오류: ${e.message}`;
      try { state.overlay = await (await fetch("/api/overlay")).json(); } catch { /* 서버 연결 끊김 */ }
    }
    // 옵션 값은 칸을 조작하는 중에 되돌아가지 않도록 처음 열 때만 채움 (bindOverlay)
    renderOverlay();
  });
  return state.overlayQueue;
}

function renderOverlay() {
  const o = state.overlay;
  $("overlayBtn").textContent = o.open ? "오버레이 닫기" : "번역 오버레이";
  $("ovMove").disabled = !o.open;
  $("ovScreenRow").hidden = o.screens.length < 2;
  if ($("ovScreen").options.length !== o.screens.length + 1) {
    $("ovScreen").replaceChildren(new Option("주 모니터", ""), ...o.screens.map((s) => new Option(s.label, s.name)));
    $("ovScreen").value = o.options.screen;
  }
}

// 새 번역이 올 때까지 이전 번역을 흐리게 남겨 두어 글자가 깜빡이지 않게 함
function overlayContent() {
  const text = $("translation").textContent;
  const waiting = state.current ? wantsTranslation(state.current) : state.settings.translateEnabled;
  if (text || !waiting) state.overlayText = text;
  const source = $("trStatus").textContent ? $("trStatus") : $("aiStatus");
  return {
    text: state.overlayText,
    stale: !text,
    status: text ? "" : waiting
      ? source.textContent || "번역할 문장을 기다리는 중…"
      : "자동 번역이 꺼져 있습니다. '문장을 AI로 번역'을 켜 주세요.",
    error: !text && waiting && source.classList.contains("error"),
    original: $("ovShowOriginal").checked ? state.current?.text || "" : "",
  };
}

function updateOverlay() {
  if (!state.overlay?.open || state.overlayPending) return;
  // 한 번에 여러 곳이 바뀌므로 모아서 마지막 상태만 보냄
  state.overlayPending = true;
  setTimeout(() => {
    state.overlayPending = false;
    const content = overlayContent();
    const key = JSON.stringify(content);
    if (key === state.overlaySent) return;
    state.overlaySent = key;
    postOverlay({ content });
  }, 30);
}

async function bindOverlay() {
  try {
    state.overlay = await (await fetch("/api/overlay")).json();
  } catch {
    return;
  }
  const o = state.overlay.options;
  const showNumbers = () => {
    for (const id of Object.keys(OVERLAY_NUMBERS)) {
      document.querySelector(`output[data-for="${id}"]`).textContent = $(id).value + (id === "ovFontSize" ? "px" : "%");
    }
  };
  for (const [id, key] of Object.entries(OVERLAY_NUMBERS)) {
    $(id).value = o[key];
    let timer;
    $(id).addEventListener("input", () => {
      showNumbers();
      clearTimeout(timer);
      timer = setTimeout(() => postOverlay({ options: { [key]: Number($(id).value) } }), 60);
    });
  }
  showNumbers();
  $("ovColor").value = o.color;
  $("ovColor").addEventListener("change", (e) => postOverlay({ options: { color: e.target.value } }));
  $("ovShowOriginal").checked = o.showOriginal;
  $("ovShowOriginal").addEventListener("change", (e) => {
    postOverlay({ options: { showOriginal: e.target.checked } });
    updateOverlay();
  });
  $("ovScreen").addEventListener("change", (e) => postOverlay({ options: { screen: e.target.value } }));
  $("ovMove").addEventListener("click", () => postOverlay({ move: true }));
  $("overlayBtn").addEventListener("click", async () => {
    $("overlayBtn").disabled = true;  // 창이 뜨는 데 잠깐 걸림
    const content = overlayContent();
    state.overlaySent = JSON.stringify(content);
    await postOverlay(state.overlay.open ? { open: false } : { open: true, content });
    $("overlayBtn").disabled = false;
    updateOverlay();  // 창이 뜨는 동안 바뀐 내용
  });
  renderOverlay();
}

// ---------------------------------------------------------------- AI 문장 복원
function setAiStatus(text, isError = false) {
  $("aiStatus").textContent = text;
  $("aiStatus").classList.toggle("error", isError);
  updateOverlay();
}

// 화면에는 OCR 결과를 먼저 보여주고, AI 교정 결과가 오면 그 문장(읽기·사전 링크 포함)으로 바꿈
async function restoreWithAi(result) {
  const seq = ++state.restoreSeq;
  setAiStatus("AI 교정 중…");
  try {
    const data = await postJson("/api/restore", { text: result.text });
    if (seq !== state.restoreSeq || state.current !== result) return;  // 그 사이 다음 문장이 나옴
    if (data.changed) showCurrent({ ...result, text: data.text, lines: data.lines, original: result.text, translation: null });
    setAiStatus(data.changed ? `AI 교정됨 · ${aiLabel()}` : `AI: 고칠 곳 없음 · ${aiLabel()}`);
  } catch (e) {
    if (seq !== state.restoreSeq) return;
    setAiStatus(`AI 오류: ${e.message}`, true);
  }
  // 교정에 실패해도 OCR 문장은 번역
  if (state.settings.translateEnabled) translateWithAi(state.current);
}

// ---------------------------------------------------------------- AI 이미지 읽기 (Claude Code)
// 추출을 켜면 캡처 이미지를 AI가 직접 읽고, 번역도 켜져 있으면 같은 요청에서 함께 처리함.
// 번역만 켜면 화면에 보이는 문장(OCR 결과)을 글자로 번역함
const readsImage = () => !!state.ai?.providers[state.ai.provider]?.reads_image;
const autoReadsImage = () => readsImage() && (state.settings.aiEnabled || state.settings.translateEnabled);
// 이미지 읽기 요청에 함께 넣을 번역 언어. 번역을 껐거나 PLaMo로 번역하면 null (추출만 요청)
const imageTranslateLanguage = () =>
  state.settings.translateEnabled && state.ai?.translator !== "plamo" ? state.settings.translateLanguage : null;
const imageReadKey = (ocrText) => JSON.stringify([ocrText, aiLabel(), imageTranslateLanguage()]);
// "AI로 다시 읽기"와 "이 문장 번역"은 문장마다 한 번만 쓸 수 있음 (요청이 실패했으면 다시 누를 수 있음)
function updateActionButtons() {
  const c = state.current;
  $("rereadBtn").disabled = !state.lastImage || state.imageReading || state.rereadSeq === state.screenSeq;
  $("translateOnceBtn").disabled = !c || (!!c.showTranslation && !c.translateFailed);
}

const wantsTranslation = (result) => state.settings.translateEnabled || !!result.showTranslation;

// 화면 캡처는 대사가 한 글자씩 나오는 중일 수 있으므로, 다음 인식에서도 같은 문장일 때(confirmImageRead) 요청함
function queueImageRead(result, { ready, extract = state.settings.aiEnabled }) {
  state.imageRead = null;
  const cached = extract && result.text && state.imageReadCache.get(imageReadKey(result.original ?? result.text));
  if (cached) return applyImageRead(result, cached);
  state.imageRead = { result, blob: state.lastImage, ready, extract };
  if (extract) setAiStatus("대사가 다 나오면 AI가 읽습니다…");
  else setTrStatus("대사가 다 나오면 AI가 번역합니다…");
  runImageRead();
}

function confirmImageRead() {
  if (!state.imageRead) return;
  state.imageRead.ready = true;
  runImageRead();
}

async function blobHash(blob) {
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

async function runImageRead() {
  if (!state.imageRead?.ready) return;
  if (!state.imageRead.extract) {
    const { result } = state.imageRead;
    state.imageRead = null;
    if (state.settings.translateEnabled) translateWithAi(result);
    return;
  }
  if (state.imageReading) return;
  const { result, blob, force, screenSeq } = state.imageRead;
  const language = imageTranslateLanguage();
  state.imageRead = null;
  state.imageReading = true;
  updateActionButtons();
  const ocrText = result.original ?? result.text;
  const key = imageReadKey(ocrText);
  setAiStatus(language ? "AI가 이미지를 읽고 번역하는 중…" : "AI가 이미지를 읽는 중…");
  try {
    const query = new URLSearchParams();
    if (language) query.set("language", language);
    const imageKey = `${await blobHash(blob)} ${aiLabel()} ${query}`;
    let data = state.lastImageRead?.data;
    if (force || state.lastImageRead?.key !== imageKey) {
      const res = await fetch(`/api/read-image?${query}`, { method: "POST", headers: { "Content-Type": blob.type || "image/png" }, body: blob });
      data = await res.json();
      if (data.error) throw new Error(data.error);
      state.lastImageRead = { key: imageKey, data };
    }
    if (ocrText && data.text) {
      state.imageReadCache.set(key, data);
      if (state.imageReadCache.size > 200) state.imageReadCache.delete(state.imageReadCache.keys().next().value);
    }
    if (force) state.rereadSeq = screenSeq;
    applyImageRead(result, data);
  } catch (e) {
    if (!state.imageRead && (state.current === result || !ocrText)) setAiStatus(`AI 오류: ${e.message}`, true);
    // 이미지를 읽지 못해도 OCR 문장은 번역
    if (state.current === result && wantsTranslation(result)) translateWithAi(result);
  } finally {
    state.imageReading = false;
    updateActionButtons();
    runImageRead();  // 읽는 동안 나온 새 문장
  }
}

function applyImageRead(result, data) {
  const isCurrent = state.current === result;
  const ocrText = result.original ?? result.text;
  if (!data.text) {
    if (isCurrent || !ocrText) setAiStatus(`AI가 글자를 찾지 못했습니다 · ${aiLabel()}`);
    if (isCurrent && ocrText && wantsTranslation(result)) translateWithAi(result);
    return;
  }
  const read = {
    text: data.text, lines: data.lines, original: ocrText && data.text !== ocrText ? ocrText : undefined,
    // 읽는 동안 언어나 번역 엔진을 바꿨으면 이 번역은 버리고 아래에서 다시 번역
    translation: data.translation && data.language === imageTranslateLanguage() ? { language: data.language, text: data.translation } : null,
  };
  if (!isCurrent && ocrText) {
    // 읽는 동안 다음 문장으로 넘어갔으면 기록만 고침
    if (state.history.includes(result)) {
      Object.assign(result, read);
      renderHistory();
    }
    return;
  }
  let target = result;
  if (!isCurrent) {
    // OCR이 글자를 못 찾은 이미지 (항상 추출까지 요청함)
    if (state.current?.text === data.text) target = state.current;
    else if (state.current) pushHistory(state.current);
  }
  Object.assign(target, read);
  // OCR 결과가 흔들려 같은 문장이 새 문장으로 잡혔으면 기록에서 중복을 지움
  if (state.history[0]?.text === data.text) {
    state.history.shift();
    renderHistory();
  }
  showCurrent(target);
  setAiStatus(read.original || !ocrText ? `AI가 이미지에서 읽음 · ${aiLabel()}` : `AI: OCR 결과와 같음 · ${aiLabel()}`);
  setTrStatus(read.translation ? `AI 번역 · ${aiLabel()}` : "");
  // 읽는 동안 번역을 켰거나 언어를 바꿨으면 따로 번역
  if (wantsTranslation(target) && target.translation?.language !== state.settings.translateLanguage) translateWithAi(target);
}

// lastImage가 지금 보이는 문장의 이미지인지
const lastImageIsCurrent = () =>
  !!state.current && !!state.lastOcrText && (state.current.original ?? state.current.text) === state.lastOcrText;

// 번역만 새로 필요할 때 (번역을 켬, 언어를 바꿈). OCR이 읽었든 AI가 읽었든 지금 보이는 문장을 번역
function translateCurrent() {
  if (state.current.translation?.language === state.settings.translateLanguage) return;  // 이미 번역됨
  if (state.imageReading || state.imageRead?.extract) return;  // 진행 중인 이미지 읽기가 끝난 뒤 처리됨
  state.imageRead = null;
  translateWithAi(state.current);
}

// "이 문장 번역" 버튼: 자동 번역을 꺼 둬도 지금 문장만 번역
function translateOnce() {
  if (!state.current) return setTrStatus("번역할 문장이 없습니다.");
  state.current.showTranslation = true;
  state.current.translateFailed = false;
  updateActionButtons();
  renderTranslation($("translation"), state.current);
  translateCurrent();
}

// force: 같은 이미지라도 새로 요청 ("AI로 다시 읽기" 버튼)
function rereadImage({ force = false } = {}) {
  if (!state.lastImage) return setAiStatus("먼저 화면을 공유하거나 이미지를 열어 주세요.");
  const result = lastImageIsCurrent() ? state.current : { text: "", lines: [] };
  state.imageRead = { result, blob: state.lastImage, ready: true, extract: true, force, screenSeq: state.screenSeq };
  runImageRead();
}

// ---------------------------------------------------------------- AI 번역
function setTrStatus(text, isError = false) {
  $("trStatus").textContent = text;
  $("trStatus").classList.toggle("error", isError);
  updateOverlay();
}

async function translateWithAi(result) {
  const language = state.settings.translateLanguage;
  if (result.translation?.language === language) return renderTranslation($("translation"), result);
  const seq = ++state.translateSeq;
  const text = result.text;
  setTrStatus("AI 번역 중…");
  try {
    const data = await postJson("/api/translate", { text, language });
    if (result.text !== text) return;  // 그 사이 AI가 이미지를 읽어 문장이 바뀜
    if (seq !== state.translateSeq && state.current === result) return;  // 그 사이 언어나 번역 엔진을 바꿈
    // 결과에 붙여 두면 기록으로 넘어가도 번역이 함께 남음
    result.translation = { language, text: data.text };
    if (seq !== state.translateSeq || state.current !== result) return;  // 그 사이 다음 문장이 나옴
    renderTranslation($("translation"), result);
    setTrStatus(`AI 번역 · ${trLabel()}`);
  } catch (e) {
    if (result.text === text) result.translateFailed = true;
    updateActionButtons();
    if (seq === state.translateSeq) setTrStatus(`AI 번역 오류: ${e.message}`, true);
  }
}

async function postJson(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json();
  if (data.error) throw new Error(data.error);
  return data;
}

function trLabel() {
  return state.ai?.translator === "plamo" ? "PLaMo 3 Translate" : aiLabel();
}

function aiLabel() {
  const p = state.ai?.providers[state.ai.provider];
  return p ? `${p.label.split(" ")[0]} ${p.model}` : "";
}

function renderAi() {
  const ai = state.ai;
  const p = ai.providers[ai.provider];
  $("aiBox").classList.toggle("on", state.settings.aiEnabled || state.settings.translateEnabled);
  $("translator").value = ai.translator || "ai";
  $("plamoRow").hidden = ai.translator !== "plamo";
  if (document.activeElement !== $("plamoUrl")) $("plamoUrl").value = ai.plamo_url || "";
  $("aiProvider").value = ai.provider;
  $("aiKeyRow").hidden = !p.needs_key;
  $("aiModelsLoad").hidden = !p.needs_key;
  $("rereadBtn").hidden = !p.reads_image;
  updateActionButtons();
  $("translateOnceBtn").hidden = state.settings.translateEnabled;  // 자동 번역이 켜져 있으면 필요 없음
  $("aiEnabledText").textContent = p.reads_image ? "새 문장을 AI가 이미지에서 추출" : "새 문장을 AI로 교정";
  $("aiEnabledHelp").textContent = p.reads_image
    ? "OCR 결과를 먼저 보여주고, 대사가 다 나오면 Claude Code가 캡처 이미지를 읽어 바꿉니다. 꺼 두고 'AI로 다시 읽기'만 써도 됩니다."
    : "OCR이 잘못 읽거나 빠뜨린 글자만 고치고, 없던 내용은 지어내지 않도록 지시합니다.";
  $("aiCostHelp").textContent = ai.translator === "plamo"
    ? "번역은 이 PC의 PLaMo가 무료로 처리하고, 교정이나 추출에만 AI 서비스를 씁니다. 둘 다 켜면 교정·추출한 문장을 번역합니다."
    : p.reads_image
    ? "번역은 OCR이 읽은 문장에도 쓸 수 있습니다. 둘 다 켜면 추출과 번역을 한 번에 요청합니다. API 키 대신 Claude Code에 로그인된 계정의 사용 한도를 씁니다."
    : "교정과 번역은 각각 켜고 끌 수 있고, 둘 다 켜면 교정한 문장을 번역합니다. 켠 기능마다 새 문장당 API 요청을 한 번 보내므로 쓴 만큼 요금이 나갑니다.";
  $("aiKeyHint").textContent = p.has_key ? `(${p.key_hint})` : "(없음)";
  $("aiKeyClear").disabled = !p.has_key || p.key_hint === "환경 변수";
  $("aiModel").value = p.model;
  $("aiModel").placeholder = ai.provider === "openai" ? "목록 불러오기를 눌러 고르세요" : "";
  const notes = [];
  if (!p.installed && !p.needs_key) notes.push("claude 명령을 찾을 수 없습니다. Claude Code를 설치하고 로그인해 주세요.");
  else if (!p.installed) notes.push(`파이썬 패키지가 없습니다. 터미널에서 pip install ${p.package} 후 다시 실행해 주세요.`);
  if (p.needs_key && !p.has_key) notes.push("API 키를 넣어야 사용할 수 있습니다.");
  $("aiNote").textContent = notes.join(" ");
  $("aiModelList").replaceChildren(...p.models.map((m) => new Option(m)));
}

async function saveAi(change) {
  try {
    state.ai = await postJson("/api/ai", change);
    renderAi();
    return true;
  } catch (e) {
    $("aiNote").textContent = `저장하지 못했습니다: ${e.message}`;
    return false;
  }
}

async function loadAiModels() {
  const provider = state.ai.provider;
  $("aiNote").textContent = "모델 목록을 불러오는 중…";
  try {
    const res = await fetch(`/api/ai/models?provider=${provider}`);
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    $("aiModelList").replaceChildren(...data.models.map((m) => new Option(m)));
    $("aiNote").textContent = `모델 ${data.models.length}개를 불러왔습니다. 모델 칸을 눌러 고르세요.`;
    // ChatGPT는 기본 모델이 없으므로 처음에는 날짜가 붙지 않은 대표 모델을 골라 둠
    if (!state.ai.providers[provider].model && data.models.length) {
      const pick = data.models.find((m) => /^gpt-[\d.]+$/.test(m)) || data.models[0];
      await saveAi({ model: pick });
    }
  } catch (e) {
    $("aiNote").textContent = `모델 목록을 불러오지 못했습니다: ${e.message}`;
  }
}

async function bindAi() {
  try {
    state.ai = await (await fetch("/api/ai")).json();
  } catch {
    return;
  }
  $("aiProvider").replaceChildren(...Object.entries(state.ai.providers).map(([k, p]) => new Option(p.label, k)));
  $("aiEnabled").checked = state.settings.aiEnabled;
  renderAi();

  $("aiEnabled").addEventListener("change", (e) => {
    state.settings.aiEnabled = e.target.checked;
    saveSettings();
    renderAi();
    if (!e.target.checked) {
      state.restoreSeq++;
      state.imageRead = null;
      setAiStatus("");
      if (readsImage() && state.current && state.settings.translateEnabled) translateCurrent();
    } else if (readsImage()) {
      if (state.lastImage) rereadImage();
    } else if (state.current && !state.current.original) {
      restoreWithAi(state.current);  // 지금 보이는 문장부터 바로 교정
    }
  });
  const languages = state.ai.languages || { ko: "한국어" };
  $("translateLanguage").replaceChildren(...Object.entries(languages).map(([k, name]) => new Option(name, k)));
  if (!(state.settings.translateLanguage in languages)) state.settings.translateLanguage = state.ai.default_language || "ko";
  $("translateLanguage").value = state.settings.translateLanguage;
  $("translateEnabled").checked = state.settings.translateEnabled;
  $("translator").replaceChildren(...Object.entries(state.ai.translators || { ai: "AI 서비스" }).map(([k, name]) => new Option(name, k)));
  renderAi();

  const retranslate = () => {
    state.translateSeq++;  // 진행 중이던 번역 결과는 버림
    setTrStatus("");
    if (state.current) {
      renderTranslation($("translation"), state.current);
      if (wantsTranslation(state.current)) translateCurrent();
    }
    renderHistory();
  };
  $("translateEnabled").addEventListener("change", (e) => {
    state.settings.translateEnabled = e.target.checked;
    saveSettings();
    renderAi();
    retranslate();
  });
  $("translateLanguage").addEventListener("change", (e) => {
    state.settings.translateLanguage = e.target.value;
    saveSettings();
    retranslate();
  });
  // 번역 엔진이나 서버를 바꾸면 지금 문장의 번역은 버리고 새 엔진으로 다시 번역
  const changeTranslator = async (change) => {
    if (!(await saveAi(change))) return;
    if (state.current) state.current.translation = null;
    retranslate();
  };
  $("translator").addEventListener("change", (e) => changeTranslator({ translator: e.target.value }));
  $("plamoUrl").addEventListener("change", (e) => changeTranslator({ plamo_url: e.target.value }));
  $("aiProvider").addEventListener("change", (e) => {
    state.imageRead = null;
    saveAi({ provider: e.target.value });
  });
  $("translateOnceBtn").addEventListener("click", translateOnce);
  $("rereadBtn").addEventListener("click", () => rereadImage({ force: true }));
  $("aiKeySave").addEventListener("click", async () => {
    const key = $("aiKey").value.trim();
    if (!key) return;
    if (await saveAi({ api_key: key })) {
      $("aiKey").value = "";
      loadAiModels();
    }
  });
  $("aiKey").addEventListener("keydown", (e) => { if (e.key === "Enter") $("aiKeySave").click(); });
  $("aiKeyClear").addEventListener("click", () => saveAi({ clear_key: true }));
  $("aiModel").addEventListener("change", (e) => saveAi({ model: e.target.value }));
  $("aiModelsLoad").addEventListener("click", loadAiModels);
}

function renderWordTable(lines) {
  const seen = new Set();
  const tbody = $("wordTable");
  tbody.replaceChildren();
  for (const w of lines.flat()) {
    const key = `${w.surface}\u0000${w.reading}`;
    if (!w.has_kanji || seen.has(key)) continue;
    seen.add(key);
    const tr = document.createElement("tr");
    const cells = [w.surface, w.reading, w.lemma !== w.surface ? w.lemma : ""];
    for (const text of cells) {
      const td = document.createElement("td");
      td.textContent = text;
      tr.append(td);
    }
    const td = document.createElement("td");
    td.append(...linkElements(w.links));
    tr.append(td);
    tbody.append(tr);
  }
  $("wordCount").textContent = seen.size ? `${seen.size}개` : "";
  $("wordListEmpty").hidden = seen.size > 0;
  tbody.closest("table").hidden = seen.size === 0;
}

function linkElements(links) {
  return Object.entries(links || {}).map(([name, url]) => {
    const a = document.createElement("a");
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = name;
    return a;
  });
}

function pushHistory(result) {
  state.history.unshift(result);
  state.history.length = Math.min(state.history.length, HISTORY_MAX);
  renderHistory();
}
function renderHistory() {
  const ul = $("history");
  ul.replaceChildren();
  for (const item of state.history) {
    const li = document.createElement("li");
    renderLines(li, item.lines);
    const tr = document.createElement("p");
    tr.className = "translation";
    renderTranslation(tr, item, { anyLanguage: true });  // 지난 문장은 다시 번역하지 않으므로 그때 언어 그대로
    if (!tr.hidden) li.append(tr);
    ul.append(li);
  }
  $("historyEmpty").hidden = state.history.length > 0;
}

// ---------------------------------------------------------------- 단어 카드
function showWordCard(el) {
  const w = el._word;
  state.activeWordEl?.classList.remove("active");
  state.activeWordEl = el;
  el.classList.add("active");
  $("wcSurface").textContent = w.surface;
  $("wcReading").textContent = w.reading;
  $("wcLemma").textContent = w.lemma && w.lemma !== w.surface ? `사전형: ${w.lemma}` : "";
  $("wcLinks").replaceChildren(...linkElements(w.links));
  $("wordCard").hidden = false;
}
function hideWordCard() {
  state.activeWordEl?.classList.remove("active");
  state.activeWordEl = null;
  $("wordCard").hidden = true;
}

// ---------------------------------------------------------------- 서버 통신
function ocrUrl(force) {
  const s = state.settings;
  const q = new URLSearchParams({ engine: s.engine });
  if (s.preEnabled) {
    // 전처리는 엔진과 상관없이 적용. 결과 이미지(preview)를 받아서 오른쪽에 보여줌
    q.set("pre", "1");
    for (const k of PRE_NUMBERS) q.set(k, s[k]);
    for (const k of PRE_FLAGS) q.set(k, s[k] ? "1" : "0");
    for (const k of PRE_CHOICES) q.set(k, s[k]);
    q.set("preview", "1");
  }
  if (force) q.set("force", "1");
  return `/api/ocr?${q}`;
}

async function sendOcr(blob, { force = false, source = "화면" } = {}) {
  state.busy = true;
  state.lastImage = blob;
  const busyTimer = setTimeout(() => setStatus("busy", "인식 중…"), 300);
  let failed = false;
  try {
    const res = await fetch(ocrUrl(force), { method: "POST", body: blob });
    const data = await res.json();
    if (data.error) throw new Error(data.error);
    if (data.unchanged) {
      confirmImageRead();
    } else {
      if (!data.text || data.text !== state.lastOcrText) state.screenSeq++;
      state.lastOcrText = data.text;
      showProcessed(data.preview);
      showResult(data, source);
    }
  } catch (e) {
    failed = true;
    setMeta(`오류: ${e.message}`, true);
  } finally {
    clearTimeout(busyTimer);
    state.busy = false;
    updateActionButtons();
  }
  if (failed) setStatus("error", "오류"); else refreshStatus();
  if (state.rerunPending) rerun();
}

// 엔진/전처리 설정이 바뀌면 같은 화면이라도 다시 인식
function rerun() {
  if (state.busy) {
    state.rerunPending = true;  // 인식이 끝나면 바뀐 설정으로 한 번 더
    return;
  }
  state.rerunPending = false;
  if (state.stream && !state.paused && !$("regionDialog").open) tick();
  else if (state.lastImage) sendOcr(state.lastImage, { force: true, source: "다시 인식" });
}

function showProcessed(b64) {
  const img = $("processedImg");
  if (b64) img.src = `data:image/png;base64,${b64}`;
  else img.removeAttribute("src");
  updatePreview();
}

// 캡처 영역 칸: 전처리를 켰으면 OCR에 실제로 들어간 이미지(전처리 결과)를, 아니면 캡처한 원본을 보여줌
function updatePreview() {
  const preOn = state.settings.preEnabled;
  const hasProcessed = $("processedImg").hasAttribute("src");
  const showProcessedImg = preOn && hasProcessed && state.previewView === "processed";
  $("viewSwitch").hidden = !preOn;
  for (const btn of $("viewSwitch").querySelectorAll(".seg")) {
    const on = btn.dataset.view === state.previewView;
    btn.classList.toggle("on", on);
    btn.setAttribute("aria-pressed", String(on));
  }
  $("preview").classList.toggle("show-processed", showProcessedImg);
  $("processedImg").hidden = !showProcessedImg;
  $("previewEmpty").hidden = showProcessedImg || $("previewCanvas").classList.contains("on");
}

// ---------------------------------------------------------------- 화면 공유
async function toggleShare() {
  if (state.stream) return stopShare();
  if (!navigator.mediaDevices?.getDisplayMedia) {
    setMeta("이 브라우저는 화면 공유를 지원하지 않습니다. Chrome, Edge 같은 Chromium 계열 브라우저 최신 버전에서 열어 주세요.", true);
    return;
  }
  try {
    // cursor: "never" → 마우스 커서를 영상에 그리지 않도록 요청. 지원하지 않는 환경에서는 무시되고 커서가 함께 찍힘
    state.stream = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 5, cursor: "never" }, audio: false });
  } catch (e) {
    if (e.name !== "NotAllowedError") setMeta(`화면 공유를 시작하지 못했습니다: ${e.message}`, true);
    return;
  }
  const video = $("video");
  video.srcObject = state.stream;
  const track = state.stream.getVideoTracks()[0];
  track.addEventListener("ended", stopShare);
  $("cursorNote").hidden = track.getSettings().cursor === "never";
  await video.play();
  await waitForFrame(video);

  state.region = null;
  state.paused = false;
  $("shareBtn").textContent = "공유 중지";
  $("regionBtn").disabled = false;
  $("pauseBtn").disabled = false;
  $("pauseBtn").textContent = "일시정지";
  refreshStatus();
  startTicker();
  openRegionDialog();
}

function waitForFrame(video) {
  return new Promise((resolve) => {
    if (video.videoWidth) return resolve();
    video.addEventListener("loadedmetadata", () => resolve(), { once: true });
  });
}

function stopShare() {
  state.stream?.getTracks().forEach((t) => t.stop());
  state.stream = null;
  confirmImageRead();  // 더 캡처하지 않으므로 기다리던 문장은 바로 읽음
  $("video").srcObject = null;
  stopTicker();
  $("shareBtn").textContent = "화면 공유 시작";
  $("regionBtn").disabled = true;
  $("pauseBtn").disabled = true;
  $("cursorNote").hidden = true;
  $("previewCanvas").classList.remove("on");
  updatePreview();
  if ($("regionDialog").open) $("regionDialog").close();
  refreshStatus();
}

function togglePause() {
  state.paused = !state.paused;
  if (state.paused) confirmImageRead();
  $("pauseBtn").textContent = state.paused ? "다시 시작" : "일시정지";
  refreshStatus();
}

// 일반 setInterval은 창이 가려지면 브라우저가 느리게 돌리므로, Worker 타이머로 주기를 맞춤
function startTicker() {
  stopTicker();
  const src = "let t; onmessage = (e) => { clearInterval(t); t = setInterval(() => postMessage(0), e.data); };";
  state.ticker = new Worker(URL.createObjectURL(new Blob([src], { type: "text/javascript" })));
  state.ticker.onmessage = tick;
  state.ticker.postMessage(Number(state.settings.interval));
}
function stopTicker() {
  state.ticker?.terminate();
  state.ticker = null;
}

function currentRegion(video) {
  return state.region || { x: 0, y: 0, w: video.videoWidth, h: video.videoHeight };
}

function grabRegion() {
  const video = $("video");
  if (!video.videoWidth) return null;
  const r = currentRegion(video);
  const canvas = $("previewCanvas");
  canvas.width = r.w;
  canvas.height = r.h;
  canvas.getContext("2d").drawImage(video, r.x, r.y, r.w, r.h, 0, 0, r.w, r.h);
  canvas.classList.add("on");
  updatePreview();
  return canvas;
}

function tick() {
  if (!state.stream || state.paused || state.busy || $("regionDialog").open) return;
  const canvas = grabRegion();
  if (!canvas) return;
  state.busy = true;  // toBlob이 끝나기 전에 다음 주기가 겹치지 않도록
  canvas.toBlob((blob) => {
    if (!blob) { state.busy = false; return; }
    // 페이지를 새로 열었으면 서버가 기억하는 이전 화면과 같더라도 처음 한 번은 인식
    sendOcr(blob, { source: "화면", force: !state.lastImage });
  }, "image/png");
}

// ---------------------------------------------------------------- 영역 선택
const sel = { frame: null, start: null, rect: null };

function openRegionDialog() {
  const video = $("video");
  if (!video.videoWidth) return;
  const frame = document.createElement("canvas");
  frame.width = video.videoWidth;
  frame.height = video.videoHeight;
  frame.getContext("2d").drawImage(video, 0, 0);
  sel.frame = frame;
  sel.rect = state.region ? { ...state.region } : null;
  sel.start = null;
  const canvas = $("regionCanvas");
  canvas.width = frame.width;
  canvas.height = frame.height;
  drawRegion();
  $("regionOk").disabled = !sel.rect;
  $("regionDialog").showModal();
}

function drawRegion() {
  const canvas = $("regionCanvas");
  const ctx = canvas.getContext("2d");
  ctx.drawImage(sel.frame, 0, 0);
  if (!sel.rect) return;
  const { x, y, w, h } = sel.rect;
  ctx.fillStyle = "rgba(0,0,0,0.55)";
  ctx.fillRect(0, 0, canvas.width, y);
  ctx.fillRect(0, y + h, canvas.width, canvas.height - y - h);
  ctx.fillRect(0, y, x, h);
  ctx.fillRect(x + w, y, canvas.width - x - w, h);
  ctx.strokeStyle = "#ff5a3c";
  ctx.lineWidth = Math.max(2, canvas.width / 600);
  ctx.strokeRect(x, y, w, h);
}

function canvasPoint(e) {
  const canvas = $("regionCanvas");
  const b = canvas.getBoundingClientRect();
  return {
    x: Math.round(Math.min(Math.max(e.clientX - b.left, 0), b.width) * canvas.width / b.width),
    y: Math.round(Math.min(Math.max(e.clientY - b.top, 0), b.height) * canvas.height / b.height),
  };
}

function bindRegionEvents() {
  const canvas = $("regionCanvas");
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    sel.start = canvasPoint(e);
    sel.rect = null;
    drawRegion();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!sel.start) return;
    const p = canvasPoint(e);
    sel.rect = {
      x: Math.min(sel.start.x, p.x), y: Math.min(sel.start.y, p.y),
      w: Math.abs(p.x - sel.start.x), h: Math.abs(p.y - sel.start.y),
    };
    drawRegion();
  });
  canvas.addEventListener("pointerup", () => {
    sel.start = null;
    // 너무 작은 클릭(드래그 실수)은 선택으로 치지 않음
    if (sel.rect && (sel.rect.w < 10 || sel.rect.h < 10)) sel.rect = null;
    drawRegion();
    $("regionOk").disabled = !sel.rect;
  });
  $("regionOk").addEventListener("click", () => applyRegion(sel.rect));
  $("regionAll").addEventListener("click", () => applyRegion(null));
  $("regionCancel").addEventListener("click", () => $("regionDialog").close());
}

function applyRegion(rect) {
  state.region = rect;
  $("regionDialog").close();
  tick();
}

// ---------------------------------------------------------------- 이미지 직접 입력 (파일 / 붙여넣기 / 끌어다 놓기)
function readImageFile(file, source) {
  if (!file || !file.type.startsWith("image/")) return;
  // 화면 공유 중이면 다음 캡처가 이 결과를 덮어쓰지 않도록 일시정지
  if (state.stream && !state.paused) togglePause();
  const img = new Image();
  img.onload = () => {
    const canvas = $("previewCanvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    canvas.getContext("2d").drawImage(img, 0, 0);
    canvas.classList.add("on");
    updatePreview();
    URL.revokeObjectURL(img.src);
  };
  img.src = URL.createObjectURL(file);
  sendOcr(file, { force: true, source });
}

function bindImageInput() {
  $("openBtn").addEventListener("click", () => $("fileInput").click());
  $("fileInput").addEventListener("change", (e) => {
    readImageFile(e.target.files[0], "파일");
    e.target.value = "";
  });
  document.addEventListener("paste", (e) => {
    const item = [...(e.clipboardData?.items || [])].find((i) => i.type.startsWith("image/"));
    if (item) {
      e.preventDefault();
      readImageFile(item.getAsFile(), "붙여넣기");
    }
  });
  let dragDepth = 0;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  document.addEventListener("dragenter", (e) => { if (hasFiles(e)) { dragDepth++; $("dropHint").hidden = false; } });
  document.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; $("dropHint").hidden = true; } });
  document.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  document.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    $("dropHint").hidden = true;
    readImageFile(e.dataTransfer.files[0], "파일");
  });
}

// ---------------------------------------------------------------- 설정 UI
function applySettingsToUi() {
  const s = state.settings;
  document.documentElement.style.setProperty("--reader-size", `${s.fontSize}px`);
  $("fontSizeOut").textContent = `${s.fontSize}px`;
  document.body.classList.toggle("no-furigana", !s.showFurigana);
  document.body.classList.toggle("no-word-list", !s.showWordList);
  $("preBox").classList.toggle("on", s.preEnabled);
  for (const k of [...PRE_NUMBERS, ...PRE_FLAGS, ...PRE_CHOICES]) $(k).disabled = !s.preEnabled;
  for (const k of PRE_NUMBERS) document.querySelector(`output[data-for="${k}"]`).textContent = s[k];
  $("textColorOut").textContent = s.text_color;
  $("pickColorBtn").disabled = !s.preEnabled;
  // 세부 값은 그 단계를 켰을 때만 보임 (data-needs="denoise" 또는 "binarize:fixed" 형태)
  for (const el of document.querySelectorAll("[data-needs]")) {
    const [key, value] = el.dataset.needs.split(":");
    el.hidden = value === undefined ? !s[key] : s[key] !== value;
  }
  if (!s.preEnabled) showProcessed(null); else updatePreview();
}

function bindSettings() {
  const s = state.settings;
  const engineSel = $("engine");
  for (const name of state.config.engines) {
    const ok = state.config.available?.[name] !== false;
    const opt = new Option(ok ? name : `${name} (미설치)`, name);
    opt.disabled = !ok;
    engineSel.append(opt);
  }
  // 저장된 엔진이 없어졌거나 설치되어 있지 않으면 기본 엔진(첫 번째)으로
  if (!state.config.engines.includes(s.engine) || state.config.available?.[s.engine] === false) {
    s.engine = state.config.engines[0];
  }

  engineSel.value = s.engine;
  $("interval").value = String(s.interval);
  $("fontSize").value = s.fontSize;
  $("showFurigana").checked = s.showFurigana;
  $("showWordList").checked = s.showWordList;
  $("preEnabled").checked = s.preEnabled;
  for (const k of PRE_NUMBERS) $(k).value = s[k];
  for (const k of PRE_FLAGS) $(k).checked = s[k];
  for (const k of PRE_CHOICES) $(k).value = s[k];

  const update = (key, value, { again = false } = {}) => {
    s[key] = value;
    saveSettings();
    applySettingsToUi();
    if (again) rerun();
  };
  engineSel.addEventListener("change", () => update("engine", engineSel.value, { again: true }));
  $("interval").addEventListener("change", (e) => {
    update("interval", Number(e.target.value));
    if (state.ticker) state.ticker.postMessage(s.interval);
  });
  $("fontSize").addEventListener("input", (e) => update("fontSize", Number(e.target.value)));
  $("showFurigana").addEventListener("change", (e) => update("showFurigana", e.target.checked));
  $("showWordList").addEventListener("change", (e) => update("showWordList", e.target.checked));
  $("preEnabled").addEventListener("change", (e) => update("preEnabled", e.target.checked, { again: true }));
  for (const k of PRE_FLAGS) $(k).addEventListener("change", (e) => update(k, e.target.checked, { again: true }));
  for (const k of PRE_CHOICES) $(k).addEventListener("change", (e) => update(k, e.target.value, { again: true }));
  for (const k of PRE_NUMBERS) {
    // 슬라이더를 끄는 동안은 숫자만 갱신하고, 손을 뗐을 때 다시 인식
    $(k).addEventListener("input", (e) => update(k, Number(e.target.value)));
    $(k).addEventListener("change", () => rerun());
  }
  applySettingsToUi();
}

// ---------------------------------------------------------------- 글자 색 고르기
// "화면에서 고르기"를 누른 뒤 캡처 영역(원본) 이미지를 클릭하면 그 픽셀 색을 글자 색으로 지정
function setPicking(on) {
  state.pickingColor = on;
  $("pickColorBtn").classList.toggle("active", on);
  $("pickColorBtn").textContent = on ? "클릭해서 고르기… (취소)" : "화면에서 고르기";
  $("preview").classList.toggle("picking", on);
  if (on) state.previewView = "raw";  // 전처리 결과가 아니라 원본 색에서 골라야 함
  updatePreview();
}

// 미리보기는 축소되어 보여서 가는 글자를 정확히 찍기 어려움.
// 그래서 클릭한 곳 주변(radius) 픽셀 중 배경색(이미지에서 가장 흔한 색)과 가장 다른 색을 글자 색으로 고름
function pickTextColor(canvas, x, y, radius) {
  const ctx = canvas.getContext("2d");
  const all = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  const counts = new Map();
  const step = Math.max(1, Math.floor(all.length / 4 / 20000)) * 4;
  let bg = [0, 0, 0], best = 0;
  for (let i = 0; i < all.length; i += step) {
    const key = (all[i] >> 3) << 10 | (all[i + 1] >> 3) << 5 | (all[i + 2] >> 3);
    const n = (counts.get(key) || 0) + 1;
    counts.set(key, n);
    if (n > best) { best = n; bg = [all[i], all[i + 1], all[i + 2]]; }
  }
  const x0 = Math.max(0, x - radius), y0 = Math.max(0, y - radius);
  const w = Math.min(canvas.width, x + radius + 1) - x0, h = Math.min(canvas.height, y + radius + 1) - y0;
  const area = ctx.getImageData(x0, y0, w, h).data;
  let pick = [area[0], area[1], area[2]], far = -1;
  for (let i = 0; i < area.length; i += 4) {
    const d = Math.max(Math.abs(area[i] - bg[0]), Math.abs(area[i + 1] - bg[1]), Math.abs(area[i + 2] - bg[2]));
    if (d > far) { far = d; pick = [area[i], area[i + 1], area[i + 2]]; }
  }
  return pick;
}

function bindColorPicker() {
  $("pickColorBtn").addEventListener("click", () => {
    if (!$("previewCanvas").classList.contains("on")) {
      setMeta("먼저 화면 공유를 시작하거나 이미지를 열어 주세요.", true);
      return;
    }
    setPicking(!state.pickingColor);
  });
  $("previewCanvas").addEventListener("click", (e) => {
    if (!state.pickingColor) return;
    const canvas = $("previewCanvas");
    const b = canvas.getBoundingClientRect();
    const x = Math.min(canvas.width - 1, Math.floor((e.clientX - b.left) * canvas.width / b.width));
    const y = Math.min(canvas.height - 1, Math.floor((e.clientY - b.top) * canvas.height / b.height));
    const [r, g, bl] = pickTextColor(canvas, x, y, Math.ceil(canvas.width / b.width) * 2);
    const hex = "#" + [r, g, bl].map((v) => v.toString(16).padStart(2, "0")).join("");
    $("text_color").value = hex;
    state.settings.text_color = hex;
    state.settings.color_filter = true;
    $("color_filter").checked = true;
    saveSettings();
    setPicking(false);
    state.previewView = "processed";  // 고른 색으로 추출한 결과를 바로 보여줌
    applySettingsToUi();
    rerun();
  });
}

// ---------------------------------------------------------------- 시작
async function init() {
  loadSettings();
  try {
    state.config = await (await fetch("/api/config")).json();
  } catch {
    setStatus("error", "서버 연결 끊김");
    setMeta("서버에 연결할 수 없습니다. 터미널에서 python main.py가 실행 중인지 확인해 주세요.", true);
    return;
  }
  bindSettings();
  bindRegionEvents();
  bindImageInput();

  $("shareBtn").addEventListener("click", toggleShare);
  $("regionBtn").addEventListener("click", openRegionDialog);
  $("pauseBtn").addEventListener("click", togglePause);
  $("clearHistory").addEventListener("click", () => { state.history = []; renderHistory(); });
  $("wcClose").addEventListener("click", hideWordCard);
  bindColorPicker();
  bindAi();
  bindOverlay();
  $("viewSwitch").addEventListener("click", (e) => {
    const btn = e.target.closest(".seg");
    if (!btn) return;
    state.previewView = btn.dataset.view;
    updatePreview();
  });

  // 문장/기록 안의 한자 단어를 누르면 단어 카드(읽기·사전형·사전 링크) 표시
  const onWord = (e) => {
    const el = e.target.closest(".kw");
    if (!el) return;
    if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    if (el === state.activeWordEl) hideWordCard(); else showWordCard(el);
  };
  for (const id of ["sentence", "history"]) {
    $(id).addEventListener("click", onWord);
    $(id).addEventListener("keydown", onWord);
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideWordCard(); });

  renderWordTable([]);
  renderHistory();
  refreshStatus();
}

init();
