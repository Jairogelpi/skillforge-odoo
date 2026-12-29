import { Component, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SkillForgeSystray extends Component {
    static template = "odoo_ai_skillforge.SkillForgeSystray";

    props = useProps();
    isOpen = signal(false);

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.busService = useService("bus_service");
        this.state = proxy({
            total_pending: 0,
            provisional_bullets: 0,
            proposals: [],
            approvals: [],
        });
        this.busService.subscribe("skillforge_update", () => {
            this.loadSummary();
        });
        onWillStart(async () => {
            await this.loadSummary();
        });
    }

    async loadSummary() {
        try {
            const data = await rpc("/skillforge/api/v1/systray/summary", {});
            this.state.total_pending = data.total_pending || 0;
            this.state.provisional_bullets = data.provisional_bullets || 0;
            this.state.proposals = data.proposals || [];
            this.state.approvals = data.approvals || [];
        } catch {
            // Silently ignore if user lacks SkillForge read rights
        }
    }

    async toggleMenu() {
        const next = !this.isOpen();
        this.isOpen.set(next);
        if (next) {
            await this.loadSummary();
        }
    }

    async quickApproveProposal(p) {
        if (!p.gate_passed) {
            return;
        }
        await this.orm.call("ai.skillforge.proposal", "action_approve_and_deploy", [[p.id]]);
        this.notification.add(`Activada: ${p.name}`, { type: "success" });
        await this.loadSummary();
    }

    async quickApproveOp(a) {
        await this.orm.call("ai.skillforge.approval", "action_approve", [[a.id]]);
        this.notification.add(`Ejecutada (2PC): ${a.name}`, { type: "success" });
        await this.loadSummary();
    }

    openDashboard() {
        this.isOpen.set(false);
        this.action.doAction("odoo_ai_skillforge.action_skillforge_dashboard");
    }
}

registry.category("systray").add(
    "odoo_ai_skillforge.systray",
    { Component: SkillForgeSystray },
    { sequence: 25 }
);
