(function () {
  function reindexFormset(form, prefix, initialCount, totalCount) {
    const rows = Array.from(form.querySelectorAll(".universal-bank-account-entry"));
    rows.forEach((row, index) => {
      row.querySelectorAll("[name], [id], label[for]").forEach(element => {
        ["name", "id", "for"].forEach(attribute => {
          const value = element.getAttribute(attribute);
          if (!value) return;
          element.setAttribute(attribute, value.replace(
            new RegExp(`(${prefix}-)\\d+(-)`), `$1${index}$2`
          ));
        });
      });
    });
    initialCount.value = rows.filter(row => row.dataset.accountInitial === "true").length;
    totalCount.value = rows.length;
    rows.forEach((row, index) => {
      const number = row.querySelector("[data-bank-account-number]");
      if (number) number.textContent = index + 1;
    });
  }

  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-bank-account-delete]");
    if (!button) return;
    const row = button.closest(".universal-bank-account-entry");
    const form = button.closest("form");
    const status = row && row.querySelector("[data-bank-delete-status]");
    if (!row || !form) return;

    if (button.dataset.deleteUrl) {
      const csrf = form.querySelector("[name='csrfmiddlewaretoken']");
      if (!csrf) {
        if (status) status.textContent = "Could not verify this delete request. Reload the page and try again.";
        return;
      }
      button.disabled = true;
      if (status) status.textContent = "Deleting bank account…";
      try {
        const response = await fetch(button.dataset.deleteUrl, {
          method: "POST",
          headers: { "X-CSRFToken": csrf.value, "X-Requested-With": "XMLHttpRequest" },
          credentials: "same-origin",
        });
        if (response.status !== 204) throw new Error("The bank account could not be deleted. Reload and try again.");
      } catch (error) {
        button.disabled = false;
        if (status) status.textContent = error.message;
        return;
      }
    }

    const list = row.parentElement;
    const formsetPrefix = "bank_accounts";
    const initialCount = form.querySelector(`[name='${formsetPrefix}-INITIAL_FORMS']`);
    const totalCount = form.querySelector(`[name='${formsetPrefix}-TOTAL_FORMS']`);
    row.remove();
    if (initialCount && totalCount) reindexFormset(form, formsetPrefix, initialCount, totalCount);
  });
})();
