/* Added by the builder: stretch the app over the whole screen and show script errors. */
(function () {
  window.addEventListener("error", function (e) {
    if (!e.message) return;
    var d = document.createElement("div");
    d.style.cssText = "position:fixed;left:0;right:0;bottom:0;background:#b00020;color:#fff;font:12px sans-serif;padding:8px;z-index:99999";
    d.textContent = "Error: " + e.message + " (line " + e.lineno + ")";
    d.onclick = function () { d.remove(); };
    document.body.appendChild(d);
  });
  function shown(parent) {
    return Array.prototype.filter.call(parent.children, function (el) {
      var s = getComputedStyle(el);
      return !/^(SCRIPT|STYLE|LINK)$/.test(el.tagName) && s.display !== "none" && s.position !== "fixed" && s.position !== "absolute";
    });
  }
  function set(el, styles) {
    for (var k in styles) el.style.setProperty(k, styles[k], "important");
  }
  window.addEventListener("load", function () {
    if (document.querySelector("canvas")) return;
    var body = document.body, root = body, kids = shown(body);
    set(document.documentElement, { width: "100%", "min-height": "100%", margin: "0", padding: "0" });
    set(body, { margin: "0", width: "100%", "min-height": "100vh", "box-sizing": "border-box" });
    if (!kids.length) return;
    if (kids.length === 1) {
      root = kids[0];
      set(body, { display: "block", padding: "0" });
      set(root, { width: "100%", "max-width": "none", "min-height": "100vh", margin: "0", "border-radius": "0", "box-sizing": "border-box" });
      kids = shown(root);
    }
    if (!kids.length) return;
    var main = kids.reduce(function (a, b) { return b.offsetHeight > a.offsetHeight ? b : a; });
    set(root, { display: "flex", "flex-direction": "column", "align-items": "stretch" });
    set(main, { flex: "1 0 auto" });
    if (getComputedStyle(main).display === "grid") set(main, { "grid-auto-rows": "1fr", "align-content": "stretch" });
    // a keypad nested deeper (under a header or tabs) is stretched down to the bottom too
    Array.prototype.forEach.call(body.querySelectorAll("*"), function (grid) {
      if (getComputedStyle(grid).display !== "grid" || grid.querySelectorAll(":scope > button").length < 9) return;
      if (grid.offsetHeight === 0 || grid.getBoundingClientRect().bottom > innerHeight * 0.92) return;
      set(grid, { "grid-auto-rows": "1fr", "align-content": "stretch" });
      Array.prototype.forEach.call(grid.children, function (b) { set(b, { height: "auto", "align-self": "stretch" }); });
      for (var el = grid; el !== body; el = el.parentElement) {
        set(el.parentElement, { display: "flex", "flex-direction": "column", "align-items": "stretch" });
        set(el, { flex: "1 0 auto" });
      }
    });
  });
})();
