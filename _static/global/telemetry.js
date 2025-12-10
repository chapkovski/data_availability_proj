// Simple telemetry helper to log user interaction signals on the Trade page.
class TelemetryCollector {
  constructor(meta = {}) {
    this.meta = meta;
    this.events = [];
    this.boundHandlers = [];
    this.lastEvent = null;
    this.dedupeMs = 500;
    this.windowFocused = document.hasFocus();
  }

  record(type, detail = {}) {
    const now = Date.now();
    if (
      this.lastEvent &&
      this.lastEvent.type === type &&
      JSON.stringify(this.lastEvent.detail) === JSON.stringify(detail) &&
      now - this.lastEvent.timestamp < this.dedupeMs
    ) {
      return;
    }

    const entry = {
      type,
      detail,
      meta: this.meta,
      ts: new Date().toISOString(),
    };
    this.lastEvent = { type, detail, timestamp: now };
    this.events.push(entry);
    // Keep a small rolling buffer available for debugging in DevTools
    if (this.events.length > 2000) {
      this.events.shift();
    }
  }

  on(event, target, handler, opts) {
    target.addEventListener(event, handler, opts);
    this.boundHandlers.push([event, target, handler, opts]);
  }

  attach() {
    this.on('visibilitychange', document, () => {
      this.record('visibilitychange', { state: document.visibilityState });
    });

    this.on('focus', window, (e) => {
      if (e.target !== window) return; // ignore element-level focus
      if (!this.windowFocused) {
        this.windowFocused = true;
        this.record('window-focus');
      }
    });
    this.on('blur', window, (e) => {
      if (e.target !== window) return; // ignore element-level blur
      if (this.windowFocused) {
        this.windowFocused = false;
        this.record('window-blur');
      }
    });

    this.on('contextmenu', document, (e) => {
      this.record('contextmenu', { x: e.clientX, y: e.clientY, target: e.target?.tagName });
    });

    this.on('pointerdown', document, (e) => {
      if (e.button === 2) {
        this.record('right-click', { x: e.clientX, y: e.clientY, target: e.target?.tagName });
      }
    });

    const selectionHasImage = () => {
      const sel = window.getSelection && window.getSelection();
      if (!sel || sel.rangeCount === 0) return false;
      const range = sel.getRangeAt(0).cloneContents();
      return !!range.querySelector && !!range.querySelector('img');
    };

    const handleClipboard = (e, kind) => {
      const data = e.clipboardData;
      const types = Array.from(data?.types || []);
      const items = Array.from(data?.items || []);
      const hasImage =
        items.some((i) => i.type && i.type.startsWith('image/')) ||
        types.some((t) => t.startsWith('image/')) ||
        selectionHasImage();
      const hasFiles =
        (data && data.files && data.files.length > 0) ||
        items.some((i) => i.kind === 'file') ||
        types.includes('Files');
      this.record(kind, { types, hasImage, hasFiles });
    };

    this.on('copy', document, (e) => handleClipboard(e, 'copy'));
    this.on('cut', document, (e) => handleClipboard(e, 'cut'));
    this.on('paste', document, (e) => handleClipboard(e, 'paste'));
  }
}

export function startTelemetry(meta = {}) {
  const collector = new TelemetryCollector(meta);
  collector.attach();
  return collector;
}
