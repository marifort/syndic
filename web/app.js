(function () {
  var askTab = document.getElementById("tab-ask");
  var recordTab = document.getElementById("tab-record");
  var logTab = document.getElementById("tab-log");
  var policyTab = document.getElementById("tab-policy");
  var productTab = document.getElementById("tab-product");
  var askPanel = document.getElementById("panel-ask");
  var recordPanel = document.getElementById("panel-record");
  var logPanel = document.getElementById("panel-log");
  var policyPanel = document.getElementById("panel-policy");
  var productPanel = document.getElementById("panel-product");
  var policyFrame = document.getElementById("policy-frame");
  var shell = document.querySelector(".app");
  var screenPerson = document.getElementById("screen-person");
  var status = document.getElementById("status");
  var thread = document.getElementById("thread");
  var askForm = document.getElementById("ask-form");
  var questionInput = document.getElementById("question");
  var ruleSelect = document.getElementById("rule");
  var userSelect = document.getElementById("user");
  var roleSelect = document.getElementById("role");
  var askSubmit = document.getElementById("ask-submit");
  var viaPlanner = document.getElementById("via-planner");
  var roleDefaults = { alice: "accounts-payable", bob: "engineering" };
  var callerFor = "";
  var prompts = document.getElementById("prompts");
  var askHead = document.getElementById("ask-head");
  var askLog = document.getElementById("ask-log");
  var askResults = document.getElementById("ask-results");
  var asks = [];
  var askSelected = 0;
  var log = document.getElementById("log");
  var logStatus = document.getElementById("log-status");
  var detail = document.getElementById("detail");
  var detailGroup = document.getElementById("detail-group");
  var productStatus = document.getElementById("product-status");
  var productBody = document.getElementById("product-body");
  var rules = document.getElementById("rules");
  var parameters = document.getElementById("parameters");
  var decisions = [];
  var catalog = null;
  var loginOn = false;
  var signedIn = false;
  var signinGate = document.getElementById("signin-gate");

  function tone(value) {
    if (value === "true" || value === true) return "is-true";
    if (value === "false" || value === false) return "is-false";
    return "is-muted";
  }

  function roleLabel(role) {
    var value = role || "";
    if (/^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/.test(value)) {
      return value;
    }
    return value.replace(/-/g, " ");
  }

  function fillSelect(select, values, selected, label) {
    var current = selected || select.value;
    select.replaceChildren();
    values.forEach(function (value) {
      var option = document.createElement("option");
      option.value = value;
      option.textContent = label ? label(value) : value;
      select.appendChild(option);
    });
    if (values.indexOf(current) >= 0) select.value = current;
  }

  function loadPeople() {
    fetch("/api/people").then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      if (!result.ok || !result.body.users) return;
      var ids = [];
      var defaults = {};
      result.body.users.forEach(function (person) {
        if (!defaults[person.id]) {
          defaults[person.id] = person.group;
          ids.push(person.id);
        }
      });
      if (!ids.length) return;
      roleDefaults = defaults;
      fillSelect(userSelect, ids, screenPerson.value === "bob" ? "bob" : userSelect.value);
      fillSelect(roleSelect, result.body.roles || [], roleDefaults[userSelect.value] || roleSelect.value, roleLabel);
      applyPerson();
    }).catch(function () {});
  }

  function selectedUser() {
    return userSelect.value || "alice";
  }

  function selectedRole() {
    return roleSelect.value || roleDefaults[selectedUser()];
  }

  function allowedScreens() {
    if (screenPerson.value === "bob") return ["ask"];
    if (screenPerson.value === "auditor") return ["log", "policy", "product"];
    if (screenPerson.value === "controller" || screenPerson.value === "openfga") return ["policy"];
    return ["ask", "record"];
  }

  function applyPerson() {
    var allowed = allowedScreens();
    var buttons = { ask: askTab, record: recordTab, log: logTab, policy: policyTab, product: productTab };
    Object.keys(buttons).forEach(function (name) {
      buttons[name].hidden = allowed.indexOf(name) === -1;
    });
    var clerk = screenPerson.value === "alice" && !loginOn;
    userSelect.closest(".field").hidden = !clerk;
    roleSelect.closest(".field").hidden = !clerk;
    syncCaller();
  }

  function syncCaller() {
    var person = screenPerson.value;
    if (person !== "alice" && person !== "bob") return;
    if (callerFor === person) return;
    callerFor = person;
    userSelect.value = person;
    roleSelect.value = roleDefaults[person] || roleSelect.value;
  }

  function hopState(decision) {
    if (decision === "allow") return "is-allow";
    if (decision === "deny" || decision === "error") return "is-deny";
    return "is-open";
  }

  function hopHasPlanner(hops) {
    return (hops || []).some(function (hop) {
      var blob = [hop.hop, hop.actor, hop.object, hop.detail].join(" ");
      return blob.indexOf("planner") >= 0;
    });
  }

  function agentLane(hop, twoAgents) {
    if (!twoAgents) return "Agent";
    var actor = String(hop.actor || "");
    var object = String(hop.object || "");
    if (hop.hop === "planner" || actor.indexOf("planner-agent") >= 0) return "Planner";
    if (actor.indexOf("ap-agent") >= 0 || object.indexOf("ap-agent") >= 0) return "AP";
    if (hop.hop === "request" || (hop.hop === "token" && hop.permission === "assertion")) return "Planner";
    return "AP";
  }

  function hopEnds(hop, twoAgents) {
    var name = hop.hop || "";
    var object = hop.object || "";
    var permission = hop.permission || "";
    var detail = hop.detail || "";
    var agent = agentLane(hop, twoAgents);
    if (name === "request") return ["Person", twoAgents ? "Planner" : "Agent"];
    if (name === "spire") {
      if (detail.indexOf("verified") >= 0 || object.indexOf("pay-gateway") >= 0) return ["Gateway", "SPIRE"];
      return [agent, "SPIRE"];
    }
    if (name === "token" && permission === "issue") return ["Gateway", agent];
    if (name === "dpop") return [agent, "Gateway"];
    if (name === "planner") return twoAgents ? ["Planner", "AP"] : ["Agent", "Gateway"];
    if (name === "token" && permission === "assertion") return [twoAgents ? "Planner" : "Agent", "Gateway"];
    if (name === "token" || name === "initialize" || name === "tools/list") return [agent, "Gateway"];
    if (name === "openfga" || name === "corpus") return ["Gateway", "OpenFGA"];
    if (name === "approval") return ["Person", twoAgents ? "AP" : "Agent"];
    if (name === "policy") return ["Gateway", agent];
    if (name === "vault") return ["Gateway", "Vault"];
    if (name === "ledger") return ["Gateway", "Ledger"];
    if (name === "model") return [twoAgents ? "AP" : "Agent", "Model"];
    return ["Gateway", "Gateway"];
  }

  function hopTitle(hop) {
    var name = hop.hop || "";
    var permission = hop.permission || "";
    var object = hop.object || "";
    var detail = hop.detail || "";
    var user = hop.user || "the person";
    var role = hop.role || "the group";
    if (name === "request" && permission === "record") return "The person sent the prompt";
    if (name === "request") return "The person asked the question";
    if (name === "token" && permission === "assertion") return "The person arrived as a front-door token";
    if (name === "spire" && detail.indexOf("fresh workload") >= 0) return "The AP agent fetched a fresh workload token for MCP";
    if (name === "spire" && detail.indexOf("Gateway workload") >= 0) return "The gateway fetched its own workload token for Vault";
    if (name === "spire" && detail.indexOf("verified") >= 0) {
      if ((hop.actor || hop.object || "").indexOf("planner-agent") >= 0) return "The gateway verified the planner workload token";
      if ((hop.actor || hop.object || "").indexOf("ap-agent") >= 0) return "The gateway verified the AP agent workload token";
      return "The gateway verified the program token";
    }
    if (name === "spire") {
      if ((hop.actor || hop.object || "").indexOf("planner-agent") >= 0) return "The planner fetched its workload token";
      if ((hop.actor || hop.object || "").indexOf("ap-agent") >= 0) return "The AP agent fetched its workload token";
      return "The agent fetched its workload token";
    }
    if (name === "token" && permission === "exchange") return "The gateway accepted both proofs at the front door";
    if (name === "dpop" && hop.decision === "deny") return "The DPoP proof was refused";
    if (name === "dpop") {
      if ((hop.actor || "").indexOf("planner-agent") >= 0) return "The gateway bound the planner token to the DPoP key";
      if ((hop.actor || "").indexOf("ap-agent") >= 0) return "The gateway bound the AP agent token to the DPoP key";
      return "The gateway bound the token to the DPoP key";
    }
    if (name === "token" && permission === "issue") {
      if ((hop.actor || "").indexOf("planner-agent") >= 0) return "The gateway issued the planner resource token";
      if ((hop.actor || "").indexOf("ap-agent") >= 0) return "The gateway issued the AP agent resource token";
      return "The gateway issued the resource token";
    }
    if (name === "token" && permission === "delegate") return "The gateway nested the prior program on the token";
    if (name === "token" && permission === "on-behalf-of") return "The resource door checked both proofs again";
    if (name === "token") return "The gateway checked a token";
    if (name === "planner") return "The planner exchanged the person's token first";
    if (name === "openfga" && permission === "member") return user + " is checked as a member of " + role;
    if (name === "openfga" && permission === "allowed_group") return role + " is checked for allowed_group on " + object;
    if (name === "openfga" && permission === "asker") return user + " is checked as asker on " + object;
    if (name === "openfga" && permission === "executor") return "The program is checked as executor on " + object;
    if (name === "openfga" && permission === "reader_group") return role + " is checked for reader_group on " + object;
    if (name === "openfga" && permission === "reader") return user + " is checked as reader on " + object;
    if (name === "openfga" && permission === "reader_agent") return "The program is checked as reader_agent on " + object;
    if (name === "openfga") return "OpenFGA checked " + (permission || "access") + " on " + object;
    if (name === "corpus") return "The payroll corpus stayed closed";
    if (name === "initialize") return "MCP initialize opened the resource door";
    if (name === "policy") return "search_policy returned the clause or the decline";
    if (name === "tools/list") return "The AP agent read the filter schema";
    if (name === "model" && permission === "where") return "The model named the filter";
    if (name === "model" && permission === "explanation") return "The model wrote the sentence";
    if (name === "model" && permission === "fields") return hop.decision === "deny" ? "The model did not fill the write columns" : "The model filled in the write columns";
    if (name === "model") return "The model answered";
    if (name === "approval" && permission === "pending") return "The write is waiting for the person";
    if (name === "approval" && permission === "approved") return hop.decision === "deny" ? "The approval was refused" : "The person approved these fields";
    if (name === "approval" && permission === "denied") return "The person denied this write";
    if (name === "approval" && permission === "replay") return "The same write token was presented again";
    if (name === "approval") return "The write waited for the person";
    if (name === "vault" && permission === "INSERT") return "Vault minted a write login, then took it back";
    if (name === "vault") return "Vault minted a one-query login, then took it back";
    if (name === "ledger" && permission === "INSERT") return hop.decision === "deny" ? "The ledger did not store the row" : "The gateway inserted the row";
    if (name === "ledger") return hop.decision === "deny" ? "The ledger returned no matching row" : "The gateway ran the connector SELECT";
    if (name === "rule") return "The published rule set payable";
    return name || "Hop";
  }

  function hopNote(hop) {
    var name = hop.hop || "";
    var permission = hop.permission || "";
    var object = hop.object || "";
    var detail = hop.detail || "";
    if (name === "request" && permission === "record") return "The person starts the call. The agent receives the prompt. The model has not been asked yet.";
    if (name === "request") return "The person starts the call. The agent receives the question. The model has not been asked yet.";
    if (name === "token" && permission === "assertion") return "This token names the person and the group. Its audience is pay-gateway, the front door. MCP, Postgres, and Vault never see it.";
    if (name === "spire" && detail.indexOf("fresh workload") >= 0) return "tools/list and tools/call need a new workload JWT beside the resource token. The actor inside that token has to be this same program.";
    if (name === "spire" && detail.indexOf("Gateway workload") >= 0) return "Only the gateway logs in to Vault. Audience is vault.syndic.example. The subject has to be the gateway SPIFFE ID.";
    if (name === "spire" && detail.indexOf("verified") >= 0) return "The program proof is a SPIFFE JWT, or a Kubernetes service-account token. Audience is pay-gateway. A token minted for Vault is refused here.";
    if (name === "spire") return "SPIRE names the program from the Unix user. In the lab, uid 1004 is the planner and uid 1001 is the AP agent. The workload JWT lasts two minutes.";
    if (name === "token" && permission === "exchange") return "POST /oauth/token is the front door. The person token and the program token both have audience pay-gateway. The requested audience for the new token is syndic.";
    if (name === "dpop" && hop.decision === "deny") return "Exchange requires a DPoP proof of the caller's key. A missing proof, a bad proof, or a proof from another key is refused. No resource token is issued.";
    if (name === "dpop") return "The caller sent a DPoP proof. The gateway wrote the key thumbprint into cnf.jkt. A copied token without that private key does not open POST /mcp. If malware sits inside the agent process, it can still use the key that process holds.";
    if (name === "token" && permission === "issue") return "The person stays sub. The program becomes act. Audience is syndic, the resource door. The person's original token is left behind.";
    if (name === "token" && permission === "delegate") return "A second program may hop once. The person stays the subject. The prior actor is nested inside act. A third hop is refused.";
    if (name === "token" && permission === "on-behalf-of" && detail.indexOf("DPoP") >= 0) return "POST /mcp is the resource door. Authorization: DPoP carries the syndic token and a fresh proof. X-Workload-SVID carries a fresh workload JWT. act has to match that workload. A copied token without the key does not open this door.";
    if (name === "token" && permission === "on-behalf-of") return "POST /mcp is the resource door. Authorization carries the syndic token. X-Workload-SVID carries a fresh workload JWT. act has to match that workload.";
    if (name === "planner") return "The planner may enter tool:console. It has no executor tuple on a ledger tool, so the AP agent makes the later tool call.";
    if (name === "openfga" && object === "tool:console") return "Exchange is allowed only when the person, the group, and the program all pass on tool:console. Both names have to pass.";
    if (name === "openfga" && object.indexOf("tool:") === 0) return "The named tool is checked again. A person who may enter tool:console still needs asker and allowed_group on this tool, and the program still needs executor.";
    if (name === "openfga" && object === "corpus:payroll") return hop.decision === "deny" ? "This deny is required. corpus:payroll has no reader tuple, so the payroll memo is not opened. The call continues." : "A payroll reader grant would stop this tool. The memo stays closed.";
    if (name === "openfga" && object.indexOf("corpus:") === 0) return "The clause comes from a corpus the person and the program may read. Vault is not called on search_policy.";
    if (name === "openfga") return "OpenFGA decides the person, the group, and the program. A missing tuple is a refusal.";
    if (name === "corpus") return "The tool refuses to open payroll even if a reader tuple were ever granted.";
    if (name === "initialize") return "initialize returns protocol metadata only. It checks neither token. The model never receives either token.";
    if (name === "policy") return "The selected rule's words choose the clause or the decline. A decline word wins. The ledger is not opened on this hop.";
    if (name === "tools/list") return "The agent has no connector file. tools/list publishes the columns a filter may name. OpenFGA is not asked per tool on this call. The later tools/call is the check.";
    if (name === "model" && permission === "where") return "The model sees the question and the identifying columns. It returns a where list. It does not receive a token, and it does not send SQL.";
    if (name === "model" && permission === "explanation") return "payable and the headline are already set. The model writes the sentence under that flag. It still holds no token or password.";
    if (name === "model" && permission === "fields") return "The model sees the sentence and the write columns. It returns JSON. It does not receive a token, and it does not write SQL.";
    if (name === "approval" && permission === "pending") return "Vault is not called yet. The row is written only after the person approves these exact fields.";
    if (name === "approval" && permission === "approved") return hop.decision === "deny" ? "The approval did not match this person, this program, these fields, or this token." : "The approval is bound to the person, the program, the tool, the field digest, and the token. The write token is single use.";
    if (name === "approval" && permission === "denied") return "Deny writes nothing. Vault is not called.";
    if (name === "approval" && permission === "replay") return "A write token writes once. A later presentation is refused, and the ledger is not opened again.";
    if (name === "approval") return "The first call returns the fields. A person has to approve them. The model cannot approve.";
    if (name === "vault" && permission === "INSERT") return "Vault mints a throwaway Postgres user that can insert this row. The gateway uses it, revokes the lease, and only then builds the JSON. The password is not in the answer.";
    if (name === "vault") return "Vault mints a throwaway Postgres user for this query. The gateway uses it, revokes the lease, and only then builds the JSON. The password is not in the answer.";
    if (name === "ledger" && permission === "INSERT" && hop.decision === "deny") return "The insert was refused. The role is still revoked before the result. payable is not evaluated.";
    if (name === "ledger" && permission === "INSERT") return "The session is stamped with the person's name. The connector INSERT is fixed. The caller cannot send SQL. payable is not evaluated.";
    if (name === "ledger" && hop.decision === "deny") return "Zero matching rows still drop the role. The rule's missing case is used after the credential is gone.";
    if (name === "ledger") return "The session is stamped with the person's name. The connector SELECT is fixed. The caller cannot filter on a decide column such as vendor status or remaining balance.";
    if (name === "rule") return "The published rule runs once per row, after revoke. The hit policy sets payable. The model does not set the flag.";
    return detail;
  }

  function renderHops(hops) {
    if (!hops || !hops.length) return null;
    var twoAgents = hopHasPlanner(hops);
    var order = twoAgents
      ? ["Person", "Planner", "AP", "SPIRE", "Gateway", "OpenFGA", "Vault", "Ledger", "Model"]
      : ["Person", "Agent", "SPIRE", "Gateway", "OpenFGA", "Vault", "Ledger", "Model"];
    var messages = hops.map(function (hop) {
      var ends = hopEnds(hop, twoAgents);
      return { hop: hop, from: ends[0], to: ends[1] };
    });
    var present = {};
    messages.forEach(function (message) {
      present[message.from] = true;
      present[message.to] = true;
    });
    var lanes = order.filter(function (name) { return present[name]; });
    var wrap = document.createElement("div");
    wrap.className = "hops";
    var label = document.createElement("p");
    label.className = "kicker";
    label.textContent = "Sequence";
    var intro = document.createElement("p");
    intro.className = "seq-intro";
    intro.textContent = "Each step is one hop on this call. Green allowed. Red refused. A payroll deny is the closed corpus, and a successful call continues. A pending write waits for the person.";
    var diagram = document.createElement("div");
    diagram.className = "seq";
    diagram.style.setProperty("--lanes", String(lanes.length));
    var heads = document.createElement("div");
    heads.className = "seq-heads";
    lanes.forEach(function (name) {
      var head = document.createElement("div");
      head.className = "seq-head";
      head.textContent = name;
      heads.appendChild(head);
    });
    var stage = document.createElement("div");
    stage.className = "seq-stage";
    lanes.forEach(function (name, index) {
      var lane = document.createElement("span");
      lane.className = "seq-lane";
      lane.style.left = ((index + 0.5) * 100 / lanes.length) + "%";
      stage.appendChild(lane);
    });
    var flow = document.createElement("ol");
    flow.className = "seq-flow";
    flow.setAttribute("aria-label", "Sequence of hops");
    messages.forEach(function (message, index) {
      var from = lanes.indexOf(message.from);
      var to = lanes.indexOf(message.to);
      var hop = message.hop;
      var step = document.createElement("li");
      step.className = "seq-msg";
      var copy = document.createElement("div");
      copy.className = "seq-copy";
      var caption = document.createElement("p");
      caption.className = "seq-caption " + hopState(hop.decision);
      caption.textContent = (index + 1) + "  " + hopTitle(hop) + "  ·  " + (hop.decision || "");
      var parties = document.createElement("p");
      parties.className = "seq-parties";
      parties.textContent = message.from + " → " + message.to;
      var values = document.createElement("p");
      values.className = "seq-values";
      values.textContent = [hop.user, hop.role, hop.permission, hop.object].filter(Boolean).join(" · ");
      copy.appendChild(caption);
      copy.appendChild(parties);
      copy.appendChild(values);
      if (hop.detail) {
        var detail = document.createElement("p");
        detail.className = "seq-detail";
        detail.textContent = hop.detail;
        copy.appendChild(detail);
      }
      var note = document.createElement("p");
      note.className = "seq-note";
      note.textContent = hopNote(hop);
      copy.appendChild(note);
      var arrow = document.createElement("div");
      arrow.className = "seq-arrow";
      var start = Math.min(from, to);
      var end = Math.max(from, to);
      if (from === to) {
        arrow.classList.add("is-self");
        arrow.style.left = ((from + 0.5) * 100 / lanes.length) + "%";
      } else {
        arrow.style.left = ((start + 0.5) * 100 / lanes.length) + "%";
        arrow.style.width = ((end - start) * 100 / lanes.length) + "%";
      }
      var shaft = document.createElement("span");
      shaft.className = "seq-shaft " + hopState(hop.decision) + (from === to ? " is-self" : (from < to ? " is-right" : " is-left"));
      arrow.appendChild(shaft);
      step.appendChild(copy);
      step.appendChild(arrow);
      flow.appendChild(step);
    });
    stage.appendChild(flow);
    diagram.appendChild(heads);
    diagram.appendChild(stage);
    wrap.appendChild(label);
    wrap.appendChild(intro);
    wrap.appendChild(diagram);
    return wrap;
  }

  function fillFacts(list, facts) {
    list.replaceChildren();
    (facts || []).forEach(function (fact) {
      var term = document.createElement("dt");
      var value = document.createElement("dd");
      term.textContent = fact.label;
      value.textContent = fact.value;
      list.appendChild(term);
      list.appendChild(value);
    });
  }

  function rowSheet(row) {
    var block = document.createElement("div");
    block.className = "verdict row-verdict";
    var headline = document.createElement("p");
    headline.className = "headline";
    headline.textContent = row.headline || "";
    var flag = document.createElement("p");
    flag.className = "flag";
    flag.appendChild(document.createTextNode("payable "));
    var payable = document.createElement("span");
    var value = row.payable === true ? "true" : row.payable === false ? "false" : String(row.payable || "");
    payable.textContent = value;
    payable.className = tone(value);
    flag.appendChild(payable);
    var facts = document.createElement("dl");
    facts.className = "facts";
    fillFacts(facts, row.facts);
    block.appendChild(headline);
    block.appendChild(flag);
    block.appendChild(facts);
    return block;
  }

  function showAnswer(record) {
    var article = document.createElement("article");
    article.className = "sheet turn";
    var question = document.createElement("p");
    question.className = "question";
    question.textContent = record.question || "";
    var verdict = document.createElement("div");
    verdict.className = "verdict";
    var headline = document.createElement("p");
    headline.className = "headline";
    headline.textContent = record.headline || "";
    var flag = document.createElement("p");
    flag.className = "flag";
    flag.appendChild(document.createTextNode("payable "));
    var payable = document.createElement("span");
    payable.textContent = record.payable || "";
    payable.className = tone(record.payable);
    flag.appendChild(payable);
    verdict.appendChild(headline);
    verdict.appendChild(flag);
    var facts = document.createElement("dl");
    facts.className = "facts";
    fillFacts(facts, record.facts);
    var policy = document.createElement("div");
    policy.className = "block";
    var policyLabel = document.createElement("p");
    policyLabel.className = "kicker";
    policyLabel.textContent = "Policy";
    var clause = document.createElement("p");
    clause.className = "body";
    clause.textContent = record.clause || "";
    policy.appendChild(policyLabel);
    policy.appendChild(clause);
    var explanationBlock = document.createElement("div");
    explanationBlock.className = "block";
    var explanationLabel = document.createElement("p");
    explanationLabel.className = "kicker";
    explanationLabel.textContent = "Explanation";
    var explanation = document.createElement("p");
    explanation.className = "quiet";
    explanation.textContent = record.explanation || record.model_error || "";
    explanationBlock.appendChild(explanationLabel);
    explanationBlock.appendChild(explanation);
    var asked = document.createElement("p");
    asked.className = "asked";
    asked.textContent = record.asked || "";
    article.appendChild(question);
    if ((record.rows || []).length > 1) {
      record.rows.forEach(function (row) {
        article.appendChild(rowSheet(row));
      });
    } else {
      article.appendChild(verdict);
      article.appendChild(facts);
    }
    article.appendChild(policy);
    article.appendChild(explanationBlock);
    if (record.statement) {
      var query = document.createElement("div");
      query.className = "block";
      var queryLabel = document.createElement("p");
      queryLabel.className = "kicker";
      queryLabel.textContent = "Query";
      var queryBody = document.createElement("p");
      queryBody.className = "body code";
      queryBody.textContent = record.statement;
      query.appendChild(queryLabel);
      query.appendChild(queryBody);
      article.appendChild(query);
    }
    var hops = renderHops(record.hops);
    if (hops) article.appendChild(hops);
    article.appendChild(asked);
    return article;
  }

  function showAskDetail(record) {
    thread.replaceChildren();
    if (!record) return;
    thread.appendChild(showAnswer(record));
  }

  function renderAskLog() {
    askLog.replaceChildren();
    askHead.hidden = !asks.length;
    asks.forEach(function (record, index) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "log-row";
      button.setAttribute("aria-pressed", index === askSelected ? "true" : "false");
      var person = document.createElement("span");
      var role = document.createElement("span");
      var question = document.createElement("span");
      var result = document.createElement("span");
      person.textContent = record.display || record.person || "";
      role.className = "role";
      role.textContent = roleLabel(record.group || "");
      question.textContent = record.question || record.headline || "";
      result.textContent = record.payable || "";
      result.className = "result " + tone(record.payable);
      button.appendChild(person);
      button.appendChild(role);
      button.appendChild(question);
      button.appendChild(result);
      button.addEventListener("click", function () {
        askSelected = index;
        renderAskLog();
      });
      askLog.appendChild(button);
    });
    askResults.hidden = !asks.length;
    showAskDetail(asks[askSelected]);
  }

  function rememberAsk(record) {
    asks.unshift(record);
    askSelected = 0;
    renderAskLog();
  }

  function showDetail(record) {
    document.getElementById("detail-headline").textContent = record.headline || "";
    var payable = document.getElementById("detail-payable");
    payable.textContent = record.payable || "";
    payable.className = tone(record.payable);
    var facts = [
      { label: "Person", value: record.person || "" },
      { label: "Role", value: roleLabel(record.group || "") },
      { label: "Agent", value: record.agent || "" },
      { label: "Authorization", value: record.authorization || "" },
      { label: "Ledger", value: record.ledger || "" },
      { label: "Clause", value: record.clause || "" }
    ];
    fillFacts(document.getElementById("detail-facts"), facts);
    var hops = document.getElementById("detail-hops");
    hops.replaceChildren();
    var rendered = renderHops(record.hops);
    if (rendered) hops.appendChild(rendered);
    detail.hidden = false;
    detailGroup.hidden = false;
  }

  function renderLog() {
    log.replaceChildren();
    decisions.forEach(function (record, index) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "log-row";
      button.setAttribute("aria-pressed", index === 0 ? "true" : "false");
      var person = document.createElement("span");
      var role = document.createElement("span");
      var question = document.createElement("span");
      var result = document.createElement("span");
      person.textContent = record.person || "";
      role.className = "role";
      role.textContent = roleLabel(record.group || "");
      question.textContent = record.question || record.headline || "";
      result.textContent = record.payable || "";
      result.className = "result " + tone(record.payable);
      button.appendChild(person);
      button.appendChild(role);
      button.appendChild(question);
      button.appendChild(result);
      button.addEventListener("click", function () {
        log.querySelectorAll(".log-row").forEach(function (row) { row.setAttribute("aria-pressed", "false"); });
        button.setAttribute("aria-pressed", "true");
        showDetail(record);
      });
      log.appendChild(button);
    });
    if (decisions.length) showDetail(decisions[0]);
    else {
      detail.hidden = true;
      detailGroup.hidden = true;
    }
  }

  function promptButtons() {
    return prompts.querySelectorAll("[data-question]");
  }

  function setBusy(busy) {
    promptButtons().forEach(function (button) { button.disabled = busy; });
    questionInput.disabled = busy;
    userSelect.disabled = busy;
    roleSelect.disabled = busy;
    ruleSelect.disabled = busy;
    askSubmit.disabled = busy;
    if (viaPlanner) viaPlanner.disabled = busy;
    status.hidden = !busy;
    status.textContent = busy ? "Reading the ledger." : "";
  }

  function askQuestion(question) {
    var text = (question || "").trim();
    if (!text || askSubmit.disabled) return;
    setBusy(true);
    fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user: selectedUser(), role: selectedRole(), rule: selectedRule(), question: text, via_planner: !!(viaPlanner && viaPlanner.checked) })
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      setBusy(false);
      if (!result.ok) {
        rememberAsk({
          question: text,
          headline: "The question did not finish",
          payable: "not reached",
          clause: result.body.error || "The gateway did not answer.",
          explanation: "",
          person: selectedUser(),
          group: selectedRole(),
          asked: viaPlanner && viaPlanner.checked ? "Asked by " + selectedUser() + " through the planner agent, then the AP agent" : "Asked by " + selectedUser() + " through the AP agent",
          facts: []
        });
        return;
      }
      rememberAsk(result.body);
    }).catch(function () {
      setBusy(false);
        rememberAsk({
          question: text,
          headline: "The question did not finish",
          payable: "not reached",
          clause: "The screen could not reach the agent.",
          explanation: "",
          person: selectedUser(),
          group: selectedRole(),
          asked: "",
          facts: []
        });
    });
  }

  function selectedRule() {
    return ruleSelect.value || "";
  }

  function fillRules(items) {
    var current = selectedRule();
    ruleSelect.replaceChildren();
    (items || []).forEach(function (rule) {
      var option = document.createElement("option");
      option.value = rule.id;
      option.textContent = rule.id;
      ruleSelect.appendChild(option);
    });
    if (current && Array.prototype.some.call(ruleSelect.options, function (option) { return option.value === current; })) {
      ruleSelect.value = current;
    }
  }

  function questionsForRule(items) {
    var rule = selectedRule();
    return (items || []).filter(function (item) { return item.rule === rule; });
  }

  function fillQuestions(items) {
    prompts.replaceChildren();
    var shown = questionsForRule(items);
    var first = shown[0];
    questionInput.placeholder = first ? first.question : "Ask with the selected rule";
    shown.forEach(function (item) {
      var button = document.createElement("button");
      button.type = "button";
      button.setAttribute("data-question", item.question);
      button.textContent = item.question;
      button.addEventListener("click", function () {
        promptButtons().forEach(function (other) { other.setAttribute("aria-pressed", "false"); });
        button.setAttribute("aria-pressed", "true");
        questionInput.value = item.question;
        askQuestion(item.question);
      });
      prompts.appendChild(button);
    });
    if (!prompts.children.length) {
      status.hidden = false;
      status.textContent = "The published rule has no questions.";
    }
  }

  function renderRules(items) {
    rules.replaceChildren();
    (items || []).forEach(function (rule) {
      var card = document.createElement("article");
      card.className = "rule";
      var title = document.createElement("h2");
      title.textContent = rule.id + "  version " + rule.version;
      var meta = document.createElement("p");
      meta.className = "meta";
      meta.textContent = "Tool " + rule.tool + "  ·  record " + rule.record + "  ·  corpus " + (rule.corpus || "") + "  ·  hit " + (rule.hit || "all");
      var clause = document.createElement("p");
      clause.className = "body";
      clause.textContent = rule.cite || "";
      var list = document.createElement("ul");
      list.className = "conditions";
      if (rule.table && rule.table.length) {
        rule.table.forEach(function (row) {
          var item = document.createElement("li");
          item.textContent = row.when + " → " + (row.payable ? "payable" : "not payable") + ". ";
          var reason = document.createElement("span");
          reason.className = "reason";
          reason.textContent = row.reason || "";
          item.appendChild(reason);
          list.appendChild(item);
        });
      } else {
        (rule.conditions || []).forEach(function (condition) {
          var item = document.createElement("li");
          item.textContent = condition.text + ". ";
          var reason = document.createElement("span");
          reason.className = "reason";
          reason.textContent = condition.reason;
          item.appendChild(reason);
          list.appendChild(item);
        });
      }
      var words = document.createElement("p");
      words.className = "words";
      words.textContent = "Returns the clause when the question contains "
        + (rule.answer_when_query_has || []).join(", ")
        + ". Declines when it contains "
        + (rule.decline_when_query_has || []).join(", ")
        + ".";
      var fixtures = document.createElement("div");
      fixtures.className = "fixtures";
      (rule.fixtures || []).forEach(function (fixture) {
        var row = document.createElement("p");
        row.className = "meta";
        var why = fixture.payable ? "payable" : (fixture.reasons || []).join("; ");
        row.textContent = fixture.summary || (fixture.name + "  ·  " + why);
        fixtures.appendChild(row);
      });
      card.appendChild(title);
      card.appendChild(meta);
      card.appendChild(clause);
      card.appendChild(list);
      card.appendChild(words);
      card.appendChild(fixtures);
      rules.appendChild(card);
    });
  }

  function renderParameters(items) {
    parameters.replaceChildren();
    (items || []).forEach(function (item) {
      var row = document.createElement("div");
      row.className = "param-row";
      var name = document.createElement("span");
      var meaning = document.createElement("span");
      var value = document.createElement("span");
      name.className = "name";
      name.textContent = item.name;
      meaning.textContent = item.meaning || "";
      if (!item.value) {
        value.textContent = item.state;
        value.className = item.state === "missing" ? "param-missing" : "is-muted";
      } else {
        value.textContent = item.value;
        if (item.state === "default") value.className = "is-muted";
      }
      row.appendChild(name);
      row.appendChild(meaning);
      row.appendChild(value);
      parameters.appendChild(row);
    });
  }

  function showCatalog(body) {
    catalog = body;
    fillRules(body.rules);
    fillQuestions(body.questions);
    renderRules(body.rules);
    renderParameters(body.parameters);
    fillRecords(body.connectors);
    productStatus.hidden = true;
    productBody.hidden = false;
  }

  function loadProduct() {
    if (catalog) return;
    productStatus.hidden = false;
    productStatus.textContent = "Loading the rule and the parameters.";
    fetch("/api/product").then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      if (!result.ok) {
        productStatus.textContent = result.body.error || "The rule could not be loaded.";
        status.hidden = false;
        status.textContent = "The questions could not be loaded from the rule.";
        return;
      }
      showCatalog(result.body);
    }).catch(function () {
      productStatus.textContent = "The rule could not be loaded.";
      status.hidden = false;
      status.textContent = "The questions could not be loaded from the rule.";
    });
  }

  function showDetailLog() {
    logStatus.hidden = false;
    logStatus.textContent = "Loading the decision log.";
    fetch("/api/decisions").then(function (response) {
      return response.json();
    }).then(function (body) {
      logStatus.hidden = true;
      decisions = body.decisions || [];
      if (!decisions.length) {
        log.replaceChildren();
        detail.hidden = true;
        detailGroup.hidden = true;
        logStatus.hidden = false;
        logStatus.textContent = "No decisions yet. Ask a question first.";
        return;
      }
      renderLog();
    }).catch(function () {
      logStatus.hidden = false;
      logStatus.textContent = "The decision log could not be loaded.";
    });
  }

  var recordForm = document.getElementById("record-form");
  var recordKind = document.getElementById("record-kind");
  var recordIntro = document.getElementById("record-intro");
  var promptInput = document.getElementById("prompt");
  var recordSubmit = document.getElementById("record-submit");
  var recordPending = document.getElementById("record-pending");
  var pendingFacts = document.getElementById("pending-facts");
  var pendingNote = document.getElementById("pending-note");
  var pendingHops = document.getElementById("pending-hops");
  var recordApprove = document.getElementById("record-approve");
  var recordDeny = document.getElementById("record-deny");
  var pendingApproval = "";
  var lastApproval = "";
  var recordPrompts = document.getElementById("record-prompts");
  var recordStatus = document.getElementById("record-status");
  var recordThread = document.getElementById("record-thread");
  var recordHead = document.getElementById("record-head");
  var recordLog = document.getElementById("record-log");
  var recordResults = document.getElementById("record-results");
  var records = [];
  var recordSelected = 0;
  var tabNames = { ask: "ask", record: "record", log: "decisions", policy: "policy", product: "product" };
  var tabFromHash = { ask: "ask", record: "record", decisions: "log", policy: "policy", product: "product" };

  function recordTone(recorded) {
    if (recorded === true) return "is-true";
    if (recorded === false) return "is-false";
    return "is-muted";
  }

  function showRecord(record) {
    var article = document.createElement("article");
    article.className = "sheet turn";
    var question = document.createElement("p");
    question.className = "question";
    question.textContent = record.prompt || "";
    var verdict = document.createElement("div");
    verdict.className = "verdict";
    var headline = document.createElement("p");
    headline.className = "headline";
    headline.textContent = record.headline || "";
    var flag = document.createElement("p");
    flag.className = "flag";
    var mark = document.createElement("span");
    mark.className = recordTone(record.recorded);
    mark.textContent = record.recorded ? "recorded" : "not recorded";
    flag.appendChild(document.createTextNode((record.noun || "row").toLowerCase() + " "));
    flag.appendChild(mark);
    verdict.appendChild(headline);
    verdict.appendChild(flag);
    var facts = document.createElement("dl");
    facts.className = "facts";
    var shown = (record.facts || []).slice();
    if (record.authorization) shown.push({ label: "Authorization", value: record.authorization });
    if (record.ledger) shown.push({ label: "Ledger", value: record.ledger });
    shown.forEach(function (fact) {
      if (!fact || !fact.value) return;
      var term = document.createElement("dt");
      var value = document.createElement("dd");
      term.textContent = fact.label || "";
      value.textContent = fact.value;
      facts.appendChild(term);
      facts.appendChild(value);
    });
    var asked = document.createElement("p");
    asked.className = "asked";
    asked.textContent = record.asked || "";
    article.appendChild(question);
    article.appendChild(verdict);
    article.appendChild(facts);
    if (record.note) {
      var noteBlock = document.createElement("div");
      noteBlock.className = "block";
      var noteLabel = document.createElement("p");
      noteLabel.className = "kicker";
      noteLabel.textContent = "Model";
      var note = document.createElement("p");
      note.className = "quiet";
      note.textContent = record.note;
      noteBlock.appendChild(noteLabel);
      noteBlock.appendChild(note);
      article.appendChild(noteBlock);
    }
    var hops = renderHops(record.hops);
    if (hops) article.appendChild(hops);
    article.appendChild(asked);
    if (record.recorded && (record.approval_id || record.replay_of || lastApproval)) {
      var replay = document.createElement("button");
      replay.type = "button";
      replay.className = "replay-write";
      replay.textContent = "Replay this write";
      replay.addEventListener("click", function () {
        sendReplay(record.replay_of || record.approval_id || lastApproval);
      });
      article.appendChild(replay);
    }
    return article;
  }

  function showPending(record) {
    pendingApproval = record.approval_id || "";
    fillFacts(pendingFacts, record.facts || []);
    pendingNote.textContent = record.note || "The model filled the fields. A person has to approve them. The model cannot approve.";
    pendingHops.replaceChildren();
    var hops = renderHops(record.hops);
    if (hops) pendingHops.appendChild(hops);
    recordPending.hidden = !pendingApproval;
  }

  function hidePending() {
    pendingApproval = "";
    pendingHops.replaceChildren();
    recordPending.hidden = true;
  }

  function sendDecision(path) {
    if (!pendingApproval) return;
    var approvalId = pendingApproval;
    setRecordBusy(true);
    fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approval_id: approvalId })
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      setRecordBusy(false);
      hidePending();
      if (!result.ok) {
        rememberRecord({
          prompt: promptInput.value,
          headline: "Nothing was written",
          recorded: false,
          noun: (selectedRecord() || {}).noun || "row",
          note: (result.body && result.body.error) || "The write was refused.",
          ledger: "Not written.",
          asked: "Sent by alice through the AP agent"
        });
        return;
      }
      if (result.body && result.body.recorded) {
        lastApproval = result.body.replay_of || approvalId;
        result.body.approval_id = lastApproval;
      }
      rememberRecord(result.body);
    }).catch(function (error) {
      setRecordBusy(false);
      hidePending();
      rememberRecord({
        prompt: promptInput.value,
        headline: "Nothing was written",
        recorded: false,
        noun: (selectedRecord() || {}).noun || "row",
        note: String(error),
        ledger: "Not written.",
        asked: "Sent by alice through the AP agent"
      });
    });
  }

  function sendReplay(approvalId) {
    if (!approvalId) return;
    setRecordBusy(true);
    fetch("/api/record/replay", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approval_id: approvalId })
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      setRecordBusy(false);
      rememberRecord(result.body || {
        headline: "The replayed write was refused",
        recorded: false,
        noun: (selectedRecord() || {}).noun || "row"
      });
    }).catch(function (error) {
      setRecordBusy(false);
      rememberRecord({
        headline: "The replayed write was refused",
        recorded: false,
        note: String(error),
        noun: (selectedRecord() || {}).noun || "row"
      });
    });
  }

  function showRecordDetail(record) {
    recordThread.replaceChildren();
    if (!record) return;
    recordThread.appendChild(showRecord(record));
  }

  function renderRecordLog() {
    recordLog.replaceChildren();
    recordHead.hidden = !records.length;
    records.forEach(function (record, index) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "log-row record-row";
      button.setAttribute("aria-pressed", index === recordSelected ? "true" : "false");
      var kind = document.createElement("span");
      var prompt = document.createElement("span");
      var result = document.createElement("span");
      kind.className = "kind";
      kind.textContent = record.noun || "row";
      prompt.textContent = record.prompt || record.headline || "";
      result.textContent = record.recorded ? "recorded" : "not recorded";
      result.className = "result " + recordTone(record.recorded);
      button.appendChild(kind);
      button.appendChild(prompt);
      button.appendChild(result);
      button.addEventListener("click", function () {
        recordSelected = index;
        renderRecordLog();
      });
      recordLog.appendChild(button);
    });
    recordResults.hidden = !records.length;
    showRecordDetail(records[recordSelected]);
  }

  function rememberRecord(record) {
    records.unshift(record);
    recordSelected = 0;
    renderRecordLog();
  }

  function recordConnectors() {
    return ((catalog && catalog.connectors) || []).filter(function (item) { return item.write; });
  }

  function selectedRecord() {
    var name = recordKind.value;
    return recordConnectors().filter(function (item) { return item.name === name; })[0] || null;
  }

  function fillRecords(items) {
    var writable = (items || []).filter(function (item) { return item.write; });
    var current = recordKind.value;
    recordKind.replaceChildren();
    writable.forEach(function (item) {
      var option = document.createElement("option");
      option.value = item.name;
      option.textContent = item.noun || item.name;
      recordKind.appendChild(option);
    });
    if (current && Array.prototype.some.call(recordKind.options, function (option) { return option.value === current; })) {
      recordKind.value = current;
    }
    showRecordCopy();
  }

  function showRecordCopy() {
    var item = selectedRecord();
    recordPrompts.replaceChildren();
    if (!item) {
      recordIntro.textContent = "None of the connectors record a row.";
      promptInput.placeholder = "";
      recordSubmit.disabled = true;
      return;
    }
    var write = item.write;
    recordIntro.textContent = write.intro || "";
    var examples = write.examples || [];
    promptInput.placeholder = examples[0] || "";
    recordSubmit.disabled = false;
    examples.forEach(function (text) {
      var button = document.createElement("button");
      button.type = "button";
      button.setAttribute("data-prompt", text);
      button.textContent = text;
      recordPrompts.appendChild(button);
    });
  }

  function setRecordBusy(busy) {
    var item = selectedRecord();
    var noun = item && item.noun ? item.noun.toLowerCase() : "row";
    recordPrompts.querySelectorAll("button").forEach(function (button) { button.disabled = busy; });
    promptInput.disabled = busy;
    recordKind.disabled = busy;
    recordSubmit.disabled = busy || !item;
    recordStatus.hidden = !busy;
    recordStatus.textContent = busy ? "Recording the " + noun + "." : "";
  }

  function sendRecord(text) {
    var prompt = (text || "").trim();
    var item = selectedRecord();
    if (!prompt || !item || recordSubmit.disabled) return;
    setRecordBusy(true);
    fetch("/api/record", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: prompt, record: item.name })
    }).then(function (response) {
      return response.json().then(function (body) { return { ok: response.ok, body: body }; });
    }).then(function (result) {
      setRecordBusy(false);
      if (!result.ok) {
        rememberRecord({
          prompt: prompt,
          headline: "Nothing was written",
          recorded: false,
          noun: (selectedRecord() || {}).noun || "row",
          note: (result.body && (result.body.error || result.body.note)) || "The screen could not record the row.",
          ledger: "Not contacted.",
          asked: "Sent by alice through the AP agent"
        });
        return;
      }
      if (result.body && result.body.pending) {
        showPending(result.body);
        return;
      }
      rememberRecord(result.body);
    }).catch(function (error) {
      setRecordBusy(false);
      rememberRecord({
        prompt: prompt,
        headline: "Nothing was written",
        recorded: false,
        noun: (selectedRecord() || {}).noun || "row",
        note: String(error),
        ledger: "Not contacted.",
        asked: "Sent by alice through the AP agent"
      });
    });
  }

  function currentTab() {
    if (recordTab.getAttribute("aria-selected") === "true") return "record";
    if (logTab.getAttribute("aria-selected") === "true") return "log";
    if (policyTab.getAttribute("aria-selected") === "true") return "policy";
    if (productTab.getAttribute("aria-selected") === "true") return "product";
    return "ask";
  }

  function showTab(name, fromHash) {
    applyPerson();
    var gated = loginOn && !signedIn;
    if (signinGate) signinGate.hidden = !gated;
    if (gated) {
      askTab.hidden = true;
      recordTab.hidden = true;
      logTab.hidden = true;
      policyTab.hidden = true;
      productTab.hidden = true;
      askPanel.hidden = true;
      recordPanel.hidden = true;
      logPanel.hidden = true;
      policyPanel.hidden = true;
      productPanel.hidden = true;
      return;
    }
    var allowed = allowedScreens();
    if (allowed.indexOf(name) === -1) name = allowed[0];
    askTab.setAttribute("aria-selected", name === "ask" ? "true" : "false");
    recordTab.setAttribute("aria-selected", name === "record" ? "true" : "false");
    logTab.setAttribute("aria-selected", name === "log" ? "true" : "false");
    policyTab.setAttribute("aria-selected", name === "policy" ? "true" : "false");
    productTab.setAttribute("aria-selected", name === "product" ? "true" : "false");
    askPanel.hidden = name !== "ask";
    recordPanel.hidden = name !== "record";
    logPanel.hidden = name !== "log";
    policyPanel.hidden = name !== "policy";
    productPanel.hidden = name !== "product";
    shell.classList.toggle("wide", name === "policy");
    if (name === "policy") {
      var person = screenPerson.value;
      if (person !== "auditor" && person !== "openfga") person = "controller";
      if (policyFrame.dataset.person !== person) {
        policyFrame.dataset.person = person;
        policyFrame.src = "/policy/?embed=1&person=" + person;
      }
    }
    if (name === "log") showDetailLog();
    if (!fromHash && location.hash !== "#" + tabNames[name]) {
      history.replaceState(null, "", "#" + tabNames[name]);
    }
  }

  userSelect.addEventListener("change", function () {
    roleSelect.value = roleDefaults[selectedUser()] || roleSelect.value;
  });
  screenPerson.addEventListener("change", function () {
    showTab(currentTab());
  });
  ruleSelect.addEventListener("change", function () {
    if (!catalog) return;
    promptButtons().forEach(function (button) { button.setAttribute("aria-pressed", "false"); });
    fillQuestions(catalog.questions);
  });
  askForm.addEventListener("submit", function (event) {
    event.preventDefault();
    promptButtons().forEach(function (button) { button.setAttribute("aria-pressed", "false"); });
    askQuestion(questionInput.value);
  });
  askTab.addEventListener("click", function () { showTab("ask"); });
  recordTab.addEventListener("click", function () { showTab("record"); });
  logTab.addEventListener("click", function () { showTab("log"); });
  policyTab.addEventListener("click", function () { showTab("policy"); });
  productTab.addEventListener("click", function () { showTab("product"); });
  recordKind.addEventListener("change", function () {
    recordPrompts.querySelectorAll("button").forEach(function (item) { item.setAttribute("aria-pressed", "false"); });
    showRecordCopy();
  });
  recordPrompts.addEventListener("click", function (event) {
    var button = event.target.closest("button");
    if (!button || recordSubmit.disabled) return;
    recordPrompts.querySelectorAll("button").forEach(function (item) { item.setAttribute("aria-pressed", "false"); });
    button.setAttribute("aria-pressed", "true");
    promptInput.value = button.getAttribute("data-prompt") || "";
    sendRecord(promptInput.value);
  });
  recordForm.addEventListener("submit", function (event) {
    event.preventDefault();
    recordPrompts.querySelectorAll("button").forEach(function (item) { item.setAttribute("aria-pressed", "false"); });
    sendRecord(promptInput.value);
  });
  recordApprove.addEventListener("click", function () { sendDecision("/api/record/approve"); });
  recordDeny.addEventListener("click", function () { sendDecision("/api/record/deny"); });
  function personForTab(name) {
    if (name === "record") return "alice";
    if (name === "log" || name === "product") return "auditor";
    if (name === "policy") {
      if (screenPerson.value === "auditor" || screenPerson.value === "openfga") return screenPerson.value;
      return "controller";
    }
    if (name === "ask" && screenPerson.value === "bob") return "bob";
    if (name === "ask") return "alice";
    return screenPerson.value || "alice";
  }

  window.addEventListener("hashchange", function () {
    var name = tabFromHash[location.hash.slice(1)];
    if (!name) return;
    screenPerson.value = personForTab(name);
    showTab(name, true);
  });
  loadPeople();
  loadProduct();
  var opening = tabFromHash[location.hash.slice(1)] || "ask";
  screenPerson.value = personForTab(opening);
  showTab(opening, true);
  fetch("/api/session").then(function (response) { return response.json(); }).then(function (session) {
    if (!session.login) return;
    loginOn = true;
    signedIn = !!session.signed_in;
    applyPerson();
    var menu = document.getElementById("person-menu");
    var box = document.getElementById("login-box");
    var who = document.getElementById("login-who");
    var loginLink = document.getElementById("login-link");
    var logoutLink = document.getElementById("logout-link");
    menu.hidden = true;
    box.hidden = false;
    if (session.signed_in) {
      who.textContent = (session.display || session.person) + " · " + roleLabel(session.group || "");
      loginLink.hidden = true;
      logoutLink.hidden = false;
    } else {
      who.textContent = "Not signed in";
      loginLink.hidden = false;
      logoutLink.hidden = true;
    }
    showTab(tabFromHash[location.hash.slice(1)] || "ask", true);
  }).catch(function () {});
})();
