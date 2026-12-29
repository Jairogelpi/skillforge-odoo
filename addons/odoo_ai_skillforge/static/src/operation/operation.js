import { Component, onWillStart, onWillUpdateProps, proxy, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const SHOWN = 4;

/** What was touched, record by record: how it is now and how it would be left. */
export class Effects extends Component {
    static template = "skillforge.Effects";
    props = useProps({
        effects: t.array(),
        done: t.boolean().optional(false),
        // The name is already in the title of the card.
        titled: t.boolean().optional(false),
    });

    setup() {
        this.state = proxy({ all: false });
    }

    get shown() {
        return this.state.all ? this.props.effects : this.props.effects.slice(0, SHOWN);
    }

    get hidden() {
        return this.props.effects.length - this.shown.length;
    }

    /** What it does is said with words, and not only with a colour. */
    verb(kind) {
        return this.props.done
            ? {
                  add: _t("Created"),
                  change: _t("Changed"),
                  archive: _t("Archived"),
                  remove: _t("Deleted"),
              }[kind]
            : {
                  add: _t("Creates"),
                  change: _t("Changes"),
                  archive: _t("Archives"),
                  remove: _t("Deletes"),
              }[kind];
    }
}

/** The rules that something met, with the figures that made it so. */
export class RulesMet extends Component {
    static template = "skillforge.RulesMet";
    props = useProps({
        rules: t.array(),
        facts: t.boolean().optional(false),
        // It was done: the rule asked, and somebody said yes.
        passed: t.boolean().optional(false),
    });
    icons = { ask: "schedule", block: "close", note: "warning" };

    label(outcome) {
        return {
            ask: this.props.passed ? _t("It got its OK") : _t("Needs an OK"),
            block: _t("Not allowed"),
            note: _t("Pointed out"),
        }[outcome];
    }
}

/** One operation of an AI, and what the person can do about it. */
export class OperationCard extends Component {
    static template = "skillforge.OperationCard";
    static components = { Effects, RulesMet };
    props = useProps({
        operation: t.object(),
        busy: t.boolean().optional(false),
        steps: t.boolean().optional(false),
        onDecide: t.function().optional(),
        onChanged: t.function().optional(() => () => {}),
    });
    reason = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ busy: false, refusing: false, reason: "" });
    }

    get op() {
        return this.props.operation;
    }

    get busy() {
        return this.props.busy || this.state.busy;
    }

    /** One record, and what happens to it is in the title. */
    get isSingle() {
        const { effects } = this.op;
        return effects.length === 1 && ["add", "change"].includes(effects[0].kind);
    }

    get exactDate() {
        return formatDateTime(deserializeDateTime(this.op.date));
    }

    /** Who asks for it, with what and when. */
    get origin() {
        const { source, mine, user, date, kind } = this.op;
        const when = deserializeDateTime(date).toRelative();
        if (kind === "person") {
            return mine ? when : `${user}, ${when}`;
        }
        const who = source || _t("An AI");
        return mine
            ? `${who}, ${when}`
            : _t("%(ai)s for %(person)s, %(date)s", { ai: who, person: user, date: when });
    }

    get yes() {
        if (this.op.state === "asked") {
            return _t("Allow it");
        }
        return this.op.others ? _t("Ask %s for the OK", this.op.others) : _t("Do it");
    }

    get tone() {
        return (
            { done: "good", allowed: "good", blocked: "bad", failed: "bad", asked: "wait" }[
                this.op.state
            ] || "quiet"
        );
    }

    /** What happened after somebody decided. */
    get ending() {
        const { state, decided_by: who, mine, others } = this.op;
        if (state === "asked" && mine) {
            return _t("It waits for the OK of %s. Nothing has changed yet.", others);
        }
        if (state === "allowed") {
            return mine ? _t("%s said yes. You can do it now.", who) : _t("%s said yes.", who);
        }
        if (state === "refused" && who && !(mine && who === this.op.user)) {
            return _t("%s said no.", who);
        }
        return "";
    }

    async run(method, args = []) {
        this.state.busy = true;
        try {
            const cards = await this.orm.call("skillforge.operation", method, [[this.op.id], ...args]);
            this.state.refusing = false;
            await this.props.onChanged(cards[0]);
        } finally {
            this.state.busy = false;
        }
    }

    accept() {
        return this.props.onDecide ? this.props.onDecide(this.op, true) : this.run("action_accept");
    }

    /** Whoever asked for it wants to know why. When it is your own, no is no. */
    refuse() {
        if (this.op.state === "asked") {
            this.state.refusing = true;
            return;
        }
        return this.props.onDecide ? this.props.onDecide(this.op, false) : this.run("action_refuse");
    }

    sendRefusal() {
        return this.run("action_refuse", [this.state.reason]);
    }

    open() {
        const { model, id } = this.op.record;
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
        });
    }

    stepDate(step) {
        return formatDateTime(deserializeDateTime(step.date));
    }
}

/** An operation in one line, for the lists. */
export class OperationLine extends OperationCard {
    static template = "skillforge.OperationLine";
    static components = {};

    show() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "skillforge.operation",
            res_id: this.op.id,
            views: [[false, "form"]],
        });
    }
}

/** The operation inside its form, where links and activities lead. */
export class OperationWidget extends Component {
    static template = "skillforge.OperationWidget";
    static components = { OperationCard };
    props = useProps(standardWidgetProps);

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ operation: null });
        onWillStart(() => this.load(this.props.record.resId));
        onWillUpdateProps((next) => {
            if (next.record.resId !== this.state.operation?.id) {
                return this.load(next.record.resId);
            }
        });
    }

    async load(id) {
        this.state.operation = id && (await this.orm.call("skillforge.operation", "card", [id]));
    }
}

registry.category("view_widgets").add("skillforge_operation", { component: OperationWidget });
