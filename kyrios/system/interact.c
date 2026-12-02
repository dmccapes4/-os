/* The console protocol is specified in docs/KYRIOS.md.
 *
 * The local keyboard, serial console, and SSH sessions share this parser.
 * A request is one line of text:
 *
 *     <port> <request> ...
 *
 * The port is written in decimal. Labels and record positions are
 * written as the tables and the record show them, in hexadecimal.
 *
 * At a port assigned to an operator's space:
 *     create <name> <content>      content is the rest of the line, as sent
 *     create-after <doc-id> <name> <content>
 *     read <label>
 *     revise <label> <content>
 *     list
 *
 * At the port of onyx:
 *     boot | halt | resume         traced
 *     record [from]                the record, from a position
 *     table <space>                a space's address table
 *     read <space> <label>         a document's bytes
 *     clew <space> <label>         every trace that names the document
 *     eth                          the Ethernet controller's status
 *     nvme                         probe the NVMe namespace, read-only
 *   Inspection adds no trace or decay weight. Ethernet status remains
 *   available at the local, serial and SSH consoles while halted.
 *
 * The standalone image compiles the terminal into kyrios.
 *
 * Other nonempty requests record the interaction and its outcome. The
 * graph derives the role from the port. SSH accepts any username.
 */
#include "kyrios.h"

enum kstate kstate;

static const char *const known[] = {
    "create", "read", "revise", "remove", "list", "link", "start", "stop",
    "point", "decide", "boot", "halt", "resume", "open-tool", "create-after", 0
};

static const char *known_word(const char *w, u64 n) {
    int i;
    for (i = 0; known[i]; i++)
        if (kstreqn(w, n, known[i])) return known[i];
    return 0;
}

static int is_space(char c) { return c == ' ' || c == '\t'; }

/* The next word at *p. Returns 0 when there is none. */
static int next_word(const char **p, const char *end, const char **w, u64 *n) {
    const char *q = *p;
    while (q < end && is_space(*q)) q++;
    *w = q;
    while (q < end && !is_space(*q)) q++;
    *n = (u64)(q - *w);
    *p = q;
    return *n > 0;
}

/* Content: what follows the one separator after the last word. */
static const char *content_at(const char *p, const char *end, u64 *n) {
    if (p < end && is_space(*p)) p++;
    *n = (u64)(end - p);
    return p;
}

int kyrios_name_ok(const char *w, u64 n) {
    u64 i;
    if (n < 1 || n > K_NAME) return 0;
    for (i = 0; i < n; i++) {
        char c = w[i];
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) continue;
        if (c == '.' || c == '_' || c == ':' || c == '/' || c == '#' || c == '+' || c == '>' || c == '-') continue;
        return 0;
    }
    return 1;
}

static int hex_octet(const char *s, u8 *out) {
    u8 hi, lo;
    char h = s[0], l = s[1];
    if      (h >= '0' && h <= '9') hi = (u8)(h - '0');
    else if (h >= 'a' && h <= 'f') hi = (u8)(h - 'a' + 10);
    else if (h >= 'A' && h <= 'F') hi = (u8)(h - 'A' + 10);
    else return 0;
    if      (l >= '0' && l <= '9') lo = (u8)(l - '0');
    else if (l >= 'a' && l <= 'f') lo = (u8)(l - 'a' + 10);
    else if (l >= 'A' && l <= 'F') lo = (u8)(l - 'A' + 10);
    else return 0;
    *out = (u8)((hi << 4) | lo);
    return 1;
}

static struct kdoc *prerequisite(const char *hex, u64 n) {
    u8 id[16];
    if (n != sizeof id * 2) return 0;
    for (u64 i = 0; i < sizeof id; i++) {
        if (!hex_octet(hex + 2*i, &id[i])) return 0;
    }
    for (int s = 0; s < kspace_count; s++)
        for (u64 i = 0; i < kspaces[s].count; i++)
            if (!memcmp(kspaces[s].docs[i].id, id, sizeof id)) return &kspaces[s].docs[i];
    return 0;
}

