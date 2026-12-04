(() => {
  "use strict";

  if (window.__ktmTypingHelperLoaded) return;
  window.__ktmTypingHelperLoaded = true;

  const BRIDGE = "http://127.0.0.1:8765";
  const host = document.createElement("div");
  host.id = "ktm-typing-helper";
  host.style.cssText = "all:initial;position:fixed!important;right:18px!important;bottom:18px!important;z-index:999999!important;";
  (document.documentElement || document.body).appendChild(host);

  const shadow = host.attachShadow({ mode: "open" });
  const stylesheet = document.createElement("link");
  stylesheet.rel = "stylesheet";
  stylesheet.href = chrome.runtime.getURL("styles.css");
  shadow.appendChild(stylesheet);

  const widget = document.createElement("section");
  widget.className = "widget";
  widget.innerHTML = `
    <div class="status" data-state="ready" aria-live="polite"><span class="dot"></span><span data-status-text>Ready</span></div>
    <label class="speed"><span>Target WPM</span><input data-wpm type="range" min="60" max="220" value="135" aria-label="Target WPM"><output data-wpm-value>135</output></label>
    <button type="button" data-toggle>Start</button>`;
  shadow.appendChild(widget);

  const status = widget.querySelector(".status");
  const statusText = widget.querySelector("[data-status-text]");
  const button = widget.querySelector("[data-toggle]");
  const slider = widget.querySelector("[data-wpm]");
  const wpmValue = widget.querySelector("[data-wpm-value]");
  let running = false;
  let runToken = 0;
  let completedNode = null;
  let completedText = "";

  slider.addEventListener("input", () => { wpmValue.value = slider.value; });
  button.addEventListener("click", () => running ? stop("Ready") : start());

  function setStatus(label, state) {
    statusText.textContent = label;
    status.dataset.state = state;
  }

  function isVisible(element) {
    if (!element || !element.isConnected || element.getClientRects().length === 0) return false;
    const style = getComputedStyle(element);
    return style.display !== "none" && style.visibility !== "hidden" && Number(style.opacity) !== 0;
  }

  function resultScreenVisible() {
    const selectors = ["#result", ".result-screen", ".test-result", ".test-results", ".game-results", "[data-testid*='result']"];
    return selectors.some((selector) => [...document.querySelectorAll(selector)].some(isVisible));
  }

  function findTypingInput() {
    const selectors = ["#wordsInput", "input#wordsInput", "textarea#wordsInput", "#typing-input", "input[type='text']", "textarea"];
    for (const selector of selectors) {
      const input = [...document.querySelectorAll(selector)].find((node) => !host.contains(node) && !node.disabled && !node.readOnly);
      if (input) return input;
    }
    const active = document.activeElement;
    return active instanceof HTMLInputElement || active instanceof HTMLTextAreaElement ? active : null;
  }

  function focusTypingInput() {
    const input = findTypingInput();
    if (input) {
      try { input.focus({ preventScroll: true }); } catch { input.focus(); }
    }
    return input;
  }

  function visibleWords() {
    const roots = [document.querySelector("#words"), document.querySelector(".typing-area"), document.querySelector("[data-typing-area]"), document.querySelector(".words")].filter(Boolean);
    const result = [];
    for (const root of roots) {
      for (const word of root.querySelectorAll(".word, [data-word]")) {
        if (isVisible(word) && !result.includes(word)) result.push(word);
      }
    }
    return result;
  }

  function readLetters(word) {
    const nodes = [...word.querySelectorAll("letter, .letter")];
    if (nodes.length) {
      return nodes.map((node) => ({
        text: (node.textContent || node.getAttribute("data-char") || "").trim(),
        typed: node.classList.contains("correct") || node.classList.contains("incorrect") || node.dataset.state === "correct" || node.dataset.state === "incorrect"
      })).filter((letter) => letter.text.length > 0);
    }
    const text = (word.getAttribute("data-word") || word.textContent || "").replace(/\s+/g, "").trim();
    return [...text].map((character) => ({ text: character, typed: false }));
  }

  function activeWord() {
    const words = visibleWords();
    if (!words.length) return null;
    const word = words.find((node) => node.classList.contains("active") || node.getAttribute("aria-current") === "true") ||
      words.find((node) => readLetters(node).some((letter) => !letter.typed));
    if (!word) return null;
    const letters = readLetters(word);
    return { node: word, fullText: letters.map((letter) => letter.text).join(""), remaining: letters.filter((letter) => !letter.typed).map((letter) => letter.text).join("") };
  }

  async function request(path, body) {
    const options = { method: body === undefined ? "GET" : "POST", mode: "cors", credentials: "omit", cache: "no-store" };
    if (body !== undefined) {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(`${BRIDGE}${path}`, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.ok === false) throw new Error(payload.error || `Bridge returned HTTP ${response.status}`);
    return payload;
  }

  function reportBridgeOffline() {
    running = false;
    runToken += 1;
    button.textContent = "Start";
    delete button.dataset.running;
    setStatus("Bridge Offline - Run python bridge_server.py", "offline");
    request("/stop").catch(() => {});
  }

  function start() {
    if (running) return;
    const input = focusTypingInput();
    if (!input) {
      setStatus("Typing input not found", "offline");
      return;
    }
    running = true;
    button.textContent = "Stop";
    button.dataset.running = "true";
    setStatus("Connecting...", "typing");
    completedNode = null;
    completedText = "";
    const token = ++runToken;
    request("/health").then(() => {
      if (!running || token !== runToken) return;
      setStatus("Typing...", "typing");
      return typeLoop(token);
    }).catch((error) => {
      console.warn("KTM bridge unavailable:", error);
      if (running && token === runToken) reportBridgeOffline();
    });
  }

  function stop(label = "Ready", finished = false) {
    if (!running) return;
    running = false;
    runToken += 1;
    button.textContent = "Start";
    delete button.dataset.running;
    setStatus(label, finished ? "finished" : "ready");
    request("/stop").catch(() => {});
  }

  const sleep = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

  async function typeLoop(token) {
    let emptyReads = 0;
    while (running && token === runToken) {
      if (resultScreenVisible()) {
        stop("Finished", true);
        return;
      }
      const state = activeWord();
      if (!state) {
        if (++emptyReads >= 3) {
          stop("Finished", true);
          return;
        }
        await sleep(100);
        continue;
      }
      emptyReads = 0;

      if (state.node === completedNode && state.fullText === completedText) {
        await sleep(60);
        continue;
      }
      if (!state.remaining) {
        await sleep(60);
        continue;
      }

      setStatus(`Typing ${state.remaining}...`, "typing");
      try {
        await request("/type", { word: state.remaining, wpm: Number(slider.value), add_space: true });
      } catch (error) {
        console.error("KTM bridge typing failed:", error);
        if (running && token === runToken) reportBridgeOffline();
        return;
      }
      if (!running || token !== runToken) return;
      completedNode = state.node;
      completedText = state.fullText;
      setStatus("Typing...", "typing");
      // Do not resend the same DOM word while the page is processing the OS keystrokes.
      await sleep(35);
    }
  }

  document.addEventListener("keydown", (event) => {
    if (event.target instanceof Element && host.contains(event.target)) return;
    if (event.key === "F8") {
      event.preventDefault();
      running ? stop("Ready") : start();
    } else if (event.key === "Escape" && running) {
      event.preventDefault();
      stop("Ready");
    }
  }, true);
})();
