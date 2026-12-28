// Y5 130.00100.113.039 SDK: native multi-cell LTE/NR list lock through
// ql_nw_set_cell_arfcn_list_lock (SDK request 0x529 -> native MIPC message
// 0x44d). This is NOT the AT+EMMCHLCK single-cell path the web UI uses, and it
// does not touch the operator CA-combination whitelist (ECACOMB/OPOTA).
//
// The host verifies /usr/lib/libqlril.so's SHA-256 before staging and running
// this, so the request ABI below is only ever applied to the inspected build.
//
// Request ABI (644 bytes), recovered from libqlril.so ql_nw_set_cell_arfcn_list_lock
// at 0x119e8 (reads arg0 as this struct; memset 0x284, counts bounded <= 32):
//   off 0x000  u8  enable        1 = apply the lists, 0 = clear all locks
//   off 0x001  u8  lte_num       0..32
//   off 0x002  u8  nr_num        0..32
//   off 0x003  u8  pad
//   off 0x004  { u32 earfcn; u32 pci; }        lte[32]   (ends 0x104)
//   off 0x104  { u32 narfcn; u32 pci; u32 band;} nr[32]   (ends 0x284)
// PCI 0xFFFF (65535) = do not restrict PCI on that cell; NR band 0 = unspecified.
//
// Invocation (argv), driven by the Go host:
//   cell-lock --probe                 load the SDK only, apply nothing
//   cell-lock clear                   enable=0: remove every cell lock
//   cell-lock set TOKEN [TOKEN ...]   enable=1 with up to 32 LTE + 32 NR cells
//     LTE token: L,<earfcn>,<pci>           pci 65535 = any PCI
//     NR  token: N,<narfcn>,<pci>,<band>    pci 65535 = any PCI, band 0 = any
// Exit 0 on an accepted request; non-zero (with a short stderr line) otherwise.
#include <dlfcn.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <unistd.h>

struct lte_cell { uint32_t earfcn; uint32_t pci; };
struct nr_cell  { uint32_t narfcn; uint32_t pci; uint32_t band; };

struct lock_req {
    uint8_t enable;
    uint8_t lte_num;
    uint8_t nr_num;
    uint8_t pad;
    struct lte_cell lte[32];
    struct nr_cell  nr[32];
};

_Static_assert(sizeof(struct lock_req) == 0x284, "list-lock request must be 644 bytes");
_Static_assert(offsetof(struct lock_req, lte) == 0x04, "LTE list must start at 0x04");
_Static_assert(offsetof(struct lock_req, nr) == 0x104, "NR list must start at 0x104");

// Parse a non-negative 32-bit field; returns 0 on success.
static int field(const char *s, uint32_t *out) {
    if (!s || !*s) return -1;
    char *end;
    unsigned long v = strtoul(s, &end, 10);
    if (*end || v > 0xFFFFFFFFUL) return -1;
    *out = (uint32_t)v;
    return 0;
}

int main(int argc, char **argv) {
    /* Optional --library PATH: the host passes the SDK library whose SHA-256 it has just
     * verified (one of the accepted profiles in device/radio/radio-profile.h). Without it the
     * loader's default libqlril.so is used, as on Y5. */
    const char *library = "libqlril.so";
    if (argc >= 3 && !strcmp(argv[1], "--library")) {
        if (argv[2][0] != '/') { fputs("--library needs an absolute path\n", stderr); return 2; }
        library = argv[2]; argv += 2; argc -= 2;
    }
    if (argc < 2) { fputs("usage: cell-lock [--library PATH] --probe|clear|set TOKEN...\n", stderr); return 2; }

    struct lock_req req;
    memset(&req, 0, sizeof req);
    int probe = 0;

    if (!strcmp(argv[1], "--probe")) {
        probe = 1;
    } else if (!strcmp(argv[1], "clear")) {
        req.enable = 0;
    } else if (!strcmp(argv[1], "set")) {
        req.enable = 1;
        for (int i = 2; i < argc; i++) {
            char buf[64];
            if (strlen(argv[i]) >= sizeof buf) { fputs("token too long\n", stderr); return 2; }
            strcpy(buf, argv[i]);
            char *save = NULL;
            char *kind = strtok_r(buf, ",", &save);
            if (!kind) { fputs("empty token\n", stderr); return 2; }
            if (!strcmp(kind, "L")) {
                if (req.lte_num >= 32) { fputs("too many LTE cells (max 32)\n", stderr); return 2; }
                struct lte_cell *c = &req.lte[req.lte_num];
                if (field(strtok_r(NULL, ",", &save), &c->earfcn) ||
                    field(strtok_r(NULL, ",", &save), &c->pci) ||
                    strtok_r(NULL, ",", &save)) { fputs("bad LTE token (want L,earfcn,pci)\n", stderr); return 2; }
                req.lte_num++;
            } else if (!strcmp(kind, "N")) {
                if (req.nr_num >= 32) { fputs("too many NR cells (max 32)\n", stderr); return 2; }
                struct nr_cell *c = &req.nr[req.nr_num];
                if (field(strtok_r(NULL, ",", &save), &c->narfcn) ||
                    field(strtok_r(NULL, ",", &save), &c->pci) ||
                    field(strtok_r(NULL, ",", &save), &c->band) ||
                    strtok_r(NULL, ",", &save)) { fputs("bad NR token (want N,narfcn,pci,band)\n", stderr); return 2; }
                req.nr_num++;
            } else {
                fprintf(stderr, "unknown token kind %s\n", kind);
                return 2;
            }
        }
        if (req.lte_num == 0 && req.nr_num == 0) { fputs("set needs at least one cell (use clear to unlock)\n", stderr); return 2; }
    } else {
        fprintf(stderr, "unknown operation %s\n", argv[1]);
        return 2;
    }

    int lk = open("/tmp/modemctl-cell-lock.lock", O_CREAT | O_RDWR | O_NOFOLLOW, 0600);
    if (lk < 0 || flock(lk, LOCK_EX | LOCK_NB)) { fputs("Another Modem Control cell-lock is running\n", stderr); return 3; }

    void *lib = dlopen(library, RTLD_NOW);
    if (!lib) { fputs("Cannot load modem SDK library\n", stderr); return 4; }
    int (*nw_init)(int) = dlsym(lib, "ql_nw_init");
    int (*list_lock)(void *) = dlsym(lib, "ql_nw_set_cell_arfcn_list_lock");
    if (!nw_init || !list_lock || nw_init(0)) { fputs("Cannot initialise modem SDK\n", stderr); return 5; }

    if (probe) { puts("SDK ready (no lock applied)"); return 0; }

    int rc = list_lock(&req);
    if (rc) { fprintf(stderr, "modem rejected cell-lock request (SDK %d)\n", rc); return 6; }
    printf("OK lte=%u nr=%u enable=%u\n", req.lte_num, req.nr_num, req.enable);
    fflush(stdout);
    // Exit tears down SDK worker threads; avoid dlclose during teardown.
    return 0;
}
