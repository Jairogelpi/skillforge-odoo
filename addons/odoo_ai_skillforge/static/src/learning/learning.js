import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/** What people keep correcting after the AI, and what to do so that it stops happening. */
export class Learning extends Component {
    static template = "skillforge.Learning";
    static components = { Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, open: null, text: "", guide: "", busy: false });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("skillforge.suggestion", "screen_data", []);
    }

    teach(suggestion) {
        Object.assign(this.state, { open: suggestion.id, text: "", guide: "" });
    }

    async run(call) {
        this.state.busy = true;
        try {
            return await call();
        } finally {
            this.state.busy = false;
        }
    }

    write(suggestion) {
        return this.run(async () => {
            this.state.text = await this.call("action_write", suggestion);
        });
    }

    save(suggestion) {
        return this.run(async () => {
            await this.call("action_guide", suggestion, this.state.text, Number(this.state.guide) || false);
            await this.close(_t("The AI will read it from now on."));
        });
    }

    makeRule(suggestion, tested = "") {
        return this.run(async () => {
            await this.call("action_rule", suggestion, tested);
            await this.close(_t("From now on somebody looks at it first. You can change it in Rules."));
        });
    }

    forget(suggestion) {
        return this.run(async () => {
            await this.call("action_forget", suggestion);
            await this.close();
        });
    }

    call(method, suggestion, ...args) {
        return this.orm.call("skillforge.suggestion", method, [[suggestion.id], ...args]);
    }

    async close(message) {
        this.state.open = null;
        await this.load();
        if (message) {
            this.notification.add(message, { type: "success" });
        }
    }
}

registry.category("actions").add("skillforge.learning", Learning);
