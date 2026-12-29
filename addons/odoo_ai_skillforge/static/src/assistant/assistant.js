import {
    Component,
    markup,
    onMounted,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
    useProps,
} from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { Answer } from "../answers/answers";
import { Mode } from "../mode";
import { openNativeChat } from "../native_chat";
import { Effects, OperationCard, RulesMet } from "../operation/operation";

/** Talk to an AI that works in Odoo in the name of the person. */
export class Assistant extends Component {
    static template = "skillforge.Assistant";
    static components = { Answer, Effects, Layout, Mode, OperationCard, RulesMet };
    props = useProps(standardActionServiceProps);
    input = signal.ref();
    end = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, chat: null, text: "", busy: false, sent: "", keeping: null });
        onWillStart(() => this.load(this.props.action?.context?.chat_id));
        onMounted(() => {
            this.input()?.focus();
            const question = this.props.action?.context?.question;
            if (question && this.state.data.available && !this.state.chat) {
                this.state.text = question;
                this.send();
            }
        });
        onWillUnmount(() => (this.stopped = true));
    }

    async load(chatId) {
        const data = await this.orm.call("skillforge.chat", "screen_data", [chatId || false]);
        this.state.data = data;
        this.state.chat = data.chat && this.read(data.chat);
    }

    /** What the AI says arrives as HTML that the server has written from plain text. */
    read(chat) {
        for (const entry of chat.entries) {
            if (entry.kind === "say") {
                entry.html = markup(entry.html);
            }
        }
        return chat;
    }

    /** Leave the last thing in sight, once it is drawn. */
    follow() {
        setTimeout(() => this.end()?.scrollIntoView({ block: "end" }), 50);
    }

    get trying() {
        return this.state.chat?.trying || this.props.action?.params?.trying || "";
    }

    get waiting() {
        return this.state.chat?.waiting || [];
    }

    get canRetry() {
        const last = this.state.chat?.entries.at(-1);
        return !this.state.busy && last?.kind === "failed" && last.retry && this.state.chat.working;
    }

    /** One thing at a time: ask the server, and let the AI go on while it is its turn. */
    async run(call) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.keeping = null;
        this.stopped = false;
        this.follow();
        try {
            this.state.chat = this.read(await call());
            this.follow();
            while (this.state.chat.working && !this.stopped) {
                const chat = await this.orm.silent.call("skillforge.chat", "step", [this.state.chat.id]);
                this.state.chat = this.read(chat);
                this.follow();
                if (chat.entries.at(-1)?.kind === "failed") {
                    break;
                }
            }
        } finally {
            this.state.busy = false;
            this.state.sent = "";
            this.follow();
        }
    }

    async send(askAi = false, again = "") {
        const text = again || this.state.text.trim();
        if (!text || this.state.busy) {
            return;
        }
        const isNew = !this.state.chat;
        this.state.text = "";
        this.input().value = "";
        this.state.sent = text;
        try {
            await this.run(async () => {
                const chat = await this.orm.call("skillforge.chat", "say", [
                    this.state.chat?.id || false,
                    text,
                    this.trying || false,
                    askAi,
                ]);
                this.state.sent = "";
                if (isNew) {
                    this.state.data.chats.unshift({ id: chat.id, name: chat.name });
                }
                return chat;
            });
        } catch (error) {
            if (!this.state.chat || isNew) {
                this.state.text = text;
            }
            throw error;
        }
    }

    onKeydown(ev) {
        // Enter sends, and with Shift it is a new line. Not while an accent is being written.
        if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
            ev.preventDefault();
            this.send();
        }
    }

    stop() {
        this.stopped = true;
    }

    /** Odoo answered it by itself, and the person prefers the AI this time. */
    askAi(answer) {
        return this.send(true, answer.name);
    }

    /** Something that Odoo already knows how to answer, with one click. */
    askKept(question) {
        return this.send(false, question.name);
    }

    lookAgain() {
        return this.run(() => this.orm.call("skillforge.chat", "look_again", [this.state.chat.id]));
    }

    async keep() {
        this.state.chat = this.read(
            await this.orm.call("skillforge.chat", "keep", [this.state.chat.id, this.state.keeping])
        );
        this.state.keeping = null;
        this.notification.add(_t("From now on Odoo answers it by itself, at no cost."), { type: "success" });
    }

    retry() {
        return this.run(() => this.orm.call("skillforge.chat", "step", [this.state.chat.id]));
    }

    decide(ids, accept) {
        return this.run(() =>
            this.orm.call("skillforge.chat", "decide", [this.state.chat.id, ids, accept])
        );
    }

    /** Something was undone, or withdrawn: the conversation shows it as it is now. */
    reload() {
        return this.load(this.state.chat.id);
    }

    async start() {
        await this.load();
        this.state.keeping = null;
        this.input()?.focus();
    }

    forget() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete this conversation?"),
            body: _t("What the AI did stays as it is, and can still be undone."),
            confirmLabel: _t("Delete"),
            confirm: async () => {
                await this.orm.call("skillforge.chat", "forget", [this.state.chat.id]);
                await this.load();
            },
            cancel: () => {},
        });
    }

    get writeKey() {
        return _t("Write a key");
    }

    get anotherModel() {
        return _t("Use another model");
    }

    openNative() {
        return openNativeChat(this.env);
    }

    go(name) {
        return this.action.doAction(`odoo_ai_skillforge.${name}`);
    }
}

registry.category("actions").add("skillforge.assistant", Assistant);
