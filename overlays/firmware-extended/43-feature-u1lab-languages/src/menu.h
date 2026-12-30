/* U1LAB · Snapmaker U1 screen languages from a USB stick · (c) 2026 U1LAB */
/* Generator of the extra language menu entries, gui 2.1.2.159. */
#include <stdint.h>
#include <string.h>
#define U1_SEG (-2097152L)
#define U1_FILE_SIZE 6563736L
#define U1_BLOB_MAX 0x1000
#define U1_DATA_OFF 0x800
#define U1_MAX_LANGS 6
#define U1_NHOOKS 6
struct u1_lang { char code[6]; char label[31]; };
struct u1_hook { unsigned long at; uint32_t old, new_; };
struct u1_menu { unsigned char blob[U1_BLOB_MAX]; size_t blob_len; struct u1_hook hooks[U1_NHOOKS]; };

enum { FIRST = 9, EQ = 0, NE = 1 };
#define SLOT 0x2712D80L
#define LOCALE 0x26FBF90L
static uint32_t Bi(long pc, long t) { return 0x14000000u | (uint32_t)(((t - pc) >> 2) & 0x3FFFFFF); }
static uint32_t BLi(long pc, long t) { return 0x94000000u | (uint32_t)(((t - pc) >> 2) & 0x3FFFFFF); }
static uint32_t Bc(long pc, long t, int c) { return 0x54000000u | (uint32_t)(((t - pc) >> 2) & 0x7FFFF) << 5 | c; }
static uint32_t ADRP(long pc, long t, int r) { long d = ((t & ~0xFFFL) - (pc & ~0xFFFL)) >> 12;
    return 0x90000000u | (uint32_t)(d & 3) << 29 | (uint32_t)((d >> 2) & 0x7FFFF) << 5 | r; }
static uint32_t ADDi(int rd, int rn, long i) { return 0x91000000u | (uint32_t)i << 10 | rn << 5 | rd; }
static uint32_t LDRX(int rt, int rn, long i) { return 0xF9400000u | (uint32_t)(i / 8) << 10 | rn << 5 | rt; }
static uint32_t STRX(int rt, int rn, long i) { return 0xF9000000u | (uint32_t)(i / 8) << 10 | rn << 5 | rt; }
static uint32_t LDRW(int rt, int rn, long i) { return 0xB9400000u | (uint32_t)(i / 4) << 10 | rn << 5 | rt; }
static uint32_t LDRH(int rt, int rn, long i) { return 0x79400000u | (uint32_t)(i / 2) << 10 | rn << 5 | rt; }
static uint32_t CMPW(int rn, int i) { return 0x7100001Fu | (uint32_t)i << 10 | rn << 5; }
static uint32_t MOVZW(int rd, int i) { return 0x52800000u | (uint32_t)i << 5 | rd; }

struct u1_gen { struct u1_menu *m; size_t len; int bad; };
static long here(struct u1_gen *g) { return U1_SEG + (long)g->len; }
static void emit(struct u1_gen *g, uint32_t w) {
    if (g->len + 4 > U1_DATA_OFF) { g->bad = 1; return; }
    for (int i = 0; i < 4; i++) g->m->blob[g->len++] = (w >> (8 * i)) & 0xff; }
static void addr(struct u1_gen *g, int r, long va) { emit(g, ADRP(here(g), va, r)); emit(g, ADDi(r, r, va & 0xFFF)); }
static void load_slot(struct u1_gen *g, int rt, int i) { emit(g, ADRP(here(g), SLOT, 9)); emit(g, LDRX(rt, 9, (SLOT + 8 * i) & 0xFFF)); }
static void jump(struct u1_gen *g, long t) { emit(g, Bi(here(g), t)); }
#define E1(w) emit(&g, (w))

