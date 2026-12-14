// Keep the same controls and styles in the standalone page and the blog embed.
(() => {
  "use strict";
  const host = document.currentScript.parentElement;
  const root = host.attachShadow({ mode: "open" });
  root.appendChild(host.querySelector("template").content.cloneNode(true));

  const data = JSON.parse(host.querySelector(".fixture").textContent);
  const $ = (s) => root.querySelector(s),
    ink = "#122d42",
    muted = "#445f6e",
    green = "#006655",
    brass = "#96571b",
    red = "#9e4036",
    gold = "#efc780",
    white = "#fff",
    mono = "Menlo,Consolas,monospace";
  const esc = (x) =>
    String(x)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  // Each tab has a separate selection. Store eligibility always replays wool.
  let tab = 0,
    params = { profile: "member", revision: "1", store: "3", tier: "member" },
    info = [],
    s;
  function txt(
    x,
    y,
    label,
    sz = 16,
    color = ink,
    wt = 400,
    anchor = "start",
    font = "Arial,sans-serif",
    extra = "",
  ) {
    s +=
      '<text x="' +
      x +
      '" y="' +
      y +
      '" font-size="' +
      sz +
      '" fill="' +
      color +
      '" font-weight="' +
      wt +
      '" text-anchor="' +
      anchor +
      '" font-family="' +
      font +
      '" ' +
      extra +
      ">" +
      esc(label) +
      "</text>";
  }
  function rect(x, y, w, h, c, line = "none", r = 12, k = "") {
    s +=
      '<rect class="' +
      k +
      '" x="' +
      x +
      '" y="' +
      y +
      '" width="' +
      w +
      '" height="' +
      h +
      '" rx="' +
      r +
      '" fill="' +
      c +
      '" stroke="' +
      line +
      '" stroke-width="1.4"/>';
  }
  function beginChart(title, tag) {
    info = [];
    s =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 604" role="group" aria-label="' +
      esc(title) +
      '"><defs><marker id="end" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path fill="#627d85" d="M0 0L10 5L0 10Z"/></marker></defs>';
    rect(0, 0, 1120, 604, "#fbfaf6", "none", 0);
    rect(0, 0, 1120, 92, ink, "none", 0);
    txt(
      30,
      28,
      "GENIE ONTOLOGY    /    " + tag,
      13,
      gold,
      600,
      "start",
      mono,
      'letter-spacing="1.7"',
    );
    txt(30, 67, title, 30, white, 400, "start", "Georgia,serif");
    [
      ["#b0e9d4", "Metric view"],
      ["#f6d29f", "Gateway"],
      ["#cedfee", "Data"],
    ].forEach(([c, t], i) => {
      let x = [780, 911, 1020][i];
      rect(x, 43, 11, 11, c, "none", 3);
      txt(x + 18, 54, t, 15, "white");
    });
  }
  function edge(path, x, y, t) {
    s +=
      '<path d="' +
      path +
      '" fill="none" stroke="#627d85" stroke-width="1.8" marker-end="url(#end)"/>';
    if (t)
      txt(
        x,
        y,
        t,
        14,
        muted,
        500,
        "middle",
        "Arial,sans-serif",
        'stroke="#fbfaf6" stroke-width="6" paint-order="stroke"',
      );
  }
  function node(x, y, w, h, kind, tag, title, lines, desc) {
    let i = info.push([title, desc, kind, tag, lines]) - 1,
      [bg, line, fg] = {
        data: ["#edf4fa", "#b4cbdd", "#315c7e"],
        metric: ["#ddf3e9", "#79b7a3", green],
        gateway: ["#fff0d8", "#dcb77c", brass],
      }[kind];
    s +=
      '<g class="node" tabindex="0" role="button" data-id="' +
      i +
      '" aria-label="' +
      esc(title) +
      '"><title>' +
      esc(desc) +
      "</title>";
    rect(x, y, w, h, bg, line, 12, "shell");
    txt(x + 17, y + 24, tag.toUpperCase(), 12, fg, 650, "start", mono, 'letter-spacing="1.1"');
    txt(x + 17, y + 52, title, title.length > 21 ? 18 : 21, ink, 600);
    lines.forEach((t, j) => txt(x + 17, y + 78 + j * 22, t, 15, muted));
    s += "</g>";
  }
  // Keyboard and pointer selection use the same node IDs in both layouts.
  function compact(t, sub) {
    const { profile, revision } = params;
    const [woolEligible, woolScore] = data.scores[profile + revision + "C"],
      [linenEligible, linenScore] = data.scores[profile + revision + "E"];
    const group = (...ids) =>
      '<div class="group">' +
      ids
        .map((i) => {
          let [name, , kind, tag, lines] = info[i];
          if (tab === 0 && i === 5)
            lines = [
              "C · Wool   /   Eligible " + woolEligible + "   /   Score " + woolScore,
              "E · Linen   /   Eligible " + linenEligible + "   /   Score " + linenScore,
            ];
          return (
            '<button class="node ' +
            kind +
            '" data-id="' +
            i +
            '"><small>' +
            esc(tag) +
            "</small>" +
            esc(name) +
            lines.map((l) => "<span>" + esc(l) + "</span>").join("") +
            "</button>"
          );
        })
        .join("") +
      "</div>";
    const arrow = (text) => '<div class="arrow">↓ &nbsp;' + esc(text) + "</div>";
    let html =
      '<div class="question">' + esc($("#chart svg").getAttribute("aria-label")) + "</div>";
    if (tab === 0)
      html +=
        group(0, 1) +
        arrow("Stylist pairings and relaxed fit") +
        group(2) +
        arrow("Check each candidate") +
        group(3, 4) +
        arrow("Genie Ontology measures") +
        group(5);
    if (tab === 1)
      html +=
        group(0, 2) +
        arrow("Apply the tailoring benefit") +
        group(1) +
        arrow("Check local availability") +
        group(3, 4) +
        arrow("Audit the wool offer") +
        group(5);
    if (tab === 2)
      html +=
        group(0, 1) +
        group(2) +
        arrow("Combine with the active policy") +
        group(3) +
        arrow("Calculate shopper measures") +
        group(4) +
        arrow("Publish the results") +
        group(5) +
        arrow("Sync to the online store") +
        group(6) +
        '<div class="arrow">Separate store analysis</div>' +
        group(7) +
        arrow("Count distinct stores") +
        group(8);
    $("#compact").innerHTML =
      html + '<div class="result"><b>' + esc(t) + "</b>" + esc(sub) + "</div>";
  }

  function finishChart(t, sub) {
    rect(0, 508, 1120, 96, "#e9edeb", "none", 0);
    txt(30, 546, t, 21, ink, 600);
    txt(30, 578, sub, 16, muted);
    s += "</svg>";
    $("#chart").innerHTML = s;
    compact(t, sub);
    root.querySelectorAll(".node").forEach((el) => {
      const sel = () => {
        root
          .querySelectorAll(".node")
          .forEach((n) => n.toggleAttribute("data-selected", n.dataset.id === el.dataset.id));
        const [title, desc] = info[el.dataset.id];
        detail(title, desc);
        if (
          root.host.clientWidth < 790 &&
          $("#details").getBoundingClientRect().bottom > innerHeight
        )
          $("#details").scrollIntoView({ block: "nearest" });
      };
      el.onclick = sel;
      el.onkeydown = (e) => {
        if (["Enter", " "].includes(e.key)) {
          e.preventDefault();
          sel();
        }
      };
    });
  }
  function detail(t, d) {
    $("#details").innerHTML = "<strong>" + esc(t) + "</strong><p>" + esc(d) + "</p>";
  }
  function render() {
    [personalization, storeEligibility, catalogLineage][tab]();
  }
  function personalization() {
    const { profile, revision } = params;
    const [woolEligible, woolScore] = data.scores[profile + revision + "C"],
      [linenEligible, linenScore] = data.scores[profile + revision + "E"],
      min = data.policy[revision],
      wool = woolEligible && (!linenEligible || woolScore >= linenScore);
    beginChart("Why does " + (wool ? "wool" : "linen") + " come first?", "01    PERSONALIZATION");
    edge("M301 178H418", 360, 166, "owns");
    edge("M700 178H817", 759, 166, "pairs with");
    edge("M164 235V331", 164, 289, "has");
    edge("M957 235V331", 957, 289, "tested against");
    edge("M301 393H418", 360, 382, "scores");
    edge("M819 393H702", 760, 382, "filters");
    node(
      28,
      122,
      273,
      113,
      "data",
      "Shopper profile",
      profile === "member" ? "Member A" : "Member B",
      ["Relaxed fit · natural fabric", "Owns the burgundy jacket"],
      "Both profiles share the same jacket, sizes, membership and budget. Only their purchase histories differ.",
    );
    node(
      420,
      122,
      280,
      113,
      "gateway",
      "Retailer knowledge graph",
      "Burgundy jacket",
      ["Stylist-approved pairings", "4 pairings · 2 relaxed fits"],
      "The retailer’s stylists paired the jacket with 4 outfits. The gateway checks the fit and keeps C and E. Changing the fabric minimum leaves these links intact.",
    );
    node(
      819,
      122,
      273,
      113,
      "data",
      "Candidate outfits",
      "Trouser options",
      ["C   ·   " + data.fiber.C + "% wool", "E   ·   " + data.fiber.E + "% linen"],
      "The fiber table stores the natural-fiber percentage for each look. The shirt and bow tie do not determine the trouser fabric score.",
    );
    node(
      28,
      333,
      273,
      119,
      "data",
      "retained",
      "Purchase history",
      [
        woolScore + " wool purchase" + (woolScore === 1 ? "" : "s") + " kept",
        linenScore + " linen purchase" + (linenScore === 1 ? "" : "s") + " kept",
      ],
      "The source view selects the retained order count for the fabric of each candidate. It never shares raw history with the assistant.",
    );
    node(
      819,
      333,
      273,
      119,
      "data",
      "policy",
      "Fabric rule",
      [min + "% natural fiber minimum", "Test policy " + revision + " of 2"],
      "The threshold is inclusive. The active style_inputs view uses the highest policy ID. Historical results come from stored feature rows.",
    );
    node(
      420,
      309,
      280,
      165,
      "metric",
      "Genie Ontology measures",
      "style_features",
      [],
      "For each shopper, outfit and policy, natural_eligible is 1 when the fabric meets the minimum and 0 otherwise. The gateway ranks qualifying outfits by affinity, the number of purchases kept in that fabric.",
    );
    rect(435, 368, 250, 32, "#ddf3e9", "none", 0);
    txt(637, 389, "C", 15, ink, 600, "middle", mono);
    txt(675, 389, "E", 15, ink, 600, "middle", mono);
    ["natural_eligible", "affinity"].forEach((t, i) => {
      let y = 417 + i * 28;
      txt(437, y, t, 15, green, 600, "start", mono);
      txt(
        637,
        y,
        [woolEligible, woolScore][i],
        16,
        !i && !woolEligible ? red : ink,
        700,
        "middle",
        mono,
      );
      txt(675, y, [linenEligible, linenScore][i], 16, ink, 700, "middle", mono);
    });
    finishChart(
      (wool ? "C  ·  Wool" : "E  ·  Linen") + " ranks first at the " + min + "% threshold.",
      woolEligible
        ? "Both candidates qualify. The gateway ranks the fabric with more kept purchases first."
        : "Wool falls below the minimum. Its history score cannot override the fabric rule. Linen is the only eligible option.",
    );
    detail(
      "Explore the model",
      "Change the fabric rule or the shopper. Select any box to see what it contributes. A score of 3 means the shopper kept 3 purchases in that fabric.",
    );
  }
  function storeEligibility() {
    const { tier, store } = params;
    let k = tier + store,
      facts = data.checks[k],
      decision = data.decisions[k],
      time = (n) => {
        let m = Number(n);
        return (
          (Math.floor(m / 60) % 12 || 12) +
          ":" +
          String(m % 60).padStart(2, "0") +
          (m < 720 ? " am" : " pm")
        );
      },
      total = decision.total_cents / 100;
    beginChart("Can Store " + store + " offer the wool outfit?", "02    STORE ELIGIBILITY");
    edge("M307 180H418", 361, 166, "affects fee");
    edge("M813 180H702", 758, 166, "sets fee");
    edge("M560 234V300", 560, 273, "budget check");
    edge("M307 392H418", 362, 378, "size check");
    edge("M813 392H702", 758, 378, "time check");
    node(
      28,
      122,
      279,
      112,
      "data",
      "tier",
      tier === "member" ? "Member" : "Guest",
      ["Budget  ·  $" + facts.cap_cents / 100, "Deadline  ·  " + time(facts.deadline)],
      "The public tier pays the store fee. The member has a tailoring waiver. The same store and outfit are evaluated independently for each tier.",
    );
    node(
      420,
      122,
      280,
      112,
      "gateway",
      "Wool price",
      "Total  ·  $" + total,
      ["Clothing  ·  $" + facts.apparel_cents / 100, "Tailoring  ·  $" + facts.fee_cents / 100],
      "The retailer checks stock, benefits and appointments. This separate store study uses the fixed wool outfit, independent of the fabric rule on the first tab.",
    );
    node(
      813,
      122,
      279,
      112,
      "data",
      "Store location",
      "Store " + store,
      [
        "From 60601  ·  " + data.distances[store] + " mi",
        "Public fee  ·  $" + data.checks["public" + store].fee_cents / 100,
      ],
      "The local search uses synthetic coordinates. The metric view exposes store_id and tier. The ZIP filter runs in the gateway.",
    );
    node(
      28,
      330,
      279,
      122,
      "data",
      "Size-specific stock",
      decision.exact_set ? "All 3 items" : "Missing shirt",
      [
        "34 × 32 trousers · 16″ bow tie",
        decision.exact_set ? "Medium shirt available" : "Only large available",
      ],
      "The outfit requires positive inventory of every requested size in the same store. The tailor shortens the trousers by 2 inches.",
    );
    node(
      813,
      330,
      279,
      122,
      "data",
      "Appointments",
      "Finish  ·  " + time(decision.finish_minute),
      ["Fitting  ·  " + time(facts.fit_start), "Tailoring  ·  " + time(facts.hem_start)],
      "A 30-minute fitting must finish before the 60-minute tailoring appointment begins. Completion must be by 7 pm.",
    );
    node(
      420,
      302,
      280,
      168,
      "metric",
      "Metric view · wool offer",
      "outfit_service",
      [
        "complete_outfit_stores = " + decision.exact_set,
        "party_ready_stores = " + decision.ready,
        "Grouped by store and tier",
      ],
      "The metric counts distinct stores. For a single store and tier a result of 1 means it qualifies. This is an analytical replay, outside the live quote path.",
    );
    finishChart(
      decision.ready
        ? "Store " + store + " qualifies at $" + total + "."
        : "Store " + store + " does not qualify.",
      decision.ready
        ? "All sizes are present. Both appointments fit and the total is within budget."
        : !decision.exact_set
          ? "The shirt is unavailable in medium."
          : !decision.time_ok
            ? "Tailoring finishes after the 7 pm deadline."
            : "The $" +
              total +
              " total exceeds the budget by $" +
              (total - facts.cap_cents / 100) +
              ".",
    );
    detail(
      "Check the $55 fee",
      "This separate test keeps the wool outfit fixed. Compare member and guest at Store 3. Only the tailoring fee changes.",
    );
  }
  // Curated lineage for the sample objects. There is no connection to a workspace.
  function catalogLineage() {
    beginChart("Where the Databricks data comes from", "03    CATALOG LINEAGE");
    ["fiber", "retained", "policy"].forEach((t, i) => {
      let x = 33 + i * 368;
      node(
        x,
        117,
        318,
        94,
        "data",
        "Source table",
        t,
        [
          [
            "Natural percentage by look",
            "Kept orders by fabric and profile",
            "Threshold by revision",
          ][i],
        ],
        t + " feeds the style_inputs view.",
      );
      edge(
        "M" +
          (x + 159) +
          " 212V229Q" +
          (x + 159) +
          " 245 " +
          (x + 159 + (i === 1 ? 0 : i === 0 ? 16 : -16)) +
          " 245H" +
          [486, 560, 634][i] +
          "V264",
      );
    });
    node(
      397,
      266,
      326,
      88,
      "data",
      "SQL view",
      "style_inputs",
      ["Profile × look × active revision"],
      "Combines each candidate with the profile’s fabric history and the latest policy. This is an ordinary SQL view.",
    );
    edge("M397 307H317", 356, 292, "feeds");
    node(
      29,
      266,
      286,
      88,
      "metric",
      "Metric view",
      "style_features",
      ["Eligibility + affinity"],
      "Open this object in Catalog Explorer. Expand upstream to see style_inputs and downstream to find features.",
    );
    edge("M171 355V388");
    node(
      29,
      390,
      286,
      95,
      "data",
      "Delta table",
      "features",
      ["Saved outputs by revision"],
      "A batch job materializes the measures for every shopper, candidate and revision.",
    );
    edge("M316 435H394", 355, 423, "sync");
    node(
      396,
      390,
      327,
      95,
      "data",
      "Online table",
      "features_online",
      ["Published feature values"],
      "The gateway loads a validated snapshot. The cache and shopper API are outside this Catalog lineage.",
    );
    node(
      803,
      266,
      285,
      88,
      "data",
      "Separate store study",
      "store_checks",
      ["Store × tier inputs"],
      "Each row records the stock, timing and price for one store and tier in the wool study.",
    );
    edge("M945 355V388");
    node(
      803,
      390,
      285,
      95,
      "metric",
      "Metric view",
      "outfit_service",
      ["Distinct eligible stores"],
      "The store team groups the metric by tier or store. The SQL comparison uses a separate source in schema C.",
    );
    finishChart(
      "How the gateway and the analyst use the measures",
      "style_features supplies ranking inputs. The store team uses outfit_service to audit availability independently.",
    );
    detail(
      "Open Catalog Explorer",
      "The 3 tables feed style_inputs. The ranking job reads style_features. Separately, outfit_service lets analysts check a store decision without placing an order.",
    );
  }
  function setTab(i) {
    tab = i;
    root.querySelectorAll("nav button").forEach((b, k) => b.setAttribute("aria-pressed", k === i));
    let controls = $("#controls");
    controls.innerHTML = "";
    function add(label, key, options) {
      let l = document.createElement("label");
      l.append(label + " ");
      let x = document.createElement("select");
      x.id = key;
      for (let [val, text] of options) x.add(new Option(text, val));
      x.value = params[key];
      x.onchange = () => {
        params[key] = x.value;
        render();
      };
      l.append(x);
      controls.append(l);
    }
    if (i === 0) {
      add("Shopper", "profile", [
        ["member", "Member A"],
        ["linen", "Member B"],
      ]);
      add("Fabric rule", "revision", [
        ["1", data.policy["1"] + "%"],
        ["2", data.policy["2"] + "%"],
      ]);
    }
    if (i === 1) {
      add(
        "Store",
        "store",
        [1, 2, 3].map((k) => [k, "Store " + k]),
      );
      add("Price tier", "tier", [
        ["member", "Member"],
        ["public", "Guest"],
      ]);
    }
    render();
  }
  root.querySelectorAll("nav button").forEach((b, i) => (b.onclick = () => setTab(i)));
  setTab(0);
})();
