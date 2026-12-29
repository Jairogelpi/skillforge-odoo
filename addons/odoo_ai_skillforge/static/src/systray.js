import { Component, onWillStart, onWillUnmount, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/** How many things wait for the person, wherever they are in Odoo. Nothing if there are none. */
export class Waiting extends Component {
    static template = "skillforge.Waiting";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ count: 0 });
        const bus = useService("bus_service");
        const load = () => this.load();
        bus.subscribe("skillforge/changed", load);
        onWillUnmount(() => bus.unsubscribe("skillforge/changed", load));
        onWillStart(() => {
            this.load();
        });
    }

    async load() {
        this.state.count = await this.orm.silent.call("skillforge.operation", "waiting_count", []);
    }

    open() {
        return this.action.doAction("odoo_ai_skillforge.home_action", { clearBreadcrumbs: true });
    }
}

registry.category("systray").add("skillforge.waiting", { Component: Waiting }, { sequence: 35 });
