/* Interactive operator pages. Graph mutations still go through kyrios_line. */
#include "kyrios.h"

enum page { OVERVIEW, DOCUMENTS, NETWORK, AUDIT, PAGE_COUNT };
enum field { COMMAND, NAME, READ_LABEL, REVISE_LABEL, NEW_CONTENT, REPLACEMENT };
enum { PAGE_SIZE = 6 };
static const char *const tabs[] = {"1 Overview", "2 Documents", "3 Network", "4 Audit"};
static const char *const prompts[] = {
    "kyrios> ", "Document name> ", "Read label (hex)> ", "Revise label (hex)> ",
    "Content> ", "Replacement content> "
};

void console_prompt(const struct kline *line) { con_puts(prompts[line->field]); }

static void documents(struct kline *line) {
    struct kspace *sp = &kspaces[SP_HELLO];
    con_puts("hello-kyrios    ");
    con_dec(sp->count);
    con_puts(" documents in RAM\n\n");
    if (!sp->count) con_puts("No documents yet. Enter C to create the first one.\n");
    for (u64 i = line->offset; i < sp->count && i < line->offset + PAGE_SIZE; i++) {
        const struct kdoc *doc = &sp->docs[i];
        con_puts("  "); con_hex(doc->label); con_puts("    ");
        con_puts(doc->name); con_puts("    "); con_dec(doc->length); con_puts(" bytes\n");
    }
    if (line->offset) con_puts("P Previous page    ");
    if (line->offset + PAGE_SIZE < sp->count) con_puts("N Next page");
    con_puts("\n\nC Create    R Read    E Revise\n");
}

void console_page(struct kline *line) {
    con_puts("\033[H\033[J\033[36mKYRIOS\033[0m  /  Operator console\n\n");
    for (int i = 0; i < PAGE_COUNT; i++) {
        if (i == line->page) con_puts("\033[44m\033[37m");
        con_putc(' '); con_puts(tabs[i]); con_putc(' ');
        if (i == line->page) con_puts("\033[0m");
    }
    con_puts("\n\n");
    switch (line->page) {
    case OVERVIEW:
        con_puts("Graph state      ");
        con_puts(kstate == KS_RUNNING ? "\033[32mRunning" :
                 kstate == KS_HALTED ? "\033[33mHalted" : "\033[33mWaiting");
        con_puts("\033[0m\nBoot source      Standalone SD\nGraph storage    RAM (cleared on reboot)\nSpaces           ");
        con_dec(kspace_count);
        con_puts("\nTrace events     "); con_dec(record_count());
        con_puts("\n\nT Read SoC temperature\n");
        break;
    case DOCUMENTS: documents(line); break;
    case NETWORK: board_eth_report(); break;
    case AUDIT:
        con_puts("Trace events     "); con_dec(record_count());
        con_puts("\nInspection port  7038\n\nL Show the latest three events\n");
        break;
    }
    con_puts("\n\033[36mLeft/Right or 1-4 + Enter\033[0m  Pages    Enter  Refresh\n<port> <request>  Run a console command\n");
}

/* Terminal arrow keys arrive as ESC [ C/D or ESC O C/D. */
int console_navigation(struct kline *line, int c) {
    if (c == 27) { line->escape = 1; return 1; }
    if (!line->escape) return 0;
    if (line->escape == 1) {
        line->escape = c == '[' || c == 'O' ? 2 : 0;
        return line->escape != 0;
    }
    if (c < 0x20 || c > 0x7e) {
        line->escape = 0;
        return 0;
    }
    if (c >= 0x40) {
        line->escape = 0;
        if (!line->arrived && line->field == COMMAND && (c == 'C' || c == 'D')) {
            line->page = (line->page + (c == 'C' ? 1 : PAGE_COUNT - 1)) % PAGE_COUNT;
            console_page(line);
            console_prompt(line);
        }
    }
    return 1;
}

static void message(const char *s) {
    con_puts("\033[33m"); con_puts(s); con_puts("\033[0m\n");
}

