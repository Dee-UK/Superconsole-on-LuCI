/*
 * Minimal stand-in for libmipc_msg's host API, for eif-confirm tests.
 *
 *   FAKE_EVENTS   ';'-separated indications "ps,msgid,t100,t101[,t103]":
 *                 TLV 0x100 (uint32), 0x101 (uint8, or "w4:N" uint32) and
 *                 0x103 (uint32, default 1500). "-" omits a field.
 *                 "sleep:N" pauses N seconds.
 *   FAKE_RESULTS  ','-separated results for successive requests; "none"
 *                 sends no confirmation, "late:N:R" sends R after N seconds.
 *   FAKE_CALLS    ';'-separated call-table rows "id,trans,iface,apn[,after]"
 *                 answered by DATA_GET_CALL (uint32 TLVs 0x129, 0x125, 0x128;
 *                 "-" omits one); a row appears "after" seconds from init.
 *                 Other call ids answer result 2.
 *   FAKE_INIT     "fail" makes mipc_init fail.
 *   FAKE_LOG      file that receives one line per request.
 * After the events and a settle delay the fake raises SIGTERM.
 */
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

struct tlv { uint16_t type, len; unsigned char val[16]; };
struct msg {
	struct { uint32_t magic; uint16_t pad[2]; uint8_t ps, flag; uint16_t id, txid, len; } hdr;
	int count;
	struct tlv tlv[8];
};
typedef void (*cb_t)(struct msg *, void *);
static cb_t indication;
static int requests;
static time_t started;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

