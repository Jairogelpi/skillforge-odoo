/**
 * The chat of the AI of Odoo, which only Enterprise has: SkillForge does not put another one next
 * to it.
 */
export function openNativeChat(env, userMessage = null) {
    return env.services.aiChatLauncher?.launchAIChat({
        interfaceKey: "systray_ai_button",
        userMessage,
    });
}
