import { Component, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { Mode } from "../mode";
import { openNativeChat } from "../native_chat";
import { OperationCard, OperationLine } from "../operation/operation";

/** What waits for this person, and what the AI has done lately. */
export class Home extends Component {
    static template = "skillforge.Home";
    static components = { Layout, Mode, OperationCard, OperationLine };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, busy: false, question: "" });
        const bus = useService("bus_service");
        const reload = () => this.load();
        bus.subscribe("skillforge/changed", reload);
        onWillUnmount(() => bus.unsubscribe("skillforge/changed", reload));
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.silent.call("skillforge.operation", "home_data", []);
    }

    /** Nobody has set it up yet: say what it is for and where to start. */
    get isNew() {
        const { rules, waiting, asked, recent } = this.state.data;
        return !rules && !waiting.length && !asked.length && !recent.length;
    }

    /** What the person is going to see, before there is anything to show. */
    get sample() {
        return {
            id: 0,
            name: _t("Change: S00042, Oak table"),
            kind: "ai",
            source: "Claude",
            mine: true,
            state: "waiting",
            can_decide: true,
            icon: this.state.data.sample_icon,
            effects: [
                {
                    kind: "change",
                    model: _t("Sales Order Line"),
                    name: "",
                    fields: [{ label: _t("Discount"), from: "0 %", to: "25 %" }],
                },
            ],
            rules: [
                {
                    outcome: "ask",
                    name: _t("Discounts above 15 %"),
                    why: _t("A big discount eats the profit of the sale."),
                    facts: [],
                },
            ],
            details: [],
            steps: [],
            others: "",
            date: this.state.data.now,
        };
    }

    get title() {
        const count = this.state.data.waiting.length;
        if (!count) {
            return _t("Nothing waits for you");
        }
        return count === 1 ? _t("1 thing waits for you") : _t("%s things wait for you", count);
    }

    get isConnected() {
        const { assistant, connected, native } = this.state.data;
        return assistant || connected || native;
    }

    get week() {
        const { week } = this.state.data;
        return [
            { key: "done", count: week.done || 0, label: _t("done") },
            { key: "stopped", count: week.blocked || 0, label: _t("stopped by a rule") },
            {
                key: "refused",
                count: (week.refused || 0) + (week.undone || 0),
                label: _t("refused or undone"),
            },
        ];
    }

    /** The ones that this person can decide on alone, to say yes to all of them at once. */
    get plain() {
        return this.state.data.waiting.filter((op) => op.state === "waiting" && !op.rules.length);
    }

    async acceptPlain() {
        this.state.busy = true;
        try {
            const ids = this.plain.map((op) => op.id);
            await this.orm.call("skillforge.operation", "action_accept", [ids]);
            await this.load();
        } finally {
            this.state.busy = false;
        }
    }

    /** There is an AI to talk to here: ours with a key, or the one of Odoo Enterprise. */
    get canTalk() {
        return this.state.data.assistant || this.state.data.native;
    }

    talk() {
        return this.state.data.assistant ? this.go("assistant_action") : openNativeChat(this.env);
    }

    ask() {
        const question = this.state.question.trim();
        if (!question) {
            return;
        }
        if (this.state.data.assistant) {
            return this.go("assistant_action", { props: {}, additionalContext: { question } });
        }
        this.state.question = "";
        return openNativeChat(this.env, question);
    }

    openHistory(filter) {
        return this.go("operation_action", {
            additionalContext: { [`search_default_${filter}`]: 1 },
        });
    }

    async toggleExample() {
        const method = this.state.data.example ? "remove" : "load";
        await this.orm.call("skillforge.example", method, []);
        await this.load();
    }

    go(name, options) {
        return this.action.doAction(`odoo_ai_skillforge.${name}`, options);
    }
}

registry.category("actions").add("skillforge.home", Home);