struct msg *mipc_msg_init(uint16_t id, int ps)
{
	struct msg *m = calloc(1, sizeof(*m));
	if (m) { m->hdr.id = id; m->hdr.ps = (uint8_t)ps; }
	return m;
}
void mipc_msg_deinit(struct msg *m) { free(m); }
int mipc_msg_add_tlv(struct msg *m, uint16_t type, uint16_t len, const void *val)
{
	if (!m || m->count == 8 || len > 16) return 1;
	m->tlv[m->count] = (struct tlv){ type, len, {0} };
	memcpy(m->tlv[m->count++].val, val, len);
	return 0;
}
void *mipc_msg_get_val_ptr(struct msg *m, uint16_t type, uint16_t *len)
{
	for (int i = 0; m && i < m->count; i++)
		if (m->tlv[i].type == type) { if (len) *len = m->tlv[i].len; return m->tlv[i].val; }
	if (len) *len = 0;
	return NULL;
}
static const char *field(const char *list, int index, char *out, size_t size, char sep)
{
	for (int i = 0; i < index && list; i++) { list = strchr(list, sep); if (list) list++; }
	if (!list) return NULL;
	size_t n = strcspn(list, (char[]){ sep, 0 });
	if (n >= size) n = size - 1;
	memcpy(out, list, n); out[n] = 0;
	return out;
}
struct pending { cb_t cb; void *priv; char result[16]; };
static void *answer(void *arg)
{
	struct pending *p = arg;
	char *value = p->result;
	usleep(20000);
	if (!strncmp(value, "late:", 5)) {
		sleep((unsigned)strtoul(value + 5, &value, 10));
		value++;
	}
	if (strcmp(value, "none")) {
		struct msg *c = mipc_msg_init(0x0314, 0x10);
		uint32_t r = (uint32_t)strtoul(value, NULL, 10);
		mipc_msg_add_tlv(c, 0, 4, &r);
		p->cb(c, p->priv);
		mipc_msg_deinit(c);
	}
	free(p);
	return NULL;
}
int mipc_msg_async_api(struct msg *m, cb_t cb, void *api_cb, void *priv)
{
	uint16_t n = 0, w = 0; uint32_t tx = 0, cmd = 0;
	void *p = mipc_msg_get_val_ptr(m, 0x100, &n);
	if (p && n == 4) memcpy(&tx, p, 4);
	p = mipc_msg_get_val_ptr(m, 0x101, &w);
	if (p && w <= 4) memcpy(&cmd, p, w);
	pthread_mutex_lock(&lock);
	int index = requests++;
	FILE *f = fopen(getenv("FAKE_LOG"), "a");
	if (f) {
		fprintf(f, "req id=0x%04x ps=%u transid=%u cmd=%u width=%u tlvs=%d api_cb=%d\n",
			m->hdr.id, m->hdr.ps, tx, cmd, w, m->count, api_cb != NULL);
		fclose(f);
	}
	pthread_mutex_unlock(&lock);
	struct pending *a = calloc(1, sizeof(*a));
	pthread_t t;
	a->cb = cb; a->priv = priv;
	if (!field(getenv("FAKE_RESULTS") ? getenv("FAKE_RESULTS") : "", index, a->result, sizeof(a->result), ','))
		strcpy(a->result, "0");
	pthread_create(&t, NULL, answer, a);
	pthread_detach(t);
	return 0;
}
static void *events(void *unused)
{
	char item[64], part[16] = "";
	const char *list = getenv("FAKE_EVENTS");
	(void)unused;
	usleep(50000);
	for (int i = 0; list && field(list, i, item, sizeof(item), ';'); i++) {
		if (!strncmp(item, "sleep:", 6)) { sleep((unsigned)strtoul(item + 6, NULL, 10)); continue; }
		struct msg *m = mipc_msg_init(0, 0);
		field(item, 0, part, sizeof(part), ','); m->hdr.ps = (uint8_t)strtoul(part, NULL, 0);
		field(item, 1, part, sizeof(part), ','); m->hdr.id = (uint16_t)strtoul(part, NULL, 0);
		if (field(item, 2, part, sizeof(part), ',') && strcmp(part, "-")) {
			uint32_t tx = (uint32_t)strtoul(part, NULL, 0); mipc_msg_add_tlv(m, 0x100, 4, &tx);
		}
		if (field(item, 3, part, sizeof(part), ',') && strcmp(part, "-")) {
			if (part[0] == 'w') { uint32_t c = (uint32_t)strtoul(part + 3, NULL, 0); mipc_msg_add_tlv(m, 0x101, 4, &c); }
			else { uint8_t c = (uint8_t)strtoul(part, NULL, 0); mipc_msg_add_tlv(m, 0x101, 1, &c); }
		}
		uint32_t extra = 1500;
		int has_extra = 1;
		if (field(item, 4, part, sizeof(part), ',')) {
			if (!strcmp(part, "-")) has_extra = 0;
			else extra = (uint32_t)strtoul(part, NULL, 0);
		}
		if (has_extra) mipc_msg_add_tlv(m, 0x103, 4, &extra);
		indication(m, NULL);
		mipc_msg_deinit(m);
		usleep(100000);
	}
	sleep((unsigned)strtoul(getenv("FAKE_SETTLE") ? getenv("FAKE_SETTLE") : "1", NULL, 10));
	kill(getpid(), SIGTERM);
	return NULL;
}
void mipc_msg_set_timeout_once(uint32_t ms) { (void)ms; }
struct msg *mipc_msg_sync_timeout(struct msg *q)
{
	char row[64], part[16];
	uint16_t n = 0;
	uint8_t id = 0;
	uint32_t result = 2;
	const char *rows = getenv("FAKE_CALLS");
	struct msg *c = mipc_msg_init(0x0206, 0x10);
	void *p = mipc_msg_get_val_ptr(q, 0x101, &n);
	if (p && n == 1) id = *(uint8_t *)p;
	FILE *f = fopen(getenv("FAKE_LOG"), "a");
	if (f) { fprintf(f, "query id=0x%04x call=%u\n", q->hdr.id, id); fclose(f); }
	for (int i = 0; rows && field(rows, i, row, sizeof(row), ';'); i++) {
		static const uint16_t tags[] = { 0x129, 0x125, 0x128 };
		if (!field(row, 0, part, sizeof(part), ',') || strtoul(part, NULL, 0) != id) continue;
		if (field(row, 4, part, sizeof(part), ',') &&
		    time(NULL) - started < (time_t)strtoul(part, NULL, 0)) continue;
		result = 0;
		for (int t = 0; t < 3; t++)
			if (field(row, t + 1, part, sizeof(part), ',') && strcmp(part, "-")) {
				uint32_t v = (uint32_t)strtoul(part, NULL, 0);
				mipc_msg_add_tlv(c, tags[t], 4, &v);
			}
		break;
	}
	mipc_msg_add_tlv(c, 0, 4, &result);
	return c;
}
int mipc_init(const char *name)
{
	started = time(NULL);
	FILE *f = fopen(getenv("FAKE_LOG"), "a");
	if (f) { fprintf(f, "init %s\n", name); fclose(f); }
	return getenv("FAKE_INIT") && !strcmp(getenv("FAKE_INIT"), "fail");
}
void mipc_deinit(void) {}
int mipc_msg_register_ind_api(int ps, int id, cb_t cb, void *api_cb, void *priv)
{
	pthread_t t;
	FILE *f = fopen(getenv("FAKE_LOG"), "a");
	if (f) { fprintf(f, "register ps=%d id=0x%04x api_cb=%d\n", ps, id, api_cb != NULL); fclose(f); }
	(void)priv;
	indication = cb;
	if (id == 0x4302) {  /* replay once, after the EIF subscription */
		pthread_create(&t, NULL, events, NULL);
		pthread_detach(t);
	}
	return 0;
}
int mipc_msg_unregister_ind_api(int ps, int id) { (void)ps; (void)id; return 0; }
