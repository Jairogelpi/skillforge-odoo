import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/** What Odoo answers by itself: the data as it is now, for whoever asks. */
export class Answer extends Component {
    static template = "skillforge.Answer";
    props = useProps({ answer: t.object(), onAskAi: t.function().optional() });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    more(table) {
        return table.total > table.rows.length;
    }

    async open(index) {
        const { question } = this.props.answer;
        const action = await this.orm.call("skillforge.question", "open_records", [question, index]);
        return this.action.doAction(action);
    }

    openOne(table, row) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: table.model,
            res_id: row.id,
            views: [[false, "form"]],
        });
    }
}

/** The questions that no AI has to answer again. */
export class Answers extends Component {
    static template = "skillforge.Answers";
    static components = { Answer, Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, open: null, answer: null, busy: false });
        onWillStart(async () => {
            await this.load();
            const wanted = this.props.action?.context?.question_id;
            if (this.state.data.questions.some((question) => question.id === wanted)) {
                await this.ask(wanted);
            }
        });
    }

    async load() {
        this.state.data = await this.orm.call("skillforge.question", "screen_data", []);
    }

    get start() {
        return this.state.data.assistant ? _t("Ask the AI something") : _t("Connect Claude or ChatGPT");
    }

    async toggle(id) {
        if (this.state.open === id) {
            this.state.open = null;
            return;
        }
        await this.ask(id);
    }

    async ask(id) {
        this.state.busy = true;
        try {
            this.state.answer = await this.orm.call("skillforge.question", "ask", [id]);
            this.state.open = id;
            this.state.data.questions.find((question) => question.id === id).uses += 1;
        } finally {
            this.state.busy = false;
        }
    }

    async share(question) {
        await this.orm.call("skillforge.question", "share", [question.id, !question.shared]);
        await this.load();
    }

    forget(question) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete this question?"),
            body: _t("Nothing changes in Odoo. The next time, the AI answers it."),
            confirmLabel: _t("Delete"),
            confirm: async () => {
                await this.orm.call("skillforge.question", "forget", [question.id]);
                await this.load();
            },
            cancel: () => {},
        });
    }

    talk() {
        const name = this.state.data.assistant ? "assistant_action" : "connect_action";
        return this.action.doAction(`odoo_ai_skillforge.${name}`);
    }
}

registry.category("actions").add("skillforge.answers", Answers);
