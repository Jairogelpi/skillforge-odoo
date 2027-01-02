import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { money, notPaid, percent, read, whole } from "./figures";

/** What the AI has cost, what was not paid and where that comes from. */
export class Savings extends Component {
    static template = "skillforge.Savings";
    static components = { Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, busy: false });
        this.money = money;
        this.whole = whole;
        this.notPaid = notPaid;
        this.percent = percent;
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("skillforge.usage", "screen_data", []);
    }

    get now() {
        return this.state.data.now;
    }

    /** There is money to talk about only when what the model charges is known. */
    get hasMoney() {
        return this.now.answers > this.now.unpriced;
    }

    get title() {
        if (this.hasMoney) {
            return _t("The AI has cost %s this month", money(this.now.cost));
        }
        if (this.now.answers) {
            return _t("The AI has read %s tokens this month", whole(read(this.now)));
        }
        return this.now.full ? _t("Your apps have read less this month") : _t("Nothing spent this month");
    }

    get without() {
        return _t("Without what is saved here it would have been about %s.", money(this.now.cost + notPaid(this.now)));
    }

    get paidShare() {
        const all = this.now.cost + notPaid(this.now);
        return all > 0 ? Math.round((100 * this.now.cost) / all) : 100;
    }

    /** Each way of saving, with what is known about it and nothing else. */
    get ways() {
        const { now } = this;
        const { quick, questions, skills } = this.state.data;
        return [
            {
                key: "reuse",
                name: _t("What was already sent is not paid in full again"),
                fact: read(now)
                    ? _t("%s of what the AI read had been sent before", percent(now.reused, read(now)))
                    : _t("In a long conversation, almost everything"),
                worth: this.hasMoney ? money(now.saved) : "",
                how: _t("What those tokens cost new, less what the provider charged for them."),
            },
            {
                key: "kept",
                name: _t("What you ask often, Odoo answers without AI"),
                fact: now.kept === 1 ? _t("1 answer") : _t("%s answers", whole(now.kept)),
                worth: now.saved_kept ? money(now.saved_kept) : "",
                how: _t("What the AI charged the first time that it answered each one."),
                action: { name: "answers_action", label: questions ? _t("See the questions") : _t("How it works") },
            },
            {
                key: "learned",
                name: _t("What was taught, Odoo does without the AI writing it again"),
                fact: now.changes
                    ? _t("%(learned)s of %(all)s changes (%(share)s)", {
                          learned: whole(now.learned),
                          all: whole(now.changes),
                          share: percent(now.learned, now.changes),
                      })
                    : _t("After three times with your yes, Odoo knows how to do it"),
                worth: now.saved_learned ? money(now.saved_learned) : "",
                how: _t("What the AI charged for each request while it was taught, less what it charged now."),
                action: { name: "action_skills", label: skills ? _t("See what it knows") : _t("How it works") },
            },
            {
                key: "quick",
                name: quick ? _t("A quick model goes first") : _t("The model thinks just enough"),
                fact: now.leveled
                    ? _t("%(quick)s of %(all)s answers did not need more", {
                          quick: whole(now.quick),
                          all: whole(now.leveled),
                      })
                    : _t("It only thinks more when it gets stuck"),
                worth: "",
                how: _t("It is not turned into money: nobody knows what the other one would have written."),
            },
            {
                key: "data",
                name: _t("The data travels without padding"),
                fact: now.full
                    ? _t("%s fewer letters", percent(now.full - now.sent, now.full))
                    : _t("The same data with fewer letters"),
                worth: "",
                how: _t("Also for Claude, ChatGPT and the other apps that sign in."),
            },
        ];
    }

    /** What the AI cost for each change that somebody wanted. */
    each(month) {
        return month.changes && month.answers > month.unpriced ? money(month.cost / month.changes) : "-";
    }

    get hours() {
        return new Intl.NumberFormat(user.lang, { maximumFractionDigits: 1 }).format(this.now.minutes / 60);
    }

    get limitShare() {
        const { limit } = this.state.data;
        return limit ? Math.min(100, Math.round((100 * this.now.cost) / limit)) : 0;
    }

    get isNear() {
        const { limit, warn } = this.state.data;
        return limit > 0 && this.now.cost >= warn;
    }

    month(date) {
        const [year, month] = date.split("-").map(Number);
        const name = new Intl.DateTimeFormat(user.lang, { month: "long", year: "numeric" });
        return name.format(new Date(year, month - 1, 1));
    }

    async lookUp() {
        this.state.busy = true;
        try {
            const found = await this.orm.call("skillforge.price", "look_up", []);
            this.notification.add(
                found ? _t("The price is there. It counts from now on.") : _t("It is not in the list. Write it yourself."),
                { type: found ? "success" : "warning" }
            );
            await (found ? this.load() : this.go("price_action"));
        } finally {
            this.state.busy = false;
        }
    }

    go(name, options) {
        return this.action.doAction(`odoo_ai_skillforge.${name}`, options);
    }
}

registry.category("actions").add("skillforge.savings", Savings);