static void say(const char *s) {
    con_puts(s);
    con_putc('\n');
}

/* ---- onyx reads: nothing is written -------------------------------- */

static struct kdoc *named_document(const char **p, const char *end, struct kspace **spp) {
    const char *w;
    u64 n, label;
    struct kdoc *d;
    if (!next_word(p, end, &w, &n) || !(*spp = space_by_name(w, n))) {
        say("? no such space");
        return 0;
    }
    if (!next_word(p, end, &w, &n) || !kparse_hex(w, n, &label) || !(d = doc_by_label(*spp, label))) {
        say("? no such label");
        return 0;
    }
    return d;
}

static int onyx_read(const char *w, u64 n, const char *p, const char *end) {
    struct kspace *sp;
    struct kdoc *d;
    const char *a;
    u64 an, at, len;

    if (kstreqn(w, n, "record")) {
        at = 0;
        if (next_word(&p, end, &a, &an) && !kparse_hex(a, an, &at)) { say("? no such position"); return 1; }
        for (; at <= record_count(); at++) {
            const char *l = record_line(at, &len);
            con_write(l, len);
            con_putc('\n');
        }
        return 1;
    }
    if (kstreqn(w, n, "table")) {
        if (!next_word(&p, end, &a, &an) || !(sp = space_by_name(a, an))) { say("? no such space"); return 1; }
        con_write((const char *)sp->base, sp->table_length);
        return 1;
    }
    if (kstreqn(w, n, "read")) {
        if (!(d = named_document(&p, end, &sp))) return 1;
        if (d == kdoc_record) d->length = record_length();
        con_write((const char *)d->address, d->length);
        if (d->length && d->address[d->length - 1] != '\n') con_putc('\n');
        return 1;
    }
    if (kstreqn(w, n, "eth")) {
        board_eth_report();
        return 1;
    }
    if (kstreqn(w, n, "nvme")) {
        if (next_word(&p, end, &a, &an)) { say("? usage: 7038 nvme"); return 1; }
        const char *model;
        u64 bytes;
        const char *status = board_nvme_probe(&model, &bytes);
        if (status) { say(status); return 1; }
        con_puts("NVMe model: ");
        for (; *model; ++model)
            con_putc(*model >= ' ' && *model <= '~' ? *model : '?');
        con_puts("\nNamespace capacity: ");
        con_dec(bytes);
        con_puts(" bytes\nGraph storage: RAM (cleared on reboot)\n");
        return 1;
    }
    if (kstreqn(w, n, "clew")) {
        if (!(d = named_document(&p, end, &sp))) return 1;
        for (at = d->made; at && at <= d->last; at++) {
            const char *l;
            if (!record_line_names(at, sp, d)) continue;
            l = record_line(at, &len);
            con_write(l, len);
            con_putc('\n');
        }
        return 1;
    }
    return 0;
}

/* ---- one operation ---------------------------------------------------- */

static void record_full(void) {
    static int said;
    struct ktrace t;
    if (!said) {
        said = 1;
        memset(&t, 0, sizeof t);
        t.kind = "action";
        t.what = "halt";
        t.who = "system";
        t.result = "done";
        t.tag = "record full";
        record_append(&t);
        kstate = KS_HALTED;
    }
    say("? the record is full. kyrios is halted and takes nothing more.");
}

