// Material 把 Mermaid 畫在 closed shadow root 裡，extra.css 碰不到。
// 在 shadow root 建立時塞一張 stylesheet，讓箭頭頭顏色吃 --notes-arrowhead-color（定義在 extra.css）。
(() => {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(`
    marker path {
      fill: var(--notes-arrowhead-color) !important;
      stroke: var(--notes-arrowhead-color) !important;
    }
  `);
  const attach = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (init) {
    const root = attach.call(this, init);
    if (this.classList.contains("mermaid")) {
      root.adoptedStyleSheets = [...root.adoptedStyleSheets, sheet];
    }
    return root;
  };
})();
