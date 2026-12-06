---
trigger: model_decision
description: Mandatory Stock Dependency, Competition & AI Infrastructure Basket Contagion Rule (Upstream Suppliers, Downstream Customers, and Direct Competitors Audit)
---

# 🔗 MANDATORY RULE: STOCK DEPENDENCY, COMPETITION & AI INFRASTRUCTURE BASKET CONTAGION STANDARD

## 🛑 Executive Directive (No Stock Trades in Isolation)
Whenever ANY stock (`[TICKER]`)—especially inside the **AI Infrastructure, Semiconductor, Neocloud, and Power Basket**—is evaluated for buying, limit-order staging, holding, or selling, the assistant is **STRICTLY PROHIBITED** from analyzing that stock in isolation.

Every stock exists inside an interconnected **3-Link Ecosystem Web**:
1. **⬆️ Upstream Suppliers (Who supplies its critical hardware, wafers, GPUs, or power?)**
2. **⬇️ Downstream Customers (Who pays for its products, cloud leases, or contracts?)**
3. **⚔️ Direct Competitors (Who competes for the same market share, and when do they report earnings?)**

Before recommending or staging a limit order on **any stock (`[TICKER]`)**, the assistant **MUST UNCONDITIONALLY** audit all 3 ecosystem links to detect **Supply-Chain Contagion**, **Algorithmic Basket Selling**, and **Competitor Sympathy Shocks**.

---

## 🗺️ 1. The 5-Layer AI Infrastructure Basket & Dependency Framework (Dynamic Lookup)

> **Live Discovery Rule:** NEVER rely on a frozen ticker list for suppliers, customers, or competitors. For any target stock `[TICKER]`, identify its **current** upstream suppliers, downstream customers, and direct competitors dynamically from live SEC 10-K/10-Q disclosures and web search — and verify US/ADR tradability via Robinhood MCP `search` (including foreign ADRs like Korean, Taiwanese, Dutch, or Israeli leaders).

| Ecosystem Layer | What to Identify Live for `[TICKER]` | ⬆️ Upstream Suppliers to Audit | ⬇️ Downstream Customers to Audit | ⚔️ Direct Competitors (Sympathy Basket) |
| :--- | :--- | :--- | :--- | :--- |
| **Layer 1: AI Compute Silicon** | Target GPU / Custom ASIC leader | Foundry, HBM Memory *(check global leaders + ADRs live)*, CoWoS Packaging | Hyperscalers, Neoclouds, Server OEMs | Rival GPU & Custom ASIC silicon peers |
| **Layer 2: Foundry, Packaging & Tools** | Target Foundry / OSAT / Inspection leader | EUV Lithography, Etch/Deposition, Silicon Wafers | Fabless AI Chip Designers & Smartphone/PC Giants | Rival Foundry, CoWoS Packaging & Tool makers |
| **Layer 3: AI Neocloud Data Centers** | Target GPU Cloud operator | GPU Allocation Partner, Electrical/Cooling & Grid Power | Anchor Hyperscaler & Frontier AI Lab Contracts | Direct public neocloud & AI-hosting peers |
| **Layer 4: Power, Grid & Cooling** | Target Power / Switchgear / Thermal leader | Fuel/Turbine/Grid Component Suppliers & Regulatory Approvals | AI Data Centers & Utilities | Competing fuel cell, nuclear SMR, switchgear & cooling vendors |
| **Layer 5: Hyperscale Cloud & AI Models** | Target Mega-Cap Cloud / Model owner | AI Chips, Foundry, Networking/Optics, Leased GPU Capacity | Enterprise Cloud & Digital Ad / AI Subscribers | Rival Mega-Cap Cloud & Frontier AI Model platforms |

---

## 🏛️ 2. The 4 Mandatory Dependency & Competition Laws

### Law 1: ⬆️ Upstream Supplier Shock & Basket Contagion Rule
* When a primary upstream supplier suffers a **>= 3.0% drop** due to regulatory probes, export restrictions, or chip delays, Wall Street ETF and quant algorithms automatically trigger **Basket Selling** across dependent midstream/downstream stocks at the `9:30 AM ET` opening bell.
* **Strict Rule:** Even if a downstream partner is flat in thin pre-market trading, **NEVER place an aggressive pre-market or opening limit buy order** while its core upstream supplier is down `>= 3.0%`. Wait for regular-session volume to absorb the basket selling.

### Law 2: ⬇️ Downstream Customer CapEx & Oversight Rule
* Over 60% of AI infrastructure revenue flows from major hyperscale customers.
* Whenever a major customer announces tightened project oversight, delayed data center sign-offs, or CapEx digestion, immediately audit whether the target stock's revenue is protected by **upfront pre-paid, binding take-or-pay contracts** vs. **high-interest debt-funded speculative capacity**.

### Law 3: ⚔️ 72-Hour Direct Competitor Earnings Contagion Rule
* Direct competitors trade as a **linked sympathy pair** during earnings season.
* If a direct Tier-1 competitor reports quarterly earnings within **72 hours**, any miss, CapEx blowout, or weak guidance from the competitor can drag the peer stock down `-5%` to `-15%` in sympathy.
* **Strict Rule:** Enforce an automatic **🔴 100% Capital Allocation Freeze (`$0.00`)** on any stock whose direct competitor reports earnings within **72 hours**, or which reports its own earnings within **72 hours** (verify live via Robinhood MCP `get_earnings_calendar`).

### Law 4: 🎯 Fundamental Separation vs. Sympathy Drag Arbitrage
* Always separate **True Supply-Chain Contagion** (a problem that hurts both companies' earnings) from **False Algorithmic Sympathy** (a headline specific to one company — such as a regional export/governance probe — that actually redirects supply or demand toward a compliant peer).
* Once the 72-hour earnings/probe window clears, accumulate only the fundamentally insulated winner on confirmed support.

---

## 📋 3. Mandatory Dependency & Competition Contagion Table

Whenever evaluating or proposing a buy/limit order for any stock (`[TICKER]`), the assistant MUST include its **3-Link Ecosystem Dependency & Competition Audit**:

| Dependency & Competition Link | Connected Tickers for `[TICKER]` | Live Status / Shock / Upcoming Catalyst (Next 72h–14d) | Contagion Verdict |
| :--- | :--- | :--- | :---: |
| **1. ⬆️ Upstream Suppliers** | `[Supplier Tickers]` | Check if supplier is down ≥3%, under probe, or facing supply bottlenecks | 🟢 Clear / 🔴 Sympathy Drag |
| **2. ⬇️ Downstream Customers** | `[Customer Tickers]` | Check for customer CapEx cuts, oversight headlines, or contract prepayments | 🟢 Intact / 🔴 CapEx Risk |
| **3. ⚔️ Direct Competitors** | `[Competitor Tickers]` | Check if any direct competitor reports earnings within 72h or is taking share | 🟢 Safe / 🔴 Peer Freeze |

