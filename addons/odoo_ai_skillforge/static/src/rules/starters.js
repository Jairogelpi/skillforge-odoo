import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/** Rules ready to be turned on, for the apps that the company uses. */
export class Starters extends Component {
    static template = "skillforge.Starters";
    static components = { Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.display = { controlPanel: {} };
        this.state = proxy({ areas: [], chosen: {}, amounts: {}, busy: false });
        onWillStart(async () => {
            this.state.areas = await this.orm.call("skillforge.rule", "starters_data", []);
            for (const starter of this.state.areas.flatMap((area) => area.starters)) {
                if (starter.amount) {
                    this.state.amounts[starter.key] = starter.amount;
                }
            }
        });
    }

    get count() {
        return Object.values(this.state.chosen).filter(Boolean).length;
    }

    get button() {
        if (!this.count) {
            return _t("Turn on");
        }
        return this.count === 1 ? _t("Turn on 1 rule") : _t("Turn on %s rules", this.count);
    }

    /** The name with a gap where the person writes the amount. */
    parts(starter) {
        const [before, after] = starter.pattern.split("%(amount)s");
        return { before, after: after ?? "" };
    }

    async save() {
        const chosen = {};
        for (const [key, on] of Object.entries(this.state.chosen)) {
            if (on) {
                chosen[key] = Number(this.state.amounts[key]) || null;
            }
        }
        this.state.busy = true;
        try {
            const ids = await this.orm.call("skillforge.rule", "add_starters", [chosen]);
            this.notification.add(
                ids.length === 1 ? _t("1 rule is on.") : _t("%s rules are on.", ids.length),
                { type: "success" }
            );
            await this.action.doAction("odoo_ai_skillforge.rule_action");
        } finally {
            this.state.busy = false;
        }
    }

    writeOne() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "skillforge.rule",
            views: [[false, "form"]],
        });
    }
}

registry.category("actions").add("skillforge.starters", Starters);

class RulesController extends KanbanController {
    openStarters() {
        return this.actionService.doAction("odoo_ai_skillforge.starters_action");
    }
}

registry.category("views").add("skillforge_rules", {
    ...kanbanView,
    Controller: RulesController,
    buttonTemplate: "skillforge.RulesButtons",
});
