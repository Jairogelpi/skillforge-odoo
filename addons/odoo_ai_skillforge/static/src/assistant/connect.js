import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDate } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

/** Use the Claude or the ChatGPT that the person already pays for. */
export class Connect extends Component {
    static template = "skillforge.Connect";
    static components = { Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, app: "Claude" });
        onWillStart(async () => {
            this.state.data = await this.orm.call("skillforge.connection", "screen_data", []);
        });
    }

    /** Odoo Enterprise has a door of its own for the apps that it knows. */
    addressOf(name) {
        const { address, native_apps, native_address } = this.state.data;
        return native_apps?.includes(name) ? native_address : address;
    }

    /** Claude and ChatGPT call from the internet: they do not see an address of this network. */
    get isPublic() {
        const { protocol, hostname } = new URL(this.state.data.address);
        const inside = /^(localhost|.*\.(local|localhost|lan|internal)|\[.*\]|[\d.]+|[^.]+)$/;
        return protocol === "https:" && !inside.test(hostname);
    }

    /** What to do in each app, step by step. */
    get apps() {
        const accept = { text: _t("Odoo opens. Say yes, and it is connected.") };
        return [
            {
                name: "Claude",
                far: true,
                steps: [
                    { text: _t("In Claude, open Settings, Connectors, and press Add custom connector.") },
                    { text: _t("Paste this address and press Connect."), copy: this.addressOf("Claude") },
                    accept,
                ],
            },
            {
                name: "ChatGPT",
                far: true,
                steps: [
                    { text: _t("In ChatGPT, open Settings, Apps, Advanced settings, and turn on Developer mode.") },
                    { text: _t("Press Create app and paste this address."), copy: this.addressOf("ChatGPT") },
                    accept,
                ],
            },
            {
                name: "Claude Code",
                steps: [
                    {
                        text: _t("Run this in a terminal."),
                        copy: `claude mcp add --transport http odoo ${this.addressOf("Claude Code")}`,
                    },
                    { text: _t("Open Claude Code, write /mcp and choose odoo.") },
                    accept,
                ],
            },
            {
                name: "Codex",
                steps: [
                    {
                        text: _t("Run this in a terminal."),
                        copy: `codex mcp add odoo --url ${this.addressOf("Codex")}`,
                    },
                    accept,
                ],
            },
            {
                name: _t("Another app"),
                steps: [
                    { text: _t("In any app that takes MCP servers, add this address."), copy: this.addressOf("") },
                    accept,
                ],
            },
        ];
    }

    get app() {
        return this.apps.find((app) => app.name === this.state.app) || this.apps[0];
    }

    day(date) {
        return formatDate(deserializeDateTime(date));
    }

    async copy(text) {
        await browser.navigator.clipboard.writeText(text);
        this.notification.add(_t("Copied"), { type: "success" });
    }

    disconnect(connection) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Disconnect %s?", connection.name),
            body: _t("It stops working here at once. What it did stays as it is."),
            confirmLabel: _t("Disconnect"),
            confirm: async () => {
                this.state.data = await this.orm.call("skillforge.connection", "disconnect", [
                    connection.id,
                ]);
            },
            cancel: () => {},
        });
    }
}

registry.category("actions").add("skillforge.connect", Connect);
