import { user } from "@web/core/user";

/** Dollars, which is what the providers charge. The small ones need more figures to say something. */
export function money(amount) {
    const small = amount !== 0 && Math.abs(amount) < 0.01;
    return new Intl.NumberFormat(user.lang, {
        style: "currency",
        currency: "USD",
        minimumFractionDigits: small ? 4 : 2,
        maximumFractionDigits: small ? 4 : 2,
    }).format(amount);
}

export function whole(number) {
    return new Intl.NumberFormat(user.lang).format(number);
}

export function percent(part, all) {
    const share = all ? part / all : 0;
    return new Intl.NumberFormat(user.lang, { style: "percent" }).format(share);
}

/** What the AI read, in tokens, however it was charged. */
export function read(month) {
    return month.fresh + month.reused + month.stored;
}

/** What was not paid, as far as it can be known. */
export function notPaid(month) {
    return month.saved + month.saved_kept + month.saved_learned;
}
