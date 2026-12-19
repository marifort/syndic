(function () {
  if (new URLSearchParams(location.search).get("embed") === "1") document.body.classList.add("embed");
  function api(path) {
    return (location.pathname.indexOf("/policy/") === 0 ? "/policy" : "") + path;
  }
  var personSelect = document.getElementById("person");
  var intro = document.getElementById("intro");
  var status = document.getElementById("status");
  var panels = {
    rules: document.getElementById("panel-rules"),
    connectors: document.getElementById("panel-connectors"),
    users: document.getElementById("panel-users"),
    tuples: document.getElementById("panel-tuples"),
    model: document.getElementById("panel-model")
  };
  var tabs = {
    rules: document.getElementById("tab-rules"),
    connectors: document.getElementById("tab-connectors"),
    users: document.getElementById("tab-users"),
    tuples: document.getElementById("tab-tuples"),
    model: document.getElementById("tab-model")
  };
  var catalog = null;
  var tab = "rules";
  var rule = null;
  var ruleKey = "";
  var ruleSection = "rule";
  var ruleSections = [
    { id: "rule", label: "Rule", text: "The id, the tool, the connector, and the words that select this rule." },
    { id: "wording", label: "Wording", text: "The clause, the decline, the headlines, and the example questions." },
    { id: "decision", label: "Decision", text: "The hit policy, the conditions or the table, and the graph." },
    { id: "fixtures", label: "Fixtures", text: "The rows publish runs before the file is kept." }
  ];
  var tuples = [];
  var users = [];
  var modelText = "";
  var modelDirty = false;
  var connectorData = null;
  var connectorKey = "";
  var decisionNode = null;
  var hitText = {
    all: "Every condition has to hold. Each one that fails adds its reason.",
    first: "The first row whose expressions all hold sets payable.",
    unique: "Exactly one row may match. Zero matches, or several, means not payable.",
    collect: "Payable is true only when at least one row matches and every matching row is payable.",
    any: "Every matching row has to agree. A disagreement means not payable."
  };

  var intros = {
    rules: "The controller saves a draft and submits it. The auditor publishes it. The form draws the decision table and the graph from the hit policy. The gateway reloads the file when every fixture passes, and the previous rules stay in place when one fails. The published YAML is rules/<id>.yaml.",
    connectors: "The controller edits the connector file. Save checks the file and writes connectors/<name>.yaml, then the gateway reloads it. The table and the Vault role are not created here. ./scripts/add_model.sh does that work and stops before the tuples and the rule are published.",
    users: "The directory editor adds a person and the group they belong to, then submits that list. Publish writes the membership into the current OpenFGA store and policy/users.yaml. The ask screen lists that file after a refresh.",
    tuples: "The directory editor submits a list, then publishes it. Publish runs the assertions on a throwaway store, then writes the current OpenFGA store and policy/tuples.yaml. The next check uses the store. A restarted OpenFGA keeps the store. A new lab start loads the file.",
    model: "The directory editor saves a proposal. Check runs the assertions on a store the gateway is not using. Use on next start copies a passing proposal onto model/authorization-model.json. The running gateway keeps its current model id."
  };

  personSelect.addEventListener("change", function () {
    render();
  });
  Object.keys(tabs).forEach(function (name) {
    tabs[name].addEventListener("click", function () {
      tab = name;
      render();
    });
  });

  load();

  function load() {
    fetch(api("/api/state")).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      if (!result.ok) {
        note(result.body.error || "The policy screen could not load.", true);
        return;
      }
      catalog = result.body;
      fillPeople();
      if (!rule && catalog.rules && catalog.rules.length) openRule(catalog.rules[0].id);
      if (!tuples.length) tuples = (catalog.tuples || []).map(copyTuple);
      if (!users.length) users = editorUsers(catalog);
      if (!modelText) modelText = pretty(catalog.model.proposed || catalog.model.file);
      render();
    }).catch(function () {
      note("The policy screen could not load.", true);
    });
  }

  function fillPeople() {
    if (personSelect.options.length) return;
    catalog.people.forEach(function (person) {
      var option = document.createElement("option");
      option.value = person.id;
      option.textContent = person.label;
      personSelect.appendChild(option);
    });
    var locked = new URLSearchParams(location.search).get("person");
    if (locked && Array.prototype.some.call(personSelect.options, function (option) { return option.value === locked; })) {
      personSelect.value = locked;
      personSelect.closest(".who").hidden = true;
    }
  }

  function allowedPolicyTabs() {
    if (personSelect.value === "controller") return ["rules", "connectors"];
    if (personSelect.value === "openfga") return ["users", "tuples", "model"];
    return ["rules"];
  }

  function render() {
    var allowed = allowedPolicyTabs();
    if (allowed.indexOf(tab) === -1) tab = allowed[0];
    Object.keys(tabs).forEach(function (name) {
      var selected = name === tab;
      tabs[name].hidden = allowed.indexOf(name) === -1;
      tabs[name].setAttribute("aria-selected", selected ? "true" : "false");
      panels[name].hidden = !selected;
    });
    intro.textContent = intros[tab];
    if (!catalog) return;
    if (tab === "rules") renderRules();
    if (tab === "connectors") renderConnectors();
    if (tab === "users") renderUsers();
    if (tab === "tuples") renderTuples();
    if (tab === "model") renderModel();
  }

  function blankConnector() {
    return {
      name: "",
      noun: "",
      argument: "",
      vault_role: "",
      tables: "",
      sql: "SELECT id AS id\nFROM table_name",
      fields: [{ name: "id", label: "Id" }],
      identify: [{ name: "id", type: "text" }],
      decide: []
    };
  }

  function renderConnectors() {
    var panel = panels.connectors;
    if (panel.dataset.key === connectorKey && panel.childElementCount) return;
    panel.dataset.key = connectorKey;
    panel.replaceChildren();
    var list = el("div", { class: "list" });
    list.appendChild(el("button", { type: "button", class: "add", text: "New connector", onclick: function () {
      connectorKey = "new";
      connectorData = blankConnector();
      panel.dataset.key = "";
      renderConnectors();
    } }));
    (catalog.connector_files || []).forEach(function (item) {
      var pressed = connectorData && connectorData.name === item.name && connectorKey === item.name;
      list.appendChild(el("button", {
        type: "button",
        text: item.name,
        "aria-pressed": pressed ? "true" : "false",
        onclick: function () {
          connectorKey = item.name;
          connectorData = JSON.parse(JSON.stringify(item));
          panel.dataset.key = "";
          renderConnectors();
        }
      }));
    });
    var editor = el("div", { class: "sheet" });
    panel.appendChild(el("div", { class: "layout" }, [
      group("Connectors", [list]),
      group("Connector", [editor])
    ]));
    if (!connectorData) {
      editor.appendChild(el("p", { class: "quiet", text: "Choose a connector, or start a new one. ./scripts/add_model.sh writes the table, the Vault role, and a first file, then stops." }));
      return;
    }
    var host = el("div", { class: "connector-form" });
    editor.appendChild(host);
    var actions = el("div", { class: "actions" });
    actions.appendChild(el("button", { type: "button", text: "Save connector", onclick: saveConnector }));
    editor.appendChild(actions);
    if (!window.SyndicConnectors) {
      host.appendChild(el("p", { class: "warn", text: "The connector form did not load. Run ./scripts/build_form.sh." }));
      return;
    }
    window.SyndicConnectors.mount(host, catalog.connector_schema || {}, connectorData, function (data) {
      connectorData = data;
    });
  }

  function saveConnector() {
    var person = personSelect.value;
    if (person !== "controller") {
      note("The controller saves a connector.", true);
      return;
    }
    post("/api/connectors/save", { person: person, connector: connectorData }).then(function (result) {
      if (!result.ok) {
        note(result.body.error || "The connector was refused.", true);
        return;
      }
      note(result.body.status || "Saved.");
      connectorKey = (connectorData && connectorData.name) || connectorKey;
      panels.connectors.dataset.key = "";
      load();
    });
  }

  function renderRules() {
    var list = el("div", { class: "list" });
    if (personSelect.value === "controller") {
      list.appendChild(el("button", { type: "button", class: "add", text: "New rule", onclick: function () { openBlank(); } }));
    }
    catalog.rules.forEach(function (item) {
      list.appendChild(ruleButton(item.id, item.id + "  v" + item.version, "published"));
    });
    catalog.drafts.forEach(function (draft) {
      var id = draft.rule.id;
      if (!catalog.rules.some(function (item) { return item.id === id; })) {
        list.appendChild(ruleButton(id, id, draft.status === "pending_review" ? "in review" : "draft"));
      }
    });
    var editor = el("div");
    if (rule) {
      editor.appendChild(ruleMenu());
      editor.appendChild(ruleForm());
    }
    panels.rules.replaceChildren(el("div", { class: "layout" }, [
      group("Rules", [list]),
      group("Rule", [editor])
    ]));
  }

  function ruleMenu() {
    var menu = el("div", { class: "subtabs", role: "tablist", "aria-label": "Rule" });
    ruleSections.forEach(function (section) {
      menu.appendChild(el("button", {
        type: "button",
        role: "tab",
        text: section.label,
        "aria-selected": ruleSection === section.id ? "true" : "false",
        onclick: function () {
          ruleSection = section.id;
          render();
        }
      }));
    });
    var current = ruleSections.find(function (section) { return section.id === ruleSection; });
    return el("div", {}, [
      menu,
      el("p", { class: "meta section-note", text: current ? current.text : "" })
    ]);
  }

  function ruleButton(id, label, state) {
    var draft = findDraft(id);
    var suffix = draft ? (draft.status === "pending_review" ? "in review" : "draft") : state;
    return el("button", {
      type: "button",
      text: label + " · " + suffix,
      "aria-pressed": rule && rule.id === id ? "true" : "false",
      onclick: function () { openRule(id); }
    });
  }

  function openRule(id) {
    var draft = findDraft(id);
    var published = catalog.rules.find(function (item) { return item.id === id; });
    rule = copyRule(draft ? draft.rule : published);
    ruleKey = id;
    render();
  }

  function openBlank() {
    var fields = fieldsFor("invoice");
    var row = {};
    fields.forEach(function (field) { row[field] = ""; });
    rule = {
      id: "",
      tool: "",
      version: 1,
      record: "invoice",
      corpus: "ap",
      question: "Can we pay a vendor invoice?",
      when_payable: "Pay invoice {invoice_id}",
      when_refused: "Do not pay invoice {invoice_id}",
      when_missing: "No invoice matched",
      when_unnamed: "The question did not name an invoice",
      when_declined: "Outside accounts payable",
      asks: "",
      hit: "all",
      when_all: [{ field: fields[0] || "", op: "eq", value: "", other: "", expr: "", reason: "" }],
      table: [],
      cite: "",
      answer_when_query_has: "",
      decline_when_query_has: "",
      decline: "",
      fixtures: [{ name: "", payable: false, reasons: "", row: row }]
    };
    ruleKey = "";
    ruleSection = "rule";
    render();
  }

  function ruleForm() {
    var author = personSelect.value === "controller";
    var draft = findDraft(rule.id);
    var sheet = el("form", { class: "sheet" });
    sheet.addEventListener("submit", function (event) { event.preventDefault(); });
    var grid = el("div", { class: "grid" });
    if (ruleSection === "rule") {
      grid.appendChild(textField("Id", rule.id, author && !ruleKey, function (value) { rule.id = value; }));
      grid.appendChild(textField("Tool", rule.tool, author, function (value) { rule.tool = value; }));
      grid.appendChild(textField("Version", String(rule.version), author, function (value) { rule.version = Number(value); }));
      grid.appendChild(selectField("Record", rule.record, catalog.connectors.map(function (item) { return item.name; }), author, function (value) {
        rule.record = value;
        render();
      }));
      grid.appendChild(textField("Corpus", rule.corpus, author, function (value) { rule.corpus = value; }));
      grid.appendChild(textField("Question", rule.question, author, function (value) { rule.question = value; }));
      grid.appendChild(textField("Answer words", words(rule.answer_when_query_has), author, function (value) { rule.answer_when_query_has = value; }));
      grid.appendChild(textField("Decline words", words(rule.decline_when_query_has), author, function (value) { rule.decline_when_query_has = value; }));
      sheet.appendChild(grid);
    }
    if (ruleSection === "wording") {
      grid.appendChild(areaField("Clause", rule.cite, author, function (value) { rule.cite = value; }));
      grid.appendChild(areaField("Decline", rule.decline, author, function (value) { rule.decline = value; }));
      grid.appendChild(textField("When payable", rule.when_payable || "", author, function (value) { rule.when_payable = value; }));
      grid.appendChild(textField("When refused", rule.when_refused || "", author, function (value) { rule.when_refused = value; }));
      grid.appendChild(textField("When missing", rule.when_missing || "", author, function (value) { rule.when_missing = value; }));
      grid.appendChild(textField("When unnamed", rule.when_unnamed || "", author, function (value) { rule.when_unnamed = value; }));
      grid.appendChild(textField("When declined", rule.when_declined || "", author, function (value) { rule.when_declined = value; }));
      grid.appendChild(areaField("Questions", rule.asks || "", author, function (value) { rule.asks = value; }));
      sheet.appendChild(grid);
    }
    if (ruleSection === "decision") {
      sheet.appendChild(selectField("Hit policy", rule.hit || "all", catalog.hits || ["all", "first", "unique", "collect", "any"], author, setHit));
      sheet.appendChild(el("p", { class: "meta", text: hitText[rule.hit || "all"] || "" }));
      if ((rule.hit || "all") === "all") {
        sheet.appendChild(el("div", { class: "condition meta" }, [
          el("span", { text: "Field" }),
          el("span", { text: "Op" }),
          el("span", { text: "Value" }),
          el("span", { text: "Other field" }),
          el("span", { text: "Reason when it fails" })
        ]));
        (rule.when_all || []).forEach(function (condition, index) {
          sheet.appendChild(conditionRow(condition, index, author));
        });
        if (author) {
          sheet.appendChild(el("button", { type: "button", class: "add", text: "Add condition", onclick: function () {
            rule.when_all.push({ field: fieldsFor(rule.record)[0] || "", op: "eq", value: "", other: "", expr: "", reason: "" });
            render();
          } }));
        }
      } else {
        sheet.appendChild(el("p", { class: "meta", text: "Each row is a set of expressions. Every expression on the row has to hold for that row to match. A row that is not payable needs a reason." }));
        (rule.table || []).forEach(function (item, index) {
          sheet.appendChild(tableRow(item, index, author));
        });
        if (author) {
          sheet.appendChild(el("button", { type: "button", class: "add", text: "Add row", onclick: function () {
            rule.table.push({ when: [""], payable: true, reason: "" });
            render();
          } }));
        }
      }
      decisionNode = decisionView();
      sheet.appendChild(decisionNode);
    }
    if (ruleSection === "fixtures") {
      rule.fixtures.forEach(function (fixture, index) {
        sheet.appendChild(fixtureRow(fixture, index, author));
      });
      if (author) {
        sheet.appendChild(el("button", { type: "button", class: "add", text: "Add fixture", onclick: function () {
          var row = {};
          fieldsFor(rule.record).forEach(function (field) { row[field] = ""; });
          rule.fixtures.push({ name: "", payable: false, reasons: "", row: row });
          render();
        } }));
      }
    }
    var actions = el("div", { class: "actions" });
    if (author) {
      actions.appendChild(action("Save draft", function () { postRule("/api/rules/save"); }));
      actions.appendChild(action("Submit for review", function () { postRule("/api/rules/submit"); }));
    }
    if (personSelect.value === "auditor") {
      actions.appendChild(action("Send back", function () { postId("/api/rules/reject"); }));
      actions.appendChild(action("Publish", function () { postId("/api/rules/publish"); }));
    }
    sheet.appendChild(actions);
    var note = draft
      ? (draft.status === "pending_review" ? "In review, submitted by " + draft.author + ". Publish uses this draft." : "Draft, not running.")
      : "Published. A save stays a draft until the auditor publishes it.";
    sheet.appendChild(el("p", { class: "meta", text: note }));
    if (!author) sheet.appendChild(el("p", { class: "meta", text: "This form is read-only for the auditor. Publish writes the submitted draft." }));
    return sheet;
  }

  function setHit(value) {
    rule.hit = value;
    if (value !== "all" && (!rule.table || !rule.table.length)) {
      var seeded = (rule.when_all || []).map(conditionText).filter(Boolean);
      rule.table = [{ when: seeded.length ? seeded : [""], payable: true, reason: "" }];
    }
    if (value === "all" && (!rule.when_all || !rule.when_all.length)) {
      rule.when_all = [{ field: fieldsFor(rule.record)[0] || "", op: "eq", value: "", other: "", expr: "", reason: "" }];
    }
    render();
  }

  function conditionRow(condition, index, author) {
    var expr = condition.op === "expr";
    var row = el("div", { class: expr ? "condition is-expr" : "condition" });
    if (!expr) {
      row.appendChild(selectControl(condition.field, fieldsFor(rule.record), author, function (value) {
        condition.field = value;
        paintDecision();
      }));
    }
    row.appendChild(selectControl(condition.op, catalog.ops, author, function (value) {
      condition.op = value;
      render();
    }));
    if (expr) {
      var box = inputControl(condition.expr || "", author, function (value) {
        condition.expr = value;
        paintDecision();
      });
      box.setAttribute("placeholder", "amount <= po_remaining and present(po_id)");
      box.setAttribute("aria-label", "Expression");
      row.appendChild(box);
    } else {
      row.appendChild(inputControl(condition.value || "", author, function (value) {
        condition.value = value;
        paintDecision();
      }));
      row.appendChild(inputControl(condition.other || "", author, function (value) {
        condition.other = value;
        paintDecision();
      }));
    }
    row.appendChild(inputControl(condition.reason || "", author, function (value) {
      condition.reason = value;
      paintDecision();
    }));
    if (author) row.appendChild(el("button", { type: "button", text: "Remove", onclick: function () {
      rule.when_all.splice(index, 1);
      render();
    } }));
    return row;
  }

  function tableRow(item, index, author) {
    var block = el("div", { class: "trow" });
    block.appendChild(el("p", { class: "meta", text: "Row " + (index + 1) }));
    (item.when || [""]).forEach(function (expr, exprIndex) {
      var line = el("div", { class: "texpr" });
      var box = inputControl(expr, author, function (value) {
        item.when[exprIndex] = value;
        paintDecision();
      });
      box.setAttribute("aria-label", "Expression");
      line.appendChild(box);
      if (author) line.appendChild(el("button", { type: "button", text: "Remove expression", onclick: function () {
        item.when.splice(exprIndex, 1);
        if (!item.when.length) item.when.push("");
        render();
      } }));
      block.appendChild(line);
    });
    if (author) block.appendChild(el("button", { type: "button", class: "add", text: "Add expression", onclick: function () {
      item.when.push("");
      render();
    } }));
    var check = el("label", { class: "check" });
    var box = el("input", { type: "checkbox" });
    box.checked = Boolean(item.payable);
    box.disabled = !author;
    box.addEventListener("change", function () {
      item.payable = box.checked;
      paintDecision();
    });
    check.appendChild(box);
    check.appendChild(document.createTextNode("payable"));
    block.appendChild(check);
    var reason = inputControl(item.reason || "", author, function (value) {
      item.reason = value;
      paintDecision();
    });
    reason.setAttribute("aria-label", "Reason");
    block.appendChild(reason);
    if (author) block.appendChild(el("button", { type: "button", text: "Remove row", onclick: function () {
      rule.table.splice(index, 1);
      render();
    } }));
    return block;
  }

  function paintDecision() {
    if (!decisionNode || !decisionNode.parentNode) return;
    var next = decisionView();
    decisionNode.replaceWith(next);
    decisionNode = next;
  }

  function decisionView() {
    var box = el("div", { class: "decision" });
    box.appendChild(el("p", { class: "kicker block", text: "Decision table" }));
    box.appendChild(el("p", { class: "meta", text: "An expression names connector fields. It can use and, or, not, comparisons, arithmetic, present(field), and in with a list of quoted values." }));
    box.appendChild(decisionTable());
    box.appendChild(el("p", { class: "kicker block", text: "Graph" }));
    box.appendChild(decisionGraph());
    return box;
  }

  function decisionTable() {
    var wrap = el("div", { class: "dtable-wrap" });
    var table = el("table", { class: "dtable" });
    var head = el("tr");
    var body = el("tr");
    if ((rule.hit || "all") === "all") {
      (rule.when_all || []).forEach(function (condition) {
        head.appendChild(el("th", { text: conditionText(condition) || "condition" }));
        body.appendChild(el("td", { text: condition.reason || "no reason" }));
      });
      head.appendChild(el("th", { text: "payable" }));
      body.appendChild(el("td", { text: "true when every cell holds" }));
    } else {
      ["row", "when", "payable", "reason"].forEach(function (label) {
        head.appendChild(el("th", { text: label }));
      });
      var rows = el("tbody");
      (rule.table || []).forEach(function (item, index) {
        var line = el("tr");
        line.appendChild(el("td", { text: String(index + 1) }));
        line.appendChild(el("td", { text: (item.when || []).filter(Boolean).join(" and ") || "expression" }));
        line.appendChild(el("td", { text: item.payable ? "true" : "false" }));
        line.appendChild(el("td", { text: item.reason || "" }));
        rows.appendChild(line);
      });
      table.appendChild(el("thead", {}, [head]));
      table.appendChild(rows);
      wrap.appendChild(table);
      return wrap;
    }
    table.appendChild(el("thead", {}, [head]));
    table.appendChild(el("tbody", {}, [body]));
    wrap.appendChild(table);
    return wrap;
  }

  function decisionGraph() {
    var fields = [];
    var checks = [];
    if ((rule.hit || "all") === "all") {
      (rule.when_all || []).forEach(function (condition) {
        fieldsOf(condition).forEach(function (field) { remember(fields, field); });
        remember(checks, conditionText(condition) || "condition");
      });
    } else {
      (rule.table || []).forEach(function (item, index) {
        (item.when || []).forEach(function (expr) {
          identifiers(expr).forEach(function (field) { remember(fields, field); });
        });
        remember(checks, "row " + (index + 1) + ": " + ((item.when || []).filter(Boolean).join(" and ") || "expression"));
      });
    }
    var graph = el("div", { class: "graph" });
    graph.appendChild(graphColumn("Fields", fields.length ? fields : ["no field yet"]));
    graph.appendChild(el("div", { class: "graph-arrow", text: "→" }));
    graph.appendChild(graphColumn("Checks", checks.length ? checks : ["no check yet"]));
    graph.appendChild(el("div", { class: "graph-arrow", text: "→" }));
    graph.appendChild(graphColumn("Payable", ["hit " + (rule.hit || "all"), hitText[rule.hit || "all"] || ""]));
    return graph;
  }

  function graphColumn(title, items) {
    var column = el("div", { class: "graph-col" });
    column.appendChild(el("p", { class: "meta", text: title }));
    items.forEach(function (item) {
      column.appendChild(el("div", { class: "node", text: item }));
    });
    return column;
  }

  function fieldsOf(condition) {
    if (condition.op === "expr") return identifiers(condition.expr);
    var found = [];
    if (condition.field) found.push(condition.field);
    if (condition.other) found.push(condition.other);
    return found;
  }

  function identifiers(text) {
    var found = [];
    String(text || "").replace(/"[^"]*"/g, " ").replace(/[A-Za-z_][A-Za-z0-9_]*/g, function (word) {
      if (word !== "and" && word !== "or" && word !== "not" && word !== "in" && word !== "present") remember(found, word);
    });
    return found;
  }

  function remember(list, value) {
    if (value && list.indexOf(value) === -1) list.push(value);
  }

  function conditionText(condition) {
    if (condition.op === "expr") return condition.expr || "";
    if (condition.op === "present") return "present(" + condition.field + ")";
    if (condition.op === "eq") return condition.field + " == " + literal(condition.value);
    if (condition.op === "in") return condition.field + " in [" + splitWords(condition.value).map(literal).join(", ") + "]";
    var right = condition.other || (condition.value === "" || condition.value == null ? "" : literal(condition.value));
    if (condition.op === "lte") return condition.field + " <= " + right;
    if (condition.op === "gte") return condition.field + " >= " + right;
    return condition.field || "";
  }

  function literal(value) {
    var text = value == null ? "" : String(value);
    if (text !== "" && !isNaN(Number(text))) return text;
    return '"' + text.replace(/"/g, "") + '"';
  }

  function fixtureRow(fixture, index, author) {
    var row = el("div", { class: "fixture" });
    row.appendChild(inputControl(fixture.name, author, function (value) { fixture.name = value; }));
    var check = el("label", { class: "check" });
    var box = el("input", { type: "checkbox" });
    box.checked = Boolean(fixture.payable);
    box.disabled = !author;
    box.addEventListener("change", function () { fixture.payable = box.checked; });
    check.appendChild(box);
    check.appendChild(document.createTextNode("payable"));
    row.appendChild(check);
    row.appendChild(inputControl(typeof fixture.reasons === "string" ? fixture.reasons : (fixture.reasons || []).join(", "), author, function (value) { fixture.reasons = value; }));
    var fields = el("div", { class: "row-fields" });
    fieldsFor(rule.record).forEach(function (field) {
      fields.appendChild(textField(field, fixture.row[field] == null ? "" : String(fixture.row[field]), author, function (value) {
        fixture.row[field] = value;
      }));
    });
    row.appendChild(fields);
    if (author) row.appendChild(el("button", { type: "button", text: "Remove fixture", onclick: function () {
      rule.fixtures.splice(index, 1);
      render();
    } }));
    return row;
  }

  function postRule(path) {
    post(path, { person: personSelect.value, rule: payloadRule() }).then(refresh);
  }

  function postId(path) {
    post(path, { person: personSelect.value, id: rule.id }).then(refresh);
  }

  function payloadRule() {
    var body = {
      id: rule.id,
      tool: rule.tool,
      version: Number(rule.version),
      record: rule.record,
      corpus: rule.corpus,
      question: rule.question,
      cite: rule.cite,
      decline: rule.decline,
      when_payable: rule.when_payable || "",
      when_refused: rule.when_refused || "",
      when_missing: rule.when_missing || "",
      when_unnamed: rule.when_unnamed || "",
      when_declined: rule.when_declined || "",
      asks: String(rule.asks || "").split("\n").map(function (line) { return line.trim(); }).filter(Boolean),
      answer_when_query_has: splitWords(rule.answer_when_query_has),
      decline_when_query_has: splitWords(rule.decline_when_query_has),
      fixtures: rule.fixtures.map(function (fixture) {
        var row = {};
        fieldsFor(rule.record).forEach(function (field) {
          row[field] = fixture.row[field] === "" ? null : fixture.row[field];
        });
        return {
          name: fixture.name,
          payable: Boolean(fixture.payable),
          reasons: splitWords(fixture.reasons),
          row: row
        };
      })
    };
    if ((rule.hit || "all") === "all") {
      body.when_all = (rule.when_all || []).map(function (condition) {
        if (condition.op === "expr") return { op: "expr", expr: condition.expr || "", reason: condition.reason };
        var item = { field: condition.field, op: condition.op, reason: condition.reason };
        if (condition.other) item.other = condition.other;
        else if (condition.op === "in") item.value = splitWords(condition.value);
        else if (condition.value !== "") item.value = condition.value;
        return item;
      });
    } else {
      body.hit = rule.hit;
      body.table = (rule.table || []).map(function (item) {
        return {
          when: (item.when || []).map(function (expr) { return String(expr).trim(); }).filter(Boolean),
          payable: Boolean(item.payable),
          reason: item.reason || ""
        };
      });
    }
    return body;
  }

  function renderUsers() {
    var directory = personSelect.value === "openfga";
    var sheet = el("div", { class: "sheet" });
    if (catalog.user_error) sheet.appendChild(el("p", { class: "warn", text: catalog.user_error }));
    sheet.appendChild(el("div", { class: "person meta" }, [
      el("span", { text: "Id" }),
      el("span", { text: "Group" })
    ]));
    users.forEach(function (person, index) {
      var row = el("div", { class: "person" });
      row.appendChild(inputControl(person.id, directory, function (value) { person.id = value; }));
      row.appendChild(inputControl(person.group, directory, function (value) { person.group = value; }));
      if (directory) row.appendChild(el("button", { type: "button", text: "Remove", onclick: function () {
        users.splice(index, 1);
        render();
      } }));
      sheet.appendChild(row);
    });
    if (directory) {
      sheet.appendChild(el("button", { type: "button", class: "add", text: "Add user", onclick: function () {
        users.push({ id: "", group: "accounts-payable" });
        render();
      } }));
    } else {
      sheet.appendChild(el("p", { class: "meta", text: "Users belong to the directory editor." }));
    }
    var actions = el("div", { class: "actions" });
    if (directory) {
      actions.appendChild(action("Save draft", function () { post("/api/users/save", userBody()).then(refresh); }));
      actions.appendChild(action("Submit for review", function () { post("/api/users/submit", userBody()).then(refresh); }));
      actions.appendChild(action("Send back", function () { post("/api/users/reject", { person: personSelect.value }).then(refresh); }));
      actions.appendChild(action("Publish", function () { post("/api/users/publish", { person: personSelect.value }).then(refresh); }));
    }
    sheet.appendChild(actions);
    var draft = catalog.user_draft;
    sheet.appendChild(el("p", { class: "meta", text: draft
      ? (draft.status === "pending_review" ? "In review. Publish writes the submitted list, then the ask screen can offer those people." : "Draft. The ask screen is unchanged.")
      : "Showing policy/users.yaml." }));
    panels.users.replaceChildren(group("Users", [sheet]));
  }

  function userBody() {
    return { person: personSelect.value, users: users.map(copyUser) };
  }

  function editorUsers(body) {
    var draft = body.user_draft;
    if (draft && draft.users) return draft.users.map(copyUser);
    return (body.users || []).map(copyUser);
  }

  function renderTuples() {
    var directory = personSelect.value === "openfga";
    var sheet = el("div", { class: "sheet" });
    if (catalog.tuple_drift) sheet.appendChild(el("p", { class: "warn", text: catalog.tuple_drift }));
    if (catalog.tuple_error) sheet.appendChild(el("p", { class: "warn", text: catalog.tuple_error }));
    tuples.forEach(function (tuple, index) {
      var row = el("div", { class: "tuple" });
      row.appendChild(inputControl(tuple.user, directory, function (value) { tuple.user = value; }));
      row.appendChild(selectControl(tuple.relation, catalog.relations.map(function (item) { return item.name; }), directory, function (value) { tuple.relation = value; }));
      row.appendChild(inputControl(tuple.object, directory, function (value) { tuple.object = value; }));
      if (directory) row.appendChild(el("button", { type: "button", text: "Remove", onclick: function () {
        tuples.splice(index, 1);
        render();
      } }));
      sheet.appendChild(row);
    });
    if (directory) {
      sheet.appendChild(el("button", { type: "button", class: "add", text: "Add tuple", onclick: function () {
        tuples.push({ user: "user:", relation: "member", object: "group:" });
        render();
      } }));
    }
    var actions = el("div", { class: "actions" });
    if (directory) {
      actions.appendChild(action("Save draft", function () { post("/api/tuples/save", tupleBody()).then(refresh); }));
      actions.appendChild(action("Submit for review", function () { post("/api/tuples/submit", tupleBody()).then(refresh); }));
      actions.appendChild(action("Send back", function () { post("/api/tuples/reject", { person: personSelect.value }).then(refresh); }));
      actions.appendChild(action("Publish", function () { post("/api/tuples/publish", { person: personSelect.value }).then(refresh); }));
    } else {
      sheet.appendChild(el("p", { class: "meta", text: "Tuples belong to the directory editor." }));
    }
    sheet.appendChild(actions);
    var draft = catalog.tuple_draft;
    sheet.appendChild(el("p", { class: "meta", text: draft
      ? (draft.status === "pending_review" ? "In review. Publish writes the submitted list, then the next check uses it." : "Draft. The live store is unchanged.")
      : "Showing policy/tuples.yaml." }));
    var expectations = el("ul", { class: "expectations" });
    catalog.expectations.forEach(function (line) {
      expectations.appendChild(el("li", { text: line }));
    });
    panels.tuples.replaceChildren(
      group("Tuples", [sheet]),
      group("Assertions a publish has to pass", [expectations])
    );
  }

  function tupleBody() {
    return { person: personSelect.value, tuples: tuples.map(copyTuple) };
  }

  function renderModel() {
    var directory = personSelect.value === "openfga";
    var sheet = el("div", { class: "sheet" });
    var running = catalog.model.running_id || "not set";
    sheet.appendChild(el("p", { class: "meta", text: "Running model id " + running + ". This screen does not change it." }));
    if (catalog.model.running_error) sheet.appendChild(el("p", { class: "warn", text: catalog.model.running_error }));
    var area = el("textarea", { class: "model", spellcheck: "false" });
    area.value = modelText;
    area.disabled = !directory;
    area.addEventListener("input", function () {
      modelText = area.value;
      modelDirty = true;
    });
    sheet.appendChild(area);
    var actions = el("div", { class: "actions" });
    if (directory) {
      actions.appendChild(action("Save proposal", saveModel));
      actions.appendChild(action("Check", function () { post("/api/model/check", { person: personSelect.value }).then(show); }));
      actions.appendChild(action("Use on next start", function () { post("/api/model/stage", { person: personSelect.value }).then(refresh); }));
    } else {
      sheet.appendChild(el("p", { class: "meta", text: "The model belongs to the directory editor." }));
    }
    sheet.appendChild(actions);
    sheet.appendChild(el("p", { class: "meta", text: modelDirty
      ? "Unsaved. Check and Use on next start read the saved proposal."
      : "A saved proposal is model/proposed.json. Use on next start writes model/authorization-model.json after the assertions pass." }));
    panels.model.replaceChildren(group("Model", [sheet]));
  }

  function saveModel() {
    var parsed;
    try {
      parsed = JSON.parse(modelText);
    } catch (exc) {
      note("The model is not JSON.", true);
      return;
    }
    post("/api/model/save", { person: personSelect.value, model: parsed }).then(function (result) {
      if (result.ok) modelDirty = false;
      refresh(result);
    });
  }

  function refresh(result) {
    show(result);
    if (result.ok) {
      var keepRule = rule ? rule.id : "";
      var keepTuples = tuples.map(copyTuple);
      var keepUsers = users.map(copyUser);
      var keepModel = modelText;
      var dirty = modelDirty;
      fetch(api("/api/state")).then(function (response) {
        return response.json().then(function (body) { return { ok: response.ok, body: body }; });
      }).then(function (next) {
        if (!next.ok) return;
        catalog = next.body;
        var publishedTuples = result.body.status && result.body.status.indexOf("policy/tuples.yaml") !== -1;
        var publishedUsers = result.body.status && result.body.status.indexOf("policy/users.yaml") !== -1;
        tuples = publishedTuples ? (catalog.tuples || []).map(copyTuple) : keepTuples;
        users = publishedUsers ? (catalog.users || []).map(copyUser) : keepUsers;
        modelText = keepModel;
        modelDirty = dirty;
        if (keepRule) {
          var draft = findDraft(keepRule);
          var published = catalog.rules.find(function (item) { return item.id === keepRule; });
          if (draft) rule = copyRule(draft.rule);
          else if (published) rule = copyRule(published);
        }
        render();
      });
    }
  }

  function post(path, body) {
    return fetch(api(path), {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().then(function (payload) { return { ok: response.ok, body: payload }; });
    }).catch(function () {
      return { ok: false, body: { error: "The policy screen could not be reached." } };
    });
  }

  function show(result) {
    if (!result) return;
    note(result.ok ? result.body.status : (result.body.error || "The change was refused."), !result.ok);
  }

  function note(text, bad) {
    status.hidden = false;
    status.textContent = text;
    status.className = bad ? "status warn" : "status";
  }

  function findDraft(id) {
    return (catalog.drafts || []).find(function (draft) { return draft.rule.id === id; });
  }

  function fieldsFor(record) {
    var connector = (catalog.connectors || []).find(function (item) { return item.name === record; });
    return connector ? connector.fields : [];
  }

  function copyRule(source) {
    return {
      id: source.id,
      tool: source.tool,
      version: source.version,
      record: source.record,
      corpus: source.corpus,
      question: source.question || "",
      cite: source.cite || "",
      decline: source.decline || "",
      when_payable: source.when_payable || "",
      when_refused: source.when_refused || "",
      when_missing: source.when_missing || "",
      when_unnamed: source.when_unnamed || "",
      when_declined: source.when_declined || "",
      asks: Array.isArray(source.asks) ? source.asks.join("\n") : (source.asks || ""),
      answer_when_query_has: words(source.answer_when_query_has),
      decline_when_query_has: words(source.decline_when_query_has),
      hit: source.hit || "all",
      when_all: (source.when_all || []).map(function (condition) {
        return {
          field: condition.field,
          op: condition.op,
          value: Array.isArray(condition.value) ? condition.value.join(", ") : (condition.value == null ? "" : String(condition.value)),
          other: condition.other || "",
          expr: condition.expr || "",
          reason: condition.reason || ""
        };
      }),
      table: (source.table || []).map(function (item) {
        var when = item.when;
        if (typeof when === "string") when = [when];
        return {
          when: (when && when.length ? when : [""]).map(function (expr) { return String(expr); }),
          payable: Boolean(item.payable),
          reason: item.reason || ""
        };
      }),
      fixtures: (source.fixtures || []).map(function (fixture) {
        var row = {};
        Object.keys(fixture.row || {}).forEach(function (key) {
          row[key] = fixture.row[key] == null ? "" : String(fixture.row[key]);
        });
        return {
          name: fixture.name,
          payable: Boolean(fixture.payable),
          reasons: Array.isArray(fixture.reasons) ? fixture.reasons.join(", ") : (fixture.reasons || ""),
          row: row
        };
      })
    };
  }

  function copyTuple(tuple) {
    return { user: tuple.user, relation: tuple.relation, object: tuple.object };
  }

  function copyUser(person) {
    return { id: person.id, group: person.group };
  }

  function words(value) {
    return Array.isArray(value) ? value.join(", ") : (value || "");
  }

  function splitWords(value) {
    return String(value || "").split(",").map(function (part) { return part.trim(); }).filter(Boolean);
  }

  function pretty(value) {
    return JSON.stringify(value, null, 2);
  }

  function action(label, onclick) {
    return el("button", { type: "button", text: label, onclick: onclick });
  }

  function textField(label, value, enabled, oninput) {
    var field = el("label", { class: "field" });
    field.appendChild(el("span", { text: label }));
    field.appendChild(inputControl(value, enabled, oninput));
    return field;
  }

  function areaField(label, value, enabled, oninput) {
    var field = el("label", { class: "field wide" });
    field.appendChild(el("span", { text: label }));
    var area = el("textarea");
    area.value = value || "";
    area.disabled = !enabled;
    area.addEventListener("input", function () { oninput(area.value); });
    field.appendChild(area);
    return field;
  }

  function selectField(label, value, options, enabled, onchange) {
    var field = el("label", { class: "field" });
    field.appendChild(el("span", { text: label }));
    field.appendChild(selectControl(value, options, enabled, onchange));
    return field;
  }

  function inputControl(value, enabled, oninput) {
    var input = el("input", { type: "text" });
    input.value = value == null ? "" : String(value);
    input.disabled = !enabled;
    input.addEventListener("input", function () { oninput(input.value); });
    return input;
  }

  function selectControl(value, options, enabled, onchange) {
    var select = el("select");
    options.forEach(function (optionValue) {
      var option = document.createElement("option");
      option.value = optionValue;
      option.textContent = optionValue;
      select.appendChild(option);
    });
    select.value = value;
    select.disabled = !enabled;
    select.addEventListener("change", function () { onchange(select.value); });
    return select;
  }

  function group(title, children) {
    return el("section", { class: "group" }, [
      el("h2", { text: title })
    ].concat(children || []));
  }

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      if (key === "class") node.className = attrs[key];
      else if (key === "text") node.textContent = attrs[key];
      else if (key.indexOf("on") === 0) node.addEventListener(key.slice(2).toLowerCase(), attrs[key]);
      else node.setAttribute(key, attrs[key]);
    });
    (children || []).forEach(function (child) {
      if (child) node.appendChild(child);
    });
    return node;
  }
})();
