import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { WarningDialog } from "@web/core/errors/error_dialogs";

/** A rule has stopped what a person was doing. Nothing has failed, so it is not told as a failure. */
export class RuleStopDialog extends WarningDialog {
    inferTitle() {
        return this.props.data?.context?.outcome === "ask" ? _t("This needs an OK") : _t("A rule does not allow this");
    }
}

registry.category("error_dialogs").add("odoo.addons.odoo_ai_skillforge.tools.acting.RuleStop", RuleStopDialog);
