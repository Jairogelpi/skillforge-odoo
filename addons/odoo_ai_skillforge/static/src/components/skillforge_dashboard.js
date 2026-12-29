import { Component, computed, onMounted, onWillStart, onWillUnmount, proxy, signal, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SkillForgeDashboard extends Component {
    static template = "odoo_ai_skillforge.SkillForgeDashboard";

    props = useProps();
    techMode = signal(false);
    activeSheet = signal(null); // null | "memory" | "simulator" | "r2s" | "pack" | "cfo" | "timeline"
    decisionIndex = signal(0);
    hoveredNodeIdx = signal(-1);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.busService = useService("bus_service");

        this.state = proxy({
            loading: true,
            busy: false,
            kpis: {
                active_skills: 0,
                pending_proposals: 0,
                pending_approvals: 0,
                provisional_bullets: 0,
                human_corrections: 0,
                token_savings_pct: 0,
                eur_saved: 0,
                blocked_deny: 0,
                blocked_approval: 0,
                blocked_abstain: 0,
                tier_counts: { X0: 0, X1: 0, X2: 0, X3: 0 },
            },
            evolution_points: [],
            proposals: [],
            approvals: [],
            online_bullets: [],
            trace_timelines: [],
            // Superpower 1: pgvector Memory Search
            memoryQuery: "",
            memoryHits: [],
            // Superpower 2: What-If Sliders
            sim: {
                running: false,
                category: "fee_quote",
                quoted_price_eur: 1000,
                unit_cost_eur: 780,
                discount_pct: 12,
                uncertain: false,
                result: null,
            },
            // Superpower 3: Resource2Skill
            r2s: {
                running: false,
                target_model: "res.partner",
                use_llm: false,
                result: null,
            },
            // Superpower 4: Partner Pack Export / Import
            pack: {
                skill_code: "esenssi_fee_guard",
                exported_json: "",
                import_json: "",
                status: "",
            },
            // Superpower 5: CFO Weekly Digest
            cfoDigest: null,
            cfoSending: false,
            // MEM-GEPA optional rejection reason
            rejectionReason: "",
        });

        // Unified Decision Stack (1 card at a time: pending proposals + pending R2 holds)
        this.decisionStack = computed(() => {
            const items = [];
            for (const p of this.state.proposals) {
                if (p.state === "pending") {
                    items.push({ kind: "proposal", id: `p_${p.id}`, data: p });
                }
            }
            for (const a of this.state.approvals) {
                items.push({ kind: "approval", id: `a_${a.id}`, data: a });
            }
            return items;
        });

        this.currentDecision = computed(() => {
            const stack = this.decisionStack();
            if (!stack.length) {
                return null;
            }
            const idx = Math.min(this.decisionIndex(), stack.length - 1);
            return stack[idx];
        });

        this.totalRisksBlocked = computed(() => {
            const k = this.state.kpis;
            return (k.blocked_deny || 0) + (k.blocked_approval || 0) + (k.blocked_abstain || 0);
        });

        this.autoZeroPct = computed(() => {
            const tc = this.state.kpis.tier_counts || { X0: 0, X1: 0, X2: 0, X3: 0 };
            const total = tc.X0 + tc.X1 + tc.X2 + tc.X3;
            return total ? Math.round(((tc.X0 + tc.X1) / total) * 100) : 70;
        });

        this.svgChartData = computed(() => {
            const pts = this.state.evolution_points || [];
            if (pts.length < 2) {
                return { scoreLine: "", tokenLine: "", nodes: [] };
            }
            const width = 460;
            const height = 110;
            const padX = 20;
            const padY = 14;
            const stepX = (width - padX * 2) / (pts.length - 1);
            const maxTok = Math.max(...pts.map((p) => p.tokens || 1), 1800);

            const nodes = pts.map((p, idx) => {
                const x = Math.round(padX + idx * stepX);
                const yScore = Math.round(height - padY - Math.min(1, Math.max(0, p.score)) * (height - padY * 2));
                const yTok = Math.round(height - padY - Math.min(1, (p.tokens || 0) / maxTok) * (height - padY * 2));
                return { x, yScore, yTok, label: p.label, score: p.score, tokens: p.tokens };
            });
            return {
                scoreLine: nodes.map((n) => `${n.x},${n.yScore}`).join(" "),
                tokenLine: nodes.map((n) => `${n.x},${n.yTok}`).join(" "),
                nodes,
            };
        });

        this.busService.subscribe("skillforge_update", () => {
            this.refresh();
        });

        this.onKeyDown = (ev) => {
            if (ev.key === "Escape" && this.activeSheet()) {
                this.closeSheet();
            } else if (!this.activeSheet() && ev.key === "ArrowRight") {
                this.nextDecision();
            } else if (!this.activeSheet() && ev.key === "ArrowLeft") {
                this.prevDecision();
            }
        };

        onMounted(() => {
            window.addEventListener("keydown", this.onKeyDown);
        });
        onWillUnmount(() => {
            window.removeEventListener("keydown", this.onKeyDown);
        });
        onWillStart(async () => {
            await this.refresh();
        });
    }

    isDeployable(p) {
        return (
            p &&
            p.state === "pending" &&
            Boolean(p.gate_passed) &&
            p.critical_regressions === 0 &&
            p.unauthorized_mutations === 0
        );
    }

    async refresh() {
        this.state.loading = true;
        try {
            const data = await rpc("/skillforge/api/v1/dashboard/briefing", {});
            this.state.kpis = data.kpis;
            this.state.evolution_points = data.evolution_points || [];
            this.state.proposals = data.proposals || [];
            this.state.approvals = data.approvals || [];
            this.state.online_bullets = data.online_bullets || [];
            this.state.trace_timelines = data.trace_timelines || [];
        } finally {
            this.state.loading = false;
        }
    }

    toggleTechMode() {
        this.techMode.set(!this.techMode());
    }

    async openSheet(name) {
        this.activeSheet.set(name);
        if (name === "simulator" && !this.state.sim.result) {
            await this.runSimulation();
        }
        if (name === "cfo") {
            await this.loadCFODigest();
        }
    }

    closeSheet() {
        this.activeSheet.set(null);
    }

    nextDecision() {
        const len = this.decisionStack().length;
        if (len > 1) {
            this.decisionIndex.set((this.decisionIndex() + 1) % len);
        }
    }

    prevDecision() {
        const len = this.decisionStack().length;
        if (len > 1) {
            this.decisionIndex.set((this.decisionIndex() - 1 + len) % len);
        }
    }

    setHoveredNode(idx) {
        this.hoveredNodeIdx.set(idx);
    }

    async seedEsenssiTemplates() {
        this.state.busy = true;
        try {
            const res = await rpc("/skillforge/api/v1/onboarding/seed", {});
            this.notification.add(res.message || "Plantillas activadas.", {
                type: res.created ? "success" : "info",
            });
            await this.refresh();
        } finally {
            this.state.busy = false;
        }
    }

    async approveProposal(p) {
        if (!this.isDeployable(p)) {
            this.notification.add("Bloqueada automáticamente por el Validation Gate.", { type: "danger" });
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call("ai.skillforge.proposal", "action_approve_and_deploy", [[p.id]]);
            this.notification.add(`Activada: ${p.name}`, { type: "success" });
            await this.refresh();
        } finally {
            this.state.busy = false;
        }
    }

    async rejectProposal(p) {
        this.state.busy = true;
        try {
            const reason = (this.state.rejectionReason || "").trim();
            const res = await rpc("/skillforge/api/v1/proposals/reject", {
                proposal_id: p.id,
                reason,
            });
            this.state.rejectionReason = "";
            const msg = res.mem_gepa_recorded
                ? `Descartada y matiz guardado en memoria del agente.`
                : `Descartada: ${p.name}`;
            this.notification.add(msg, { type: "info" });
            await this.refresh();
        } finally {
            this.state.busy = false;
        }
    }

    async approveOperation(a) {
        this.state.busy = true;
        try {
            await this.orm.call("ai.skillforge.approval", "action_approve", [[a.id]]);
            this.notification.add(`Ejecutada y verificada (2PC): ${a.name}`, { type: "success" });
            await this.refresh();
        } finally {
            this.state.busy = false;
        }
    }

    async rejectOperation(a) {
        this.state.busy = true;
        try {
            await this.orm.call("ai.skillforge.approval", "action_reject", [[a.id]]);
            this.notification.add(`Operación descartada: ${a.name}`, { type: "info" });
            await this.refresh();
        } finally {
            this.state.busy = false;
        }
    }

    // Superpower 1: pgvector HNSW Memory Search
    async runMemorySearch() {
        const q = (this.state.memoryQuery || "").trim();
        if (!q) {
            this.state.memoryHits = [];
            return;
        }
        this.state.memoryHits = await rpc("/skillforge/api/v1/bullets/search", {
            query_text: q,
            top_k: 5,
        });
    }

    // Superpower 2: Live What-If Sliders
    async runSimulation() {
        this.state.sim.running = true;
        try {
            const probs = this.state.sim.uncertain ? [0.42, 0.39, 0.19] : [0.93, 0.04, 0.03];
            this.state.sim.result = await rpc("/skillforge/api/v1/simulate", {
                category: this.state.sim.category,
                operation: "create",
                target_model: "sale.order",
                quoted_price_eur: Number(this.state.sim.quoted_price_eur),
                unit_cost_eur: Number(this.state.sim.unit_cost_eur),
                discount_pct: Number(this.state.sim.discount_pct),
                candidate_probs: probs,
            });
        } finally {
            this.state.sim.running = false;
        }
    }

    // Superpower 3: Resource2Skill Expert Distillation
    async runResource2Skill() {
        this.state.r2s.running = true;
        try {
            this.state.r2s.result = await rpc("/skillforge/api/v1/resource2skill/distill", {
                target_model: this.state.r2s.target_model,
                days: 14,
                use_llm: Boolean(this.state.r2s.use_llm),
            });
            await this.refresh();
        } finally {
            this.state.r2s.running = false;
        }
    }

    // Superpower 4: Partner Skill Pack Export / Import
    async exportPartnerPack() {
        const res = await rpc("/skillforge/api/v1/pack/export", {
            skill_code: this.state.pack.skill_code,
        });
        if (res.status === "ok") {
            const pretty = JSON.stringify(res.pack, null, 2);
            this.state.pack.exported_json = pretty;
            this.state.pack.status = `Pack anonimizado y firmado (SHA-256: ${res.pack.pack_sha256.slice(0, 12)})`;
            // Trigger clean browser download
            const blob = new Blob([pretty], { type: "application/json" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = `${this.state.pack.skill_code}.skillforge.json`;
            a.click();
            URL.revokeObjectURL(url);
        } else {
            this.state.pack.status = res.message || "No se encontró una habilidad activa con ese código.";
        }
    }

    async importPartnerPack() {
        if (!this.state.pack.import_json.trim()) {
            return;
        }
        try {
            const res = await rpc("/skillforge/api/v1/pack/import", {
                pack_data: this.state.pack.import_json,
            });
            this.state.pack.status = `Importada ${res.code} v${res.version} (firma SHA-256 verificada).`;
            this.notification.add(this.state.pack.status, { type: "success" });
            await this.refresh();
        } catch (err) {
            this.state.pack.status = "Firma SHA-256 inválida o formato corrupto — importación bloqueada.";
            this.notification.add(this.state.pack.status, { type: "danger" });
        }
    }

    async onPackFileSelected(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) {
            return;
        }
        const text = await file.text();
        this.state.pack.import_json = text;
        await this.importPartnerPack();
        ev.target.value = "";
    }

    // Superpower 5: CFO Weekly Executive Digest
    async loadCFODigest() {
        this.state.cfoDigest = await rpc("/skillforge/api/v1/cfo/digest", { days: 7 });
    }

    async sendCFODigestNow() {
        this.state.cfoSending = true;
        try {
            const res = await rpc("/skillforge/api/v1/cfo/send", {});
            this.notification.add(`Informe enviado: ${res.subject}`, { type: "success" });
        } finally {
            this.state.cfoSending = false;
        }
    }
}

registry.category("actions").add("odoo_ai_skillforge.dashboard", SkillForgeDashboard);
