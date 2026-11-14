"use strict";

(() => {
  const configNode = document.getElementById("gate-a-config");
  const config = JSON.parse(configNode.textContent);
  const fields = config.fields;
  const baseContract = config.contract;
  const root = document.getElementById("gate-fields");
  const progress = document.getElementById("gate-progress");
  const message = document.getElementById("gate-message");
  const falseFields = [
    "professional_review_completed", "owner_consent_recorded",
    "commercial_readiness_records_created", "gate_a_passed",
    "recruitment_authorized", "pilot_execution_authorized",
    "external_actions_authorized", "payment_authorized", "legal_clearance"
  ];

  function inputFor(field, index) {
    const id = `gate-field-${index}`;
    let input;
    if (field.kind === "boolean") {
      input = document.createElement("select");
      [["", "Choose…"], ["true", "Yes"], ["false", "No"]].forEach(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        input.appendChild(option);
      });
    } else if (field.kind === "list") {
      input = document.createElement("textarea");
      input.rows = 3;
      input.placeholder = "One item per line";
    } else {
      input = document.createElement("input");
      input.type = field.kind === "number" ? "number" : "text";
      if (field.kind === "number") input.step = "any";
      input.autocomplete = "off";
    }
    input.id = id;
    input.dataset.key = field.key;
    input.dataset.kind = field.kind;
    input.addEventListener("input", updateProgress);
    return {id, input};
  }

  function render() {
    let group = "";
    let section = null;
    fields.forEach((field, index) => {
      if (field.group !== group) {
        group = field.group;
        section = document.createElement("section");
        section.className = "gate-section card";
        const heading = document.createElement("h2");
        heading.textContent = group;
        section.appendChild(heading);
        root.appendChild(section);
      }
      const wrapper = document.createElement("div");
      wrapper.className = "gate-field";
      const {id, input} = inputFor(field, index);
      const label = document.createElement("label");
      label.htmlFor = id;
      label.textContent = `${index + 1}. ${field.label}`;
      const help = document.createElement("small");
      help.textContent = field.guidance;
      wrapper.append(label, input, help);
      section.appendChild(wrapper);
    });
    updateProgress();
  }

  function controls() {
    return [...root.querySelectorAll("[data-key]")];
  }

  function hasValue(control) {
    if (control.value.trim() !== "") return true;
    return control.dataset.key.endsWith("processors_or_external_services")
      && processorsConfirmedNone();
  }

  function processorsConfirmedNone() {
    const control = controls().find(item =>
      item.dataset.key.endsWith("processors_confirmed_none"));
    return Boolean(control) && control.value === "true";
  }

  function updateProgress() {
    const answered = controls().filter(hasValue).length;
    progress.textContent = `${answered} / ${fields.length}`;
    message.textContent = answered === fields.length
      ? "All facts answered; export and run the checker."
      : `${fields.length - answered} facts remain.`;
  }

  function parsedValue(control) {
    const raw = control.value.trim();
    if (raw === "") {
      if (control.dataset.key.endsWith("processors_or_external_services")
          && processorsConfirmedNone()) return [];
      return null;
    }
    if (control.dataset.kind === "boolean") return raw === "true";
    if (control.dataset.kind === "number") {
      const value = Number(raw);
      if (!Number.isFinite(value)) throw new Error(`Invalid number for ${control.dataset.key}`);
      return value;
    }
    if (control.dataset.kind === "list") {
      return raw.split(/\r?\n/).map(item => item.trim()).filter(Boolean);
    }
    return raw;
  }

  function exportContract() {
    const output = JSON.parse(JSON.stringify(baseContract));
    controls().forEach(control => {
      output.answers[control.dataset.key] = parsedValue(control);
    });
    return output;
  }

  function download() {
    try {
      const payload = JSON.stringify(exportContract(), null, 2) + "\n";
      const url = URL.createObjectURL(new Blob([payload], {type: "application/json"}));
      const link = document.createElement("a");
      link.href = url;
      link.download = "gate_a_operator_intake_completed.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      message.textContent = "Intake exported locally. It is not approved or submitted.";
    } catch (error) {
      message.textContent = error.message;
    }
  }

  function validateImport(data) {
    if (!data || data.protocol_id !== baseContract.protocol_id || !data.answers) {
      throw new Error("Not a Gate-A operator intake file.");
    }
    const expected = fields.map(field => field.key).sort();
    const received = Object.keys(data.answers).sort();
    if (JSON.stringify(expected) !== JSON.stringify(received)) {
      throw new Error("The intake fields do not match the current Gate-A contract.");
    }
    if (falseFields.some(field => data[field] !== false) || String(data.new_spending) !== "0") {
      throw new Error("The file contains a prohibited approval or authority claim.");
    }
  }

  function displayValue(control, value) {
    if (value === null || value === undefined) control.value = "";
    else if (Array.isArray(value)) control.value = value.join("\n");
    else control.value = String(value);
  }

  async function importFile(file) {
    try {
      const data = JSON.parse(await file.text());
      validateImport(data);
      controls().forEach(control => displayValue(control, data.answers[control.dataset.key]));
      updateProgress();
      message.textContent = "Saved intake loaded locally; nothing was sent to AEAN.";
    } catch (error) {
      message.textContent = error.message;
    }
  }

  function clearAnswers() {
    if (!window.confirm("Clear all answers from this browser tab?")) return;
    controls().forEach(control => { control.value = ""; });
    updateProgress();
  }

  document.getElementById("gate-export").addEventListener("click", download);
  document.getElementById("gate-clear").addEventListener("click", clearAnswers);
  document.getElementById("gate-import").addEventListener("change", event => {
    const file = event.target.files[0];
    if (file) importFile(file);
    event.target.value = "";
  });
  render();
})();
