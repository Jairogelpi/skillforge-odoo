import { Component, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/** Whether the person sees each change before it is made. */
export class Mode extends Component {
    static template = "skillforge.Mode";
    props = useProps({ mode: t.string(), onChange: t.function() });

    setup() {
        this.orm = useService("orm");
    }

    async choose(mode) {
        if (mode !== this.props.mode) {
            await this.orm.call("skillforge.operation", "set_mode", [mode]);
            this.props.onChange(mode);
        }
    }
}