static void operation(const char *line, u64 n, u64 arrived) {
    const char *p = line, *end = line + n, *w, *content;
    u64 wn, port = 0, label = 0, clen = 0;
    struct ktrace in, act;
    struct kspace *sp;
    struct kdoc *d = 0;
    const char *what;
    u8 line_hash[32], was[32], *room;
    int onyx;

    if (!next_word(&p, end, &w, &wn)) return;           /* nothing arrived */

    memset(&in, 0, sizeof in);
    memset(&act, 0, sizeof act);
    in.kind = "interaction";
    act.kind = "action";
    act.who = "system";
    act.result = "refused";

    /* 1. The port. */
    if (!kparse_dec(w, wn, &port) || port > 0xffff) {
        if (!record_room()) { record_full(); return; }
        in.operation = act.operation = record_next();
        sha256_of(line, n, line_hash);
        in.length = arrived;
        in.hash = line_hash;
        record_append(&in);
        act.reason = arrived > n ? "line too long" : "unparsed";
        record_append(&act);
        return;
    }
    sp = space_by_port(port);
    onyx = (sp == &kspaces[SP_ONYX]);

    /* 2. The request word. A read by onyx is answered here and leaves
     *    nothing behind. */
    what = 0;
    if (next_word(&p, end, &w, &wn)) {
        if (onyx && arrived == n && onyx_read(w, wn, p, end)) return;
        what = known_word(w, wn);
    }

    if (!record_room()) { record_full(); return; }
    in.operation = act.operation = record_next();
    in.port = act.port = port;
    in.what = act.what = what;
    if (!what || arrived > n) {
        sha256_of(line, n, line_hash);
        in.length = arrived;
        in.hash = line_hash;
    }
    if (sp) {
        in.space = act.space = sp;
        in.who = onyx ? "onyx" : "operator";
    }

/* REFUSE writes both traces of a refused operation. REFUSE_ACTION writes
 * the action's trace when the interaction's is already in the record. */
#define REFUSE(why) do { record_append(&in); act.reason = (why); record_append(&act); return; } while (0)
#define REFUSE_ACTION(why) do { act.reason = (why); record_append(&act); return; } while (0)

    /* 3. Check the line length and port assignment. */
    if (arrived > n) REFUSE("line too long");
    if (!sp) REFUSE("port not assigned");

    /* 4. The port of onyx: boot, halt, resume. */
    if (onyx) {
        if (!what) REFUSE("unknown request");
        if (kstreq(what, "boot")) {
            if (kstate != KS_WAITING) REFUSE("already started");
            kstate = KS_RUNNING;
        } else if (kstreq(what, "halt")) {
            if (kstate != KS_RUNNING) REFUSE("not running");
            kstate = KS_HALTED;
            act.tag = "onyx";
        } else if (kstreq(what, "resume")) {
            if (kstate != KS_HALTED) REFUSE("not halted");
            kstate = KS_RUNNING;
        } else {
            REFUSE("not in v0.0.0");
        }
        record_append(&in);
        act.result = "done";
        record_append(&act);
        return;
    }

    /* 5. The operator's port accepts work while the graph is running.
     *    Standalone startup enters that state during kyrios_init(). */
    if (kstate == KS_WAITING) REFUSE("not started");
    if (kstate == KS_HALTED) REFUSE("halted");
    if (!what) REFUSE("unknown request");

    if (kstreq(what, "open-tool")) {
        const char *name, *extra, *reason = 0;
        u64 nn, xn;
        struct kspace *tool;
        if (sp != &kspaces[SP_HELLO]) REFUSE("operator only");
        if (!next_word(&p, end, &name, &nn) || next_word(&p, end, &extra, &xn))
            REFUSE("one tool space required");
        record_append(&in);
        tool = open_tool_space(name, nn, &reason);
        if (!tool) REFUSE_ACTION(reason);
        if (!tool->since) {
            tool->since = record_next();
            ports_render();
            act.what = "assign";
        }
        act.port = tool->port;
        act.space = tool;
        act.doc = kdoc_ports;
        act.where = 1;
        act.result = "done";
        record_append(&act);
        con_puts("{\"space\":\""); con_puts(tool->name);
        con_puts("\",\"port\":"); con_dec(tool->port); con_puts("}\n");
        return;
    }

    if (kstreq(what, "create") || kstreq(what, "create-after")) {
        const char *name;
        u64 nn;
        if (kstreq(what, "create-after")) {
            in.what = act.what = "create";
            in.tag = "create-after";
            if (!next_word(&p, end, &w, &wn) || !(act.after = prerequisite(w, wn)))
                REFUSE("missing prerequisite");
        }
        int have = next_word(&p, end, &name, &nn);
        content = content_at(p, end, &clen);
        in.length = clen;
        record_append(&in);
        if (!have || !kyrios_name_ok(name, nn)) REFUSE_ACTION("name");
        if (doc_by_name(sp, "file", name, nn)) REFUSE_ACTION("name exists");
        if (clen < 1) REFUSE_ACTION("no content");
        if (sp->count >= K_DOCS) REFUSE_ACTION("table full");
        if (!(room = space_room(sp, clen))) REFUSE_ACTION("space full");
        d = doc_new(sp, "file", name, nn);
        memcpy(room, content, clen);
        d->address = room;
        d->length = clen;
        sha256_of(room, clen, d->hash);
        d->hashed = 1;
        decay_new(d);
        act.doc = d;
        act.named = 1;
        act.where = 1;
        act.tag = "file";
        act.result = "done";
        record_append(&act);
        return;
    }

    if (kstreq(what, "read") || kstreq(what, "revise")) {
        int revise = kstreq(what, "revise");
        if (next_word(&p, end, &w, &wn) && kparse_hex(w, wn, &label)) d = doc_by_label(sp, label);
        content = content_at(p, end, &clen);
        in.doc = d;
        if (revise) in.length = clen;
        record_append(&in);
        if (!d) REFUSE_ACTION("no such label");
        act.doc = d;
        if (revise) {
            if (clen < 1) REFUSE_ACTION("no content");
            if (!(room = space_room(sp, clen))) REFUSE_ACTION("space full");
            memcpy(was, d->hash, 32);
            memcpy(room, content, clen);
            d->address = room;
            d->length = clen;
            sha256_of(room, clen, d->hash);
            decay_use(d, KU_REVISE);
            act.was = was;
        } else {
            decay_use(d, KU_READ);
        }
        act.where = 1;
        act.result = "done";
        record_append(&act);
        if (!revise) {
            con_write((const char *)d->address, d->length);
            con_putc('\n');
        }
        return;
    }

    record_append(&in);
    if (kstreq(what, "list")) {
        act.result = "done";
        record_append(&act);
        con_write((const char *)sp->base, sp->table_length);
        return;
    }
    if (kstreq(what, "boot") || kstreq(what, "halt") || kstreq(what, "resume")) REFUSE_ACTION("onyx only");
    REFUSE_ACTION("not in v0.0.0");
#undef REFUSE
#undef REFUSE_ACTION
}

