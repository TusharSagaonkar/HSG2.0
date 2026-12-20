(function () {
  document.addEventListener("click", function (event) {
    const button = event.target.closest("[data-pincode-lookup]");
    if (!button) return;
    const scope = button.closest("[data-address-fields]");
    if (!scope) return;
    const field = name => scope.querySelector(`[name='${name}'], [name$='-${name}']`);
    const pin = field("postal_code");
    const message = scope.querySelector("[data-pincode-message]");
    if (!pin || !message || !pin.value.trim()) {
      if (message) message.textContent = "Enter a six-digit PIN code first.";
      return;
    }
    const url = button.dataset.lookupUrl.replace("__pin__", encodeURIComponent(pin.value.trim()));
    message.textContent = "Looking up PIN code…";
    fetch(url, { headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(async response => {
        const body = await response.text();
        let data;
        try { data = JSON.parse(body); }
        catch (_) { throw new Error("PIN lookup response was not valid. Please sign in again and retry."); }
        if (!response.ok) throw new Error(data.error || "Lookup failed.");
        return data;
      })
      .then(data => {
        field("state").value = data.state || "";
        field("district").value = data.district || "";
        const offices = data.post_offices || [];
        const postOffice = field("post_office");
        if (offices.length > 1) {
          const select = document.createElement("select");
          select.name = postOffice.name;
          select.className = postOffice.className;
          select.add(new Option("Select post office", ""));
          offices.forEach(item => select.add(new Option(item.name, item.name)));
          postOffice.replaceWith(select);
        } else if (offices.length === 1) {
          postOffice.value = offices[0].name;
        }
        message.textContent = offices.length > 1
          ? "Choose the correct post office; PIN codes can cover multiple areas."
          : "Postal details filled. Confirm the address fields.";
      })
      .catch(error => { message.textContent = error.message + " You can enter the address manually."; });
  });
})();
