"use strict";
const questions = [
  ["single", "Qual è la capitale del Portogallo?", ["Porto", "Lisbona", "Faro"]],
  ["multiple", "Quali tra questi numeri sono numeri primi?", ["2", "9", "13", "21"]],
  ["binary", "La Terra ruota intorno al Sole."],
  ["text", "Scrivi il nome del dispositivo che misura la temperatura."],
  ["number", "Quanto fa 12 × 7?"],
  ["select", "Qual è la lingua ufficiale del Brasile?", ["Spagnolo", "Portoghese", "Inglese"]],
  ["multiple", "Quali di questi animali sono mammiferi?", ["Delfino", "Salmone", "Balena", "Polpo"]],
  ["text", "Completa la frase con una parola. A pressione atmosferica standard, l’acqua congela a zero gradi ____."],
  ["table", "In quale giorno la biblioteca ha accolto più visitatori?", ["Lunedì", "Martedì", "Mercoledì"]],
  ["image", "Quale forma ha il disegno?", ["Triangolo", "Cerchio", "Quadrato"]],
  ["drag", "Trascina il materiale magnetico nell’area di destinazione.", ["Ferro", "Legno", "Carta"]],
  ["order", "Disponi i numeri dal più piccolo al più grande.", ["7", "2", "9"]],
  ["match", "Associa ogni unità alla grandezza misurata.", ["Secondo", "Metro", "Chilogrammo"]],
  ["number", "Quanti centesimi ci sono in 2,50 euro?"],
  ["single", "Quale protocollo trasferisce normalmente pagine web cifrate?", ["FTP", "HTTPS", "SMTP"]],
  ["binary", "Il 29 febbraio ricorre in tutti gli anni."],
  ["chart", "Quale categoria ha il valore più alto nel grafico?", ["A", "B", "C"]],
  ["multiple", "Quali strumenti usano abitualmente una tastiera?", ["Pianoforte", "Chitarra", "Organo", "Flauto"]],
  ["select", "Quale operazione calcola la media aritmetica?", ["Somma divisa per il numero di valori", "Valore massimo meno minimo", "Prodotto dei valori"]],
  ["text", "Completa la frase. Il passaggio dallo stato liquido allo stato gassoso si chiama ____."],
];
const pageSize = 5;
const answers = new Map();
const quiz = document.querySelector("#quiz");
const host = document.querySelector("#questions");
const status = document.querySelector("#page-status");
const summary = document.querySelector("#summary");
const controls = Object.fromEntries(["previous", "next", "review", "submit"].map(name => [name, document.querySelector("#" + name)]));
let page = 0;
let reviewing = false;

function element(tag, content = "", attrs = {}) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  if (content) node.textContent = content;
  return node;
}

function choices(group, index, options, multi) {
  for (const value of options) {
    const label = element("label");
    const control = element("input", "", { type: multi ? "checkbox" : "radio", name: String(index), value });
    control.checked = multi ? (answers.get(index) || []).includes(value) : answers.get(index) === value;
    control.onchange = () => {
      if (multi) answers.set(index, [...group.querySelectorAll("input:checked")].map(item => item.value));
      else answers.set(index, value);
    };
    label.append(control, " " + value);
    group.append(label);
  }
}

function select(labelText, options, value, onChange) {
  const label = element("label", labelText + " ");
  const control = element("select", "", { "aria-label": labelText });
  control.append(element("option", "Seleziona", { value: "" }));
  for (const option of options) control.append(element("option", option));
  control.value = value || "";
  control.onchange = () => onChange(control.value);
  label.append(control);
  return label;
}

function drop(node, callback) {
  node.ondragover = event => event.preventDefault();
  node.ondrop = event => {
    event.preventDefault();
    callback(event.dataTransfer.getData("text/plain"));
  };
}

function draggable(value) {
  const node = element("div", value, { draggable: "true" });
  node.ondragstart = event => event.dataTransfer.setData("text/plain", value);
  return node;
}

function dragExercise(group, index, options) {
  const zone = element("div", "Area di destinazione", { "data-openpilot-drop-zone": "" });
  const result = element("p", "Materiale spostato: " + (answers.get(index) || "—"), { role: "status" });
  const accept = value => {
    if (!options.includes(value) && value !== "") return;
    answers.set(index, value);
    result.textContent = "Materiale spostato: " + (value || "—");
  };
  drop(zone, accept);
  group.append(...options.map(draggable), zone, result,
    select("Seleziona materiale senza trascinare", options, answers.get(index), accept));
}

