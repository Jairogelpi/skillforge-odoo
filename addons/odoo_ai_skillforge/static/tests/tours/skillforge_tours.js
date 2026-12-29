import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("skillforge_rules", {
    steps: () => [
        { content: "Go to the ready-made rules", trigger: "button:contains(Choose rules), button:contains(Add rules)", run: "click" },
        { content: "Choose one", trigger: "#o_sf_delete_contact", run: "click" },
        { content: "Turn it on", trigger: ".o_control_panel .btn-primary:contains(Turn on 1 rule)", run: "click" },
        { content: "It is there", trigger: ".o_kanban_record:contains(Delete contacts)", run: "click" },
        { content: "And it can be read", trigger: ".o_form_view .o_field_widget[name=model_id]:contains(Contact), .o_form_view .o_field_widget[name=model_id] input:value(Contact)" },
    ],
});

registry.category("web_tour.tours").add("skillforge_assistant", {
    steps: () => [
        { content: "Ask for something", trigger: "#o_sf_say", run: "edit Paint the workshop" },
        { content: "Send it", trigger: "button:contains(Send):enabled", run: "click" },
        { content: "See the change before it happens", trigger: ".o_sf_operation:contains(Taller Norte)" },
        { content: "Say yes", trigger: ".o_sf_operation .btn-primary:contains(Do it)", run: "click" },
        { content: "The AI goes on", trigger: ".o_sf_ai:contains(It is painted.)" },
        { content: "Change your mind", trigger: ".o_sf_operation button:contains(Undo)", run: "click" },
        { content: "It is as it was", trigger: ".o_sf_operation .o_sf_state:contains(Undone)" },
    ],
});

registry.category("web_tour.tours").add("skillforge_history", {
    steps: () => [
        { content: "What the AI did is there", trigger: ".o_data_row:contains(Taller Norte)" },
        { content: "Check it", trigger: "button[name=action_check_history]", run: "click" },
        { content: "Nobody touched it", trigger: ".o_notification:contains(All right)" },
        { content: "Open it", trigger: ".o_data_row:contains(Taller Norte) td[name=name]", run: "click" },
        { content: "See the steps", trigger: ".o_sf_operation .o_sf_steps:contains(Marta Gil)" },
    ],
});