static void submit_document(struct kline *line, const char *verb) {
    char command[K_LINE];
    struct kbuf b;
    kbuf_init(&b, command, sizeof command);
    kbuf_put(&b, "7037 "); kbuf_put(&b, verb); kbuf_putc(&b, ' ');
    kbuf_put(&b, line->target);
    if (line->field == NEW_CONTENT || line->field == REPLACEMENT) {
        kbuf_putc(&b, ' '); kbuf_putn(&b, line->text, line->kept);
    }
    if (b.over) { message("Command too long. Shorten the entry and submit again."); return; }
    line->field = COMMAND;
    kyrios_line(command, b.len);
}

static void document_input(struct kline *line) {
    struct kspace *sp = &kspaces[SP_HELLO];
    if (!line->kept) { line->field = COMMAND; con_puts("Cancelled.\n"); return; }
    if (line->field == NAME) {
        if (!kyrios_name_ok(line->text, line->kept)) { message("Invalid document name."); return; }
        memcpy(line->target, line->text, line->kept);
        line->target[line->kept] = 0;
        line->field = NEW_CONTENT;
    } else if (line->field == NEW_CONTENT) {
        submit_document(line, "create");
    } else if (line->field == REPLACEMENT) {
        struct kdoc *doc = doc_by_label(sp, line->label);
        if (!doc || memcmp(doc->hash, line->original_hash, 32)) {
            line->field = COMMAND;
            message("Document changed. Read it again before revising."); return;
        }
        submit_document(line, "revise");
    } else {
        struct kdoc *doc = 0;
        if (line->kept <= 16 && kparse_hex(line->text, line->kept, &line->label))
            doc = doc_by_label(sp, line->label);
        if (!doc) { message("Unknown label. Enter a label from Documents."); return; }
        memcpy(line->target, line->text, line->kept);
        line->target[line->kept] = 0;
        if (line->field == READ_LABEL) submit_document(line, "read");
        else {
            con_puts("Revising "); con_puts(doc->name); con_putc('\n');
            memcpy(line->original_hash, doc->hash, 32);
            line->field = REPLACEMENT;
        }
    }
}

int console_submit(struct kline *line) {
    if (line->arrived > K_LINE) {
        if (line->field == COMMAND) return 0;
        message("Entry exceeds the line limit. Try again."); return 1;
    }
    if (line->field != COMMAND) { document_input(line); return 1; }
    if (line->kept == 0) { console_page(line); return 1; }
    if (line->kept != 1) return 0;
    int key = line->text[0];
    if (key >= '1' && key <= '4') {
        line->page = key - '1'; console_page(line); return 1;
    }
    if (key >= 'a' && key <= 'z') key -= 'a' - 'A';
    if (line->page == DOCUMENTS) {
        switch (key) {
        case 'C': line->field = NAME; break;
        case 'R': line->field = READ_LABEL; break;
        case 'E': line->field = REVISE_LABEL; break;
        case 'P': if (line->offset >= PAGE_SIZE) line->offset -= PAGE_SIZE; break;
        case 'N': if (line->offset + PAGE_SIZE < kspaces[SP_HELLO].count) line->offset += PAGE_SIZE; break;
        default: return 0;
        }
        if (line->field == COMMAND) console_page(line);
        else con_puts("An empty entry cancels.\n");
        return 1;
    }
    if (line->page == OVERVIEW && key == 'T') {
        s64 temp = board_temperature_mC();
        if (temp < 0) message("Temperature unavailable.");
        else {
            con_puts("SoC temperature   "); con_dec((u64)temp / 1000);
            con_putc('.'); con_dec((u64)temp % 1000 / 100); con_puts(" C\n");
        }
        return 1;
    }
    if (line->page == AUDIT && key == 'L') {
        u64 end = record_count();
        for (u64 at = end > 3 ? end - 2 : 1; at <= end; at++) {
            u64 length;
            const char *row = record_line(at, &length);
            con_write(row, length); con_putc('\n');
        }
        return 1;
    }
    return 0;
}
