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

  // Lowercase and strip accents, so "istvan" finds "István".
  function normalize(text) {
    return text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  var MAX_SUGGESTIONS = 8;

  // Search box: filters the cards of a grid as the visitor types (every word typed must occur in the
  // card's text) and offers a dropdown of matching names as soon as one character is typed.
  function initSearch() {
    var boxes = document.querySelectorAll(".search[data-search-for]");
    Array.prototype.forEach.call(boxes, function (box) {
      var grid = document.getElementById(box.getAttribute("data-search-for"));
      var input = box.querySelector(".search__input");
      var list = box.querySelector(".search__options");
      if (!grid || !input || !list) return;
      var empty = document.getElementById("empty-" + grid.id);
      var cards = Array.prototype.slice.call(grid.querySelectorAll("[data-search]"));
      var cardIndex = cards.map(function (card) {
        return normalize(card.getAttribute("data-search"));
      });
      var options = Array.prototype.slice.call(list.querySelectorAll("[role=option]"));
      var optionIndex = options.map(function (option) {
        return normalize(option.getAttribute("data-match"));
      });
      var active = -1;

      function words() {
        return normalize(input.value).split(/\s+/).filter(Boolean);
      }

      function matches(text, wanted) {
        return wanted.every(function (word) {
          return text.indexOf(word) !== -1;
        });
      }

      function filterCards() {
        var wanted = words();
        var shown = 0;
        cards.forEach(function (card, i) {
          var match = matches(cardIndex[i], wanted);
          card.hidden = !match;
          if (match) shown += 1;
        });
        if (empty) empty.hidden = shown !== 0;
      }

      function visibleOptions() {
        return options.filter(function (option) {
          return !option.hidden;
        });
      }

      function clearHighlight() {
        active = -1;
        options.forEach(function (option) {
          option.classList.remove("is-active");
          option.setAttribute("aria-selected", "false");
        });
        input.removeAttribute("aria-activedescendant");
      }

      function highlight(next) {
        var visible = visibleOptions();
        if (!visible.length) return;
        active = ((next % visible.length) + visible.length) % visible.length;
        visible.forEach(function (option, i) {
          var on = i === active;
          option.classList.toggle("is-active", on);
          option.setAttribute("aria-selected", on ? "true" : "false");
          if (on) {
            input.setAttribute("aria-activedescendant", option.id);
            option.scrollIntoView({ block: "nearest" });
          }
        });
      }

      function closeList() {
        list.hidden = true;
        input.setAttribute("aria-expanded", "false");
        clearHighlight();
      }

      // The dropdown opens only once at least one character has been typed.
      function updateOptions() {
        var wanted = words();
        if (!wanted.length) {
          closeList();
          return;
        }
        var shown = 0;
        options.forEach(function (option, i) {
          var show = shown < MAX_SUGGESTIONS && matches(optionIndex[i], wanted);
          option.hidden = !show;
          if (show) shown += 1;
        });
        clearHighlight();
        list.hidden = shown === 0;
        input.setAttribute("aria-expanded", shown === 0 ? "false" : "true");
      }

      function choose(option) {
        input.value = option.getAttribute("data-value");
        filterCards();
        closeList();
      }

      input.addEventListener("input", function () {
        filterCards();
        updateOptions();
      });
      input.addEventListener("search", function () {
        filterCards();
        updateOptions();
      });
      input.addEventListener("focus", updateOptions);
      input.addEventListener("blur", closeList);
      input.addEventListener("keydown", function (event) {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          if (list.hidden) updateOptions();
          highlight(active + 1);
        } else if (event.key === "ArrowUp") {
          event.preventDefault();
          if (list.hidden) updateOptions();
          highlight(active === -1 ? -1 : active - 1);
        } else if (event.key === "Enter") {
          var visible = visibleOptions();
          if (!list.hidden && active >= 0 && visible[active]) {
            event.preventDefault();
            choose(visible[active]);
          }
        } else if (event.key === "Escape" && !list.hidden) {
          event.preventDefault();
          closeList();
        }
      });

      // mousedown would blur the input (and close the list) before the click lands.
      list.addEventListener("mousedown", function (event) {
        event.preventDefault();
      });
      list.addEventListener("click", function (event) {
        var option = event.target.closest("[role=option]");
        if (option) choose(option);
      });

      box.hidden = false;
    });
  }

  window.addEventListener("hashchange", openFromHash);
  document.addEventListener("DOMContentLoaded", openFromHash);
  document.addEventListener("DOMContentLoaded", initSearch);
})();
