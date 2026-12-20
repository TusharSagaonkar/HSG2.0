(function () {
  function syncDocumentType(select) {
    const formGroup = select.closest("[data-document-upload-form]");
    const customField = formGroup && formGroup.querySelector("[data-custom-document-type]");
    if (customField) customField.classList.toggle("d-none", select.value !== "__custom__");
  }

  document.addEventListener("change", function (event) {
    if (event.target.matches("[data-document-type-select]")) syncDocumentType(event.target);
  });

  document.querySelectorAll("[data-document-type-select]").forEach(syncDocumentType);
})();