void kyrios_line(const char *line, u64 n) {
    operation(line, n > K_LINE ? K_LINE : n, n);
}

/* ---- the main loop ----------------------------------------------------- */

static struct kline local_line;
static u64 next_second, second;

void kyrios_input(struct kline *line, int c) {
    if (console_navigation(line, c)) return;
    if (c == '\n' && line->after_cr) { line->after_cr = 0; return; }
    line->after_cr = (c == '\r');
    if (c == '\r' || c == '\n') {
        con_putc('\n');
        if (!console_submit(line) && line->arrived) operation(line->text, line->kept, line->arrived);
        line->kept = line->arrived = 0;
        console_prompt(line);
        return;
    }
    if (c == 8 || c == 127) {
        if (line->arrived) {
            if (line->kept == line->arrived) line->kept--;
            line->arrived--;
            con_puts("\b \b");
        }
        return;
    }
    if (c < 0x20 && c != '\t') return;
    line->arrived++;
    if (line->kept < K_LINE) line->text[line->kept++] = (char)c;
    con_putc((char)c);
}

void kyrios_open_console(void) {
    console_page(&local_line);
    kyrios_redraw_prompt();
}

void kyrios_redraw_prompt(void) {
    console_prompt(&local_line);
    con_write(local_line.text, local_line.kept);
}

void kyrios_turn(void) {
    int c = con_getc();
    u64 now = board_counter();

    if (c >= 0) kyrios_input(&local_line, c);
    board_eth_poll();

    if (!second) {
        second = board_counter_hz();
        next_second = now + second;
    }
    if (now >= next_second) {
        next_second += second;
        if (kstate == KS_RUNNING) decay_second();
    }
    if (c < 0) board_idle();
}