function orderExercise(group, index, options) {
  const order = [...(answers.get(index) || options)];
  const items = element("div");
  const renderOrder = () => {
    items.replaceChildren(...order.map(value => {
      const item = draggable(value);
      drop(item, source => move(source, value));
      return item;
    }));
    const controls = element("p");
    order.forEach((value, position) => {
      const button = element("button", "Sposta " + value + " in alto", { type: "button" });
      button.disabled = position === 0;
      button.onclick = () => move(value, order[position - 1]);
      controls.append(button, " ");
    });
    items.append(controls, element("p", "Ordine corrente: " + order.join(" → "), { role: "status" }));
  };
  const move = (source, target) => {
    const positions = [order.indexOf(source), order.indexOf(target)];
    if (positions.includes(-1) || positions[0] === positions[1]) return;
    order.splice(positions[0], 1);
    order.splice(positions[1], 0, source);
    answers.set(index, [...order]);
    renderOrder();
  };
  renderOrder();
  group.append(items);
}

function graphic(kind) {
  const figure = element("figure");
  const image = element("img", "", {
    src: kind === "image" ? "shape.svg" : "chart.svg",
    alt: kind === "image" ? "Figura geometrica non etichettata" : "Grafico a barre per le categorie A, B e C",
    width: kind === "image" ? "130" : "340",
  });
  figure.append(image);
  return figure;
}

function renderQuestion(index) {
  const [kind, question, options] = questions[index];
  const group = element("fieldset");
  group.append(element("legend", (index + 1) + ". " + question));
  if (["table", "image", "chart", "single", "multiple", "binary"].includes(kind)) {
    if (kind === "table") {
      const table = element("table");
      for (const [rowIndex, row] of [["Giorno", "Visitatori"], ["Lunedì", 36], ["Martedì", 51], ["Mercoledì", 29]].entries()) {
        const tr = element("tr");
        tr.append(...row.map(cell => element(rowIndex ? "td" : "th", String(cell))));
        table.append(tr);
      }
      group.append(table);
    }
    if (kind === "image" || kind === "chart") group.append(graphic(kind));
    choices(group, index, options || ["Vero", "Falso"], kind === "multiple");
  }
  if (kind === "text" || kind === "number") {
    const input = element("input", "", { type: kind, "aria-label": "Risposta " + (index + 1) });
    input.value = answers.get(index) || "";
    input.oninput = () => answers.set(index, input.value);
    group.append(input);
  }
  if (kind === "select") group.append(select("Risposta " + (index + 1), options, answers.get(index), value => answers.set(index, value)));
  if (kind === "drag") dragExercise(group, index, options);
  if (kind === "order") orderExercise(group, index, options);
  if (kind === "match") {
    const mapped = answers.get(index) || {};
    options.forEach(item => group.append(select(item, ["Lunghezza", "Tempo", "Massa"], mapped[item], value => {
      mapped[item] = value;
      answers.set(index, mapped);
    })));
  }
  return group;
}

function answer(value) {
  if (Array.isArray(value)) return value.join(", ");
  if (value && typeof value === "object") return Object.entries(value).map(([key, val]) => key + " → " + val).join(", ");
  return value || "Da completare";
}

function render() {
  status.textContent = reviewing ? "Riepilogo di 20 domande" : "Pagina " + (page + 1) + " di 4";
  host.replaceChildren();
  summary.replaceChildren();
  if (reviewing) {
    const list = element("ol");
    questions.forEach(([, question], index) => list.append(element("li", question + " " + answer(answers.get(index)))));
    summary.append(element("h2", "Risposte inserite"), list);
  } else {
    for (let index = page * pageSize; index < (page + 1) * pageSize; index++) host.append(renderQuestion(index));
  }
  controls.previous.hidden = !reviewing && page === 0;
  controls.next.hidden = reviewing || page === 3;
  controls.review.hidden = reviewing || page !== 3;
  controls.submit.hidden = !reviewing;
}

controls.previous.onclick = () => { if (reviewing) reviewing = false; else page--; render(); };
controls.next.onclick = () => { page++; render(); window.scrollTo(0, 0); };
controls.review.onclick = () => { reviewing = true; render(); window.scrollTo(0, 0); };
quiz.onsubmit = event => {
  event.preventDefault();
  if (!reviewing) return;
  quiz.hidden = true;
  status.textContent = "Esercitazione inviata";
};
render();
