(function () {
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-ifsc-lookup]");
    if (!button) return;
    const scope = button.closest("[data-bank-account-fields]");
    if (!scope) return;
    const field = name => scope.querySelector(`[name='${name}'], [name$='-${name}']`);
    const ifscField = field("ifsc_code");
    const message = scope.querySelector("[data-ifsc-message]");
    if (!ifscField || !message || !ifscField.value.trim()) {
      if (message) message.textContent = "Enter an IFSC code first.";
      return;
    }
    const url = button.dataset.lookupUrl.replace("__ifsc__", encodeURIComponent(ifscField.value.trim()));
    button.disabled = true;
    message.textContent = "Checking IFSC with the bank directory…";
    try {
      const response = await fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } });
      const body = await response.text();
      let data;
      try { data = JSON.parse(body); }
      catch (_) { throw new Error("The IFSC lookup response was invalid. Sign in again and retry."); }
      if (!response.ok) throw new Error(data.error || "IFSC lookup failed.");
      ifscField.value = data.ifsc_code || ifscField.value.toUpperCase();
      field("bank_name").value = data.bank_name || "";
      field("branch_name").value = data.branch_name || "";
      field("swift_bic").value = data.swift_bic || "";
      if (data.country_code && data.country_code.startsWith("IN")) {
        field("country").value = "India";
        field("currency").value = "INR";
      }
      ["bank_name", "branch_name", "swift_bic", "country"].forEach(name => {
        field(name).readOnly = true;
      });
      const services = ["NEFT", "RTGS", "IMPS", "UPI"].filter(name => data[name.toLowerCase()]).join(", ");
      const details = [data.micr_code ? `MICR ${data.micr_code}` : "", data.city, data.district, data.state, services ? `Services: ${services}` : ""].filter(Boolean);
      message.textContent = `Verified ${data.bank_name}${data.branch_name ? ` — ${data.branch_name}` : ""}. ${details.join(" · ")}`;
    } catch (error) {
      ["bank_name", "branch_name", "swift_bic", "country"].forEach(name => {
        field(name).readOnly = false;
      });
      message.textContent = `${error.message} You can still save the entered details as unverified.`;
    } finally {
      button.disabled = false;
    }
  });
})();