static int u1_build(const struct u1_lang *l, int n, struct u1_menu *m) {
    if (n < 1 || n > U1_MAX_LANGS) return -1;
    memset(m, 0, sizeof *m);
    struct u1_gen g = { m, 0, 0 };
    long lab[U1_MAX_LANGS], cod[U1_MAX_LANGS]; size_t s = U1_DATA_OFF;
    for (int i = 0; i < n; i++) {
        lab[i] = U1_SEG + (long)s; memcpy(m->blob + s, l[i].label, strlen(l[i].label) + 1); s += strlen(l[i].label) + 1;
        cod[i] = U1_SEG + (long)s; memcpy(m->blob + s, l[i].code, strlen(l[i].code) + 1); s += strlen(l[i].code) + 1;
    }
    m->blob_len = s;
    long t_build = here(&g); E1(0xA9BF7BFDu);
    for (int i = 0; i < n; i++) {
        E1(0xAA1603E0u); E1(MOVZW(1, 0x1F8 + 0x38 * i)); addr(&g, 2, lab[i]);
        E1(ADRP(here(&g), 0x641000, 3)); E1(LDRX(3, 3, 0x6B0)); E1(BLi(here(&g), 0xEA520));
        E1(ADRP(here(&g), SLOT, 9)); E1(STRX(0, 9, (SLOT + 8 * i) & 0xFFF));
    }
    E1(0xA8C17BFDu); jump(&g, 0x109E70);
    long t_hl = here(&g); E1(0xA9BE7BFDu); E1(0xF9000BF3u); E1(0x2A0003F3u); E1(BLi(here(&g), 0xEA300));
    for (int i = 0; i < n; i++) {
        load_slot(&g, 0, i); E1(CMPW(19, FIRST + i)); E1(0x1A9F17E1u);
        if (i < n - 1) E1(BLi(here(&g), 0xEA220));
    }
    E1(0xF9400BF3u); E1(0xA8C27BFDu); jump(&g, 0xEA220);
    long t_click = here(&g);
    for (int i = 0; i < n; i++) {
        load_slot(&g, 9, i); E1(0xEB14013Fu); E1(Bc(here(&g), here(&g) + 12, NE)); E1(MOVZW(19, FIRST + i)); jump(&g, 0xEA4CC);
    }
    jump(&g, 0xEA4CC);
    long t_set = here(&g); E1(CMPW(20, 8)); E1(Bc(here(&g), here(&g) + 8, NE)); jump(&g, 0x109A60);
    for (int i = 0; i < n; i++) {
        E1(CMPW(20, FIRST + i)); E1(Bc(here(&g), here(&g) + 20, NE)); addr(&g, 0, cod[i]); E1(MOVZW(20, 0)); jump(&g, 0x109B88);
    }
    jump(&g, 0x109D84);
    long t_open = here(&g); E1(ADRP(here(&g), LOCALE, 9));
    for (int i = 0; i < n; i++) {
        uint32_t c4; memcpy(&c4, l[i].code, 4); unsigned c5 = (unsigned char)l[i].code[4];
        E1(LDRW(10, 9, LOCALE & 0xFFF)); E1(MOVZW(11, c4 & 0xFFFF)); E1(0x72A00000u | (c4 >> 16) << 5 | 11);
        E1(0x6B0B015Fu); E1(Bc(here(&g), here(&g) + 24, NE)); E1(LDRH(10, 9, (LOCALE & 0xFFF) + 4)); E1(CMPW(10, c5));
        E1(Bc(here(&g), here(&g) + 12, NE)); E1(MOVZW(0, FIRST + i)); jump(&g, t_hl);
    }
    jump(&g, t_hl);
    if (g.bad) return -1;
    struct u1_hook h[U1_NHOOKS] = {
        { 0xEA8F4, BLi(0xEA8F4, 0x109E70), BLi(0xEA8F4, t_build) },
        { 0xEA8F8, BLi(0xEA8F8, 0xEA300), BLi(0xEA8F8, t_open) },
        { 0xEA4D0, BLi(0xEA4D0, 0xEA300), BLi(0xEA4D0, t_hl) },
        { 0xEA4C4, Bi(0xEA4C4, 0xEA4CC), Bi(0xEA4C4, t_click) },
        { 0x109A58, CMPW(20, 8), Bi(0x109A58, t_set) },
        { 0xEA744, MOVZW(2, 0x1F8), MOVZW(2, 0x1F8 + 0x38 * n) },
    };
    memcpy(m->hooks, h, sizeof h);
    return 0;
}
