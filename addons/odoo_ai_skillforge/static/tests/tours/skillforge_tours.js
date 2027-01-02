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

registry.category("web_tour.tours").add("skillforge_person_meets_a_rule", {
    steps: () => [
        { content: "Change the phone", trigger: ".o_field_widget[name=phone] input", run: "edit 600 000 000" },
        { content: "Save it", trigger: ".o_form_button_save", run: "click" },
        { content: "It says what happens, not that something failed", trigger: ".modal-title:contains(This needs an OK)" },
        { content: "And who gives it", trigger: ".modal-body:contains(Marta Gil)" },
        { content: "Go on", trigger: ".modal-footer .btn-primary", run: "click" },
        { content: "What was written is still there", trigger: ".o_field_widget[name=phone] input:value(600 000 000)" },
        { content: "Leave it", trigger: ".o_form_button_cancel", run: "click" },
        { content: "It is as before", trigger: ".o_form_saved" },
    ],
});

registry.category("web_tour.tours").add("skillforge_keep_a_question", {
    steps: () => [
        { content: "Ask for something", trigger: "#o_sf_say", run: "edit Where is Taller Norte?" },
        { content: "Send it", trigger: "button:contains(Send):enabled", run: "click" },
        { content: "The AI answers", trigger: ".o_sf_ai:contains(In Zamora)" },
        { content: "Keep it", trigger: "button:contains(Next time, without AI)", run: "click" },
        { content: "As it is", trigger: ".o_sf_keep button:contains(Keep it)", run: "click" },
        { content: "It is kept", trigger: ".o_notification:contains(at no cost)" },
        { content: "Start again", trigger: ".o_control_panel button:contains(New conversation)", run: "click" },
        { content: "It is there", trigger: ".o_sf_start button:contains(Where is Taller Norte?)", run: "click" },
        { content: "Odoo answers", trigger: ".o_sf_answer td:contains(Zamora)" },
        { content: "And it says so", trigger: ".o_sf_answer footer:contains(No AI, no cost)" },
        { content: "Open the records", trigger: ".o_sf_answer button:contains(Open in Odoo)", run: "click" },
        { content: "They are the same", trigger: ".o_data_row:contains(Taller Norte)" },
    ],
});

registry.category("web_tour.tours").add("skillforge_savings", {
    steps: () => [
        { content: "What it has cost", trigger: "h1:contains($0.03)" },
        { content: "What was not paid", trigger: ".o_sf_ways li:contains(1 answer) b:contains($0.03)" },
        { content: "The limit", trigger: ".o_sf_split:contains($10.00)" },
        { content: "See the questions", trigger: "button:contains(See the questions)", run: "click" },
        { content: "Ask one", trigger: ".o_sf_question button.o_sf_title", run: "click" },
        { content: "Odoo answers", trigger: ".o_sf_answer td:contains(Zamora)" },
        { content: "It counts", trigger: ".o_sf_question small:contains(Asked 2 times)" },
        { content: "Share it", trigger: ".o_sf_question label", run: "click" },
        { content: "It is for everybody", trigger: ".o_sf_question input:checked" },
        { content: "Delete it", trigger: ".o_sf_question button:contains(Delete)", run: "click" },
        { content: "Yes", trigger: ".modal-footer .btn-primary", run: "click" },
        { content: "There is none", trigger: "h1:contains(Pay for a question only once)" },
    ],
});

registry.category("web_tour.tours").add("skillforge_programs", {
    steps: () => [
        { content: "Inspect what was learned", trigger: ".o_data_row td[name=example_text]:contains(update)", run: "click" },
        { content: "See the value", trigger: ".o_form_view [name=value_text]:contains(3)" },
        { content: "Stop practice", trigger: "button[name=action_disable]", run: "click" },
        { content: "It can be resumed", trigger: "button[name=action_enable]:contains(Resume)" },
    ],
});

registry.category("web_tour.tours").add("skillforge_skills", {
    steps: () => [
        { content: "Open what it has learned", trigger: ".o_data_row td[name=name]:contains(Pinta los contactos de)", run: "click" },
        { content: "It says what it does", trigger: ".o_form_view .o_field_widget[name=about]:contains(:)" },
        { content: "And the ways that were approved", trigger: ".o_form_view .o_field_widget[name=version_ids] .o_data_row button[name=action_use_version]" },
        { content: "Turn it off", trigger: "button[name=action_off]", run: "click" },
        { content: "And on again", trigger: "button[name=action_on]", run: "click" },
        { content: "It can be turned off", trigger: "button[name=action_off]" },
    ],
});
