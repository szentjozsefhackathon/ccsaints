(function () {
  "use strict";

  function openDialogFromId(id) {
    var el = document.getElementById(id);
    if (el && typeof el.showModal === "function" && !el.open) {
      el.showModal();
    }
  }

  function openFromHash() {
    var hash = window.location.hash.replace("#", "");
    if (hash.indexOf("dlg-") === 0) {
      openDialogFromId(hash);
    }
  }

  function fallbackCopy(textarea, done) {
    textarea.select();
    try {
      document.execCommand("copy");
      done();
    } catch (err) {
      /* clipboard unsupported in this browser */
    }
  }

  function handleCopy(button) {
    var targetId = button.getAttribute("data-copy");
    var textarea = document.getElementById(targetId);
    if (!textarea) return;
    var original = button.textContent;
    var done = function () {
      button.textContent = "Copied";
      setTimeout(function () {
        button.textContent = original;
      }, 2000);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(textarea.value).then(done, function () {
        fallbackCopy(textarea, done);
      });
    } else {
      fallbackCopy(textarea, done);
    }
  }

  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[data-open]");
    if (opener) {
      openDialogFromId(opener.getAttribute("data-open"));
      return;
    }

    var closer = event.target.closest("[data-close]");
    if (closer) {
      var dialog = closer.closest("dialog");
      if (dialog) dialog.close();
      return;
    }

    var copyBtn = event.target.closest(".copy-btn");
    if (copyBtn) {
      handleCopy(copyBtn);
      return;
    }

    if (event.target.tagName === "DIALOG") {
      var rect = event.target.getBoundingClientRect();
      var inside =
        rect.top <= event.clientY &&
        event.clientY <= rect.top + rect.height &&
        rect.left <= event.clientX &&
        event.clientX <= rect.left + rect.width;
      if (!inside) event.target.close();
    }
  });

  window.addEventListener("hashchange", openFromHash);
  document.addEventListener("DOMContentLoaded", openFromHash);
})();
