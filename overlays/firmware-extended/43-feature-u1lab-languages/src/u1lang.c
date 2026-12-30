/* U1LAB · Snapmaker U1 screen languages from a USB stick · (c) 2026 U1LAB */
/* Snapmaker U1: extra languages in the menu without changing the /usr/bin/gui file.
 * Library loaded with LD_PRELOAD; patches the program ONLY in memory, after checking every location. */
#define _GNU_SOURCE
#include <link.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <stdio.h>
#include "menu.h"
#ifndef MAP_FIXED_NOREPLACE
#define MAP_FIXED_NOREPLACE 0x100000
#endif
#define LISTA "/userdata/u1lab/jezyki/lista.txt"

static void say(const char *s) {
    int fd = open("/userdata/u1lab/wbudowany/dziennik.log", O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (fd >= 0) { if (write(fd, s, strlen(s)) < 0) {} if (write(fd, "\n", 1) < 0) {} close(fd); }
}
static int first(struct dl_phdr_info *i, size_t s, void *out) { (void)s; *(unsigned long *)out = i->dlpi_addr; return 1; }

#define ME "/usr/local/lib/u1lang.so"
static void forget_me(void) {                     /* removes only our entry from LD_PRELOAD (paxx has its own there) */
    const char *v = getenv("LD_PRELOAD");
    if (!v) return;
    char *in = strdup(v), *out = calloc(1, strlen(v) + 1), *save = 0;
    if (in && out) {
        for (char *t = strtok_r(in, ": ", &save); t; t = strtok_r(0, ": ", &save))
            if (strcmp(t, ME) != 0) { if (*out) strcat(out, ":"); strcat(out, t); }
        if (*out) setenv("LD_PRELOAD", out, 1); else unsetenv("LD_PRELOAD");
    }
    free(in); free(out);
}

static int builtin(const char *c) {
    static const char *b[] = {"en-GB","zh-CN","zh-TW","ru-RU","de-DE","he-IL","fr-FR","tr-TR","es-ES"};
    for (unsigned i = 0; i < sizeof b / sizeof *b; i++) if (!strcmp(c, b[i])) return 1;
    return 0;
}
static int low(char c) { return c >= 'a' && c <= 'z'; }
static int up(char c) { return c >= 'A' && c <= 'Z'; }
static int read_list(struct u1_lang *l) {           /* lines: code<TAB>name; invalid ones are skipped */
    FILE *f = fopen(LISTA, "r"); if (!f) return 0;
    char line[128]; int n = 0;
    while (n < U1_MAX_LANGS && fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        if (strlen(line) < 7 || line[5] != '\t') continue;
        const char *c = line, *lab = line + 6;
        if (!(low(c[0]) && low(c[1]) && c[2] == '-' && up(c[3]) && up(c[4])) || strlen(lab) > 30) continue;
        memset(&l[n], 0, sizeof l[n]); memcpy(l[n].code, c, 5); strcpy(l[n].label, lab);
        if (builtin(l[n].code)) continue;
        int dup = 0; for (int i = 0; i < n; i++) dup |= !strcmp(l[i].code, l[n].code);
        if (!dup) n++;
    }
    fclose(f); return n;
}

__attribute__((constructor)) static void u1lang_init(void) {
    char exe[64]; ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (n < 0) return;
    exe[n] = 0;
    if (strcmp(exe, "/usr/bin/gui") != 0) return;
    forget_me();                                  /* programs started by the screen do not inherit the add-on; other entries stay */
#ifdef U1_BREAK
    say("TEST: celowa awaria"); abort();
#endif
    struct stat st;
    if (stat("/proc/self/exe", &st) != 0 || st.st_size != U1_FILE_SIZE) { say("inny rozmiar gui: nic nie zmieniam"); return; }
    struct u1_lang langs[U1_MAX_LANGS]; static struct u1_menu menu;
    int count = read_list(langs);
    if (count == 0) { say("brak zainstalowanych języków: menu fabryczne"); return; }
    if (u1_build(langs, count, &menu) != 0) { say("nie mogę zbudować menu: nic nie zmieniam"); return; }
    unsigned long base = 0; dl_iterate_phdr(first, &base);
    if (!base) { say("brak adresu programu"); return; }
    for (unsigned i = 0; i < U1_NHOOKS; i++)
        if (*(const unsigned int *)(base + menu.hooks[i].at) != menu.hooks[i].old) { say("inny kod programu: nic nie zmieniam"); return; }
    long page = sysconf(_SC_PAGESIZE);
    size_t len = (menu.blob_len + page - 1) & ~(size_t)(page - 1);
    void *want = (void *)(base + U1_SEG);
    char *m = mmap(want, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (m != want) { if (m != MAP_FAILED) munmap(m, len); say("nie mogę zająć pamięci: nic nie zmieniam"); return; }
    memcpy(m, menu.blob, menu.blob_len);
    if (mprotect(m, len, PROT_READ | PROT_EXEC) != 0) { munmap(m, len); say("mprotect dodatku: nic nie zmieniam"); return; }
    __builtin___clear_cache(m, m + menu.blob_len);
    for (unsigned i = 0; i < U1_NHOOKS; i++) {            /* permissions for all pages first, then write */
        char *p = (char *)((base + menu.hooks[i].at) & ~(unsigned long)(page - 1));
        if (mprotect(p, page, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) { say("mprotect programu: nic nie zmieniam"); return; }
    }
    for (unsigned i = 0; i < U1_NHOOKS; i++) {
        unsigned int *w = (unsigned int *)(base + menu.hooks[i].at);
        *w = menu.hooks[i].new_;
        __builtin___clear_cache((char *)w, (char *)(w + 1));
    }
    for (unsigned i = 0; i < U1_NHOOKS; i++)
        mprotect((void *)((base + menu.hooks[i].at) & ~(unsigned long)(page - 1)), page, PROT_READ | PROT_EXEC);
    char msg[80]; snprintf(msg, sizeof msg, "dodatek nałożony w pamięci, języki: %d", count); say(msg);
}
