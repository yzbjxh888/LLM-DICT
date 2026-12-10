/* 甲方案：网页自画标签行。输入框与标签（含红叉）同处顶栏一行。
 * 由三页 qtFeed 调用 window.renderTabstrip(data.tabs)。
 * 切/关通过 bridge.switchTab/closeTab → Qt 会话切换/关闭。
 */
(function () {
  function callHost(fn) {
    if (window.bridge) { fn(window.bridge); }
    else if (window.__hostWaiters) { window.__hostWaiters.push(fn); }
  }
  window.renderTabstrip = function (tabs) {
    var host = document.getElementById('tabstrip');
    if (!host || !Array.isArray(tabs)) { return; }
    host.innerHTML = '';
    tabs.forEach(function (t) {
      var item = document.createElement('span');
      item.className = 'tab-chip' + (t.active ? ' is-active' : '');
      item.dataset.sid = String(t.id);

      var label = document.createElement('button');
      label.type = 'button';
      label.className = 'tab-label';
      label.textContent = String(t.label || '查询');
      label.title = label.textContent;
      label.onclick = function () {
        callHost(function (b) { b.switchTab(Number(t.id)); });
      };

      var close = document.createElement('button');
      close.type = 'button';
      close.className = 'tab-close';
      close.title = '关闭这个标签';
      // 内部硬编码 SVG（无外部输入），仅套用与顶栏关窗×同款描边图标。
      close.innerHTML = '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" '
        + 'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
        + 'stroke-linejoin="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      close.onclick = function (ev) {
        if (ev && ev.stopPropagation) { ev.stopPropagation(); }
        callHost(function (b) { b.closeTab(Number(t.id)); });
      };

      item.appendChild(label);
      item.appendChild(close);
      host.appendChild(item);
    });
    document.body.dataset.tabcount = String(tabs.length);
  };

  // 无框窗口：顶栏拖动条按住时调 Qt 原生 startSystemMove（不让 Chromium 吃事件）。
  // 绑定在 document 上做事件委托，三页共用本脚本、无需各页重复绑定。
  document.addEventListener('mousedown', function (ev) {
    var handle = ev.target && ev.target.closest
      ? ev.target.closest('#drag-handle') : null;
    if (!handle) { return; }
    ev.preventDefault();
    if (window.bridge) { window.bridge.dragWindow(); }
    else if (window.__hostWaiters) {
      window.__hostWaiters.push(function (b) { b.dragWindow(); });
    }
  });

  // 无框窗口四边/四角缩放：mousedown 交给 Qt 原生 startSystemResize。
  // 手势委托在 document 上，三页共用本脚本、无需各页重复绑定。
  document.addEventListener('mousedown', function (ev) {
    var edge = ev.target && ev.target.closest
      ? ev.target.closest('[data-resize-edge]') : null;
    if (!edge) { return; }
    ev.preventDefault();
    var dir = edge.getAttribute('data-resize-edge');
    if (window.bridge) { window.bridge.resizeWindow(dir); }
    else if (window.__hostWaiters) {
      window.__hostWaiters.push(function (b) { b.resizeWindow(dir); });
    }
  });
})();
