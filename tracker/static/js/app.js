// Small progressive enhancements. Every page also works without JavaScript.
(function () {
  "use strict";

  // Ask before submitting forms marked with data-confirm (archive buttons).
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.getAttribute("data-confirm"))) {
        event.preventDefault();
      }
    });
  });

  // Requirement form: only show epics of the selected project.
  var projectSelect = document.querySelector("[data-project-select]");
  var epicSelect = document.querySelector("[data-epic-select]");
  var newEpicLink = document.querySelector("[data-new-epic-link]");

  function filterEpics() {
    if (!projectSelect || !epicSelect) {
      return;
    }
    var projectId = projectSelect.value;
    Array.prototype.forEach.call(epicSelect.options, function (option) {
      var owner = option.getAttribute("data-project-id");
      var visible = !owner || owner === projectId;
      option.hidden = !visible;
      option.disabled = !visible;
      if (!visible && option.selected) {
        epicSelect.value = "";
      }
    });
    if (newEpicLink) {
      var url = new URL(newEpicLink.href, window.location.origin);
      url.searchParams.set("project_id", projectId);
      newEpicLink.href = url.pathname + url.search;
    }
  }

  if (projectSelect) {
    projectSelect.addEventListener("change", filterEpics);
    filterEpics();
  }

  // Test case form: only offer requirements of the selected project.
  var requirementList = document.querySelector("[data-requirement-list]");

  function filterRequirements() {
    if (!projectSelect || !requirementList) {
      return;
    }
    var projectId = projectSelect.value;
    requirementList.querySelectorAll("[data-project-id]").forEach(function (item) {
      var visible = item.getAttribute("data-project-id") === projectId;
      var box = item.querySelector("input");
      item.hidden = !visible;
      box.disabled = !visible;
      if (!visible) {
        box.checked = false;
      }
    });
  }

  if (projectSelect && requirementList) {
    projectSelect.addEventListener("change", filterRequirements);
    filterRequirements();
  }

  // Sprint board: reload every N seconds (data-auto-refresh) while the tab is visible,
  // so test results recorded elsewhere show up without a manual refresh.
  var autoRefresh = document.querySelector("[data-auto-refresh]");
  if (autoRefresh) {
    var seconds = parseInt(autoRefresh.getAttribute("data-auto-refresh"), 10) || 15;
    window.setInterval(function () {
      if (document.visibilityState === "visible") {
        window.location.reload();
      }
    }, seconds * 1000);
  }
})();
